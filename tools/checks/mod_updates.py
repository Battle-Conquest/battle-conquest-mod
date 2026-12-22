"""Server compatibility, approved versions, garage timing and session teardown."""
from checks.common import check
from checks.site_link import _Response, _Session, _Link, _destinations


def _update(wg='1.1.0', github='1.2.0', target='1.2.0'):
    return {'installed_version': '1.0.0', 'wgmods_version': wg,
            'github_version': github, 'target_version': target,
            'recommended_source': 'wgmods' if wg else 'github'}


def _response(update):
    return _Response(200, {'label': 'Battle-Conquest', 'modes': ['random'], 'mod_update': update})


def check_mod_updates_contract():
    from battle_conquest import mod_updates
    from battle_conquest.site_link import SiteLink
    from battle_conquest.settings_window import SettingsWindow, template
    from checks.settings_window import _Templates

    check('an old server has no optional update information',
          mod_updates.read(_Response(200, {'modes': ['random']}), '1.0.0') is None)
    check('zero-padded numeric components are canonical',
          mod_updates.version('v01.002.000') == '1.2.0' and mod_updates.version('00.000.0') == '0.0.0')
    padded = mod_updates.read(_response(_update(wg='v01.002.000')), '01.00.000')
    check('the approved update version is canonical', padded['target_version'] == '1.2.0')
    for raw in (None, [], 'bad', {}, {'wgmods_version': '<script>'}, _update(wg=None)):
        check('an unavailable or invalid WGMods version leaves no update status',
              mod_updates.read(_response(raw), '1.0.0') is None)
    for installed, wg, target in (('1.0.0', '1.1.0', '1.1.0'),
                                  ('1.0.0', '1.10.0', '1.10.0'),
                                  ('1.0.0', '1.0.0', None),
                                  ('9.0.0', '1.1.0', None)):
        status = mod_updates.read(_response(_update(wg, target='9.0.0')), installed)
        check('only the approved WGMods version determines what the garage offers',
              status['wgmods_version'] == wg and status['target_version'] == target)
    check('unknown installed versions cannot raise an alert',
          mod_updates.read(_response(_update()), 'dev') is None)
    unreadable = _Response(200)
    unreadable.body = '<html>unavailable</html>'
    check('HTML from a broken proxy cannot break linking', mod_updates.read(unreadable, '1.0.0') is None)

    places = _destinations()
    places.remember('Battle-Conquest', ['random'], 'a' * 64, enabled=False)
    session = _Session()
    sites = SiteLink(session, places, _Link(), site='https://example.test', version='1.0.0')
    sites.install()
    check('verification runs at startup and schedules a refresh',
          session.callbacks[0][0] == 0.0 and len(session.repeats) == 2)
    # The fake stores the periodic callback; record its actual interval too.
    intervals = []
    session.repeat = lambda seconds, func: intervals.append(seconds)
    sites.install()
    check('event refresh runs every five minutes', intervals == [300.0])
    sites.verify()
    check('paused sending still asks for updates with the installed version',
          session.sent[-1]['headers']['X-Mod-Version'] == '1.0.0' and not places.enabled)
    session.sent[-1]['answer'](_response(_update()))
    for _ in range(5):
        session.repeats[1]()
    check('an older server keeps the 30-minute interval', len(session.sent) == 1)
    session.repeats[1]()
    check('an older server is still verified after 30 minutes', len(session.sent) == 2)
    check('the response is retained for both UIs', sites.mod_update['target_version'] == '1.1.0')
    page = template(SettingsWindow(session, sites, places).state(), _Templates)
    text = ' '.join(item.get('text', '') for item in page['column2'])
    check('optional settings show the installed and approved versions',
          '1.0.0' in text and 'Update available on WGMods: 1.1.0' in text and '1.2.0' not in text)
    sites.verify()
    session.sent[-1]['answer'](_Response(200, {'modes': ['random']}))
    check('an old server still leaves the account linked', places.linked and sites.mod_update is None)
    sites.verify()
    sites.unlink()
    session.sent[-1]['answer'](_response(_update()))
    check('a response after unlinking cannot restore an update', sites.mod_update is None)
    from battle_conquest import site_link
    original = site_link.open_url
    site_link.open_url = lambda url: None
    try:
        sites.start()
        sites._attempt._answered(_response(_update()))
        check('a fresh linking response supplies update information immediately',
              sites.linked and sites.mod_update['target_version'] == '1.1.0')
    finally:
        site_link.open_url = original


def check_mod_updates_garage():
    from battle_conquest import mod_updates, site_link
    from battle_conquest.notices import Notices
    from checks.notices import _Account, _Site, _Session, _Handlers, _with_handlers, _places, ORIGINAL_HANDLE

    _with_handlers(True)
    session = _Session()
    places = _places()
    places.remember('Battle-Conquest', ['random'], 'a' * 64)
    site = _Site(places)
    site.mod_update = None
    garage = [False]
    pushed, opened = [], []
    notices = Notices(session, site, places, _Account(), garage=lambda: garage[0],
                      push=lambda text, warning=False: pushed.append((text, warning)) or True)
    original = site_link.open_url
    site_link.open_url = opened.append
    try:
        notices.install()
        site.mod_update = mod_updates.read(_response(_update(wg='1.0.0')), '1.0.0')
        site.changed()
        check('a GitHub-only update never schedules a garage warning', not session.later)
        site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
        site.changed()
        site.changed()
        check('duplicate responses coalesce into one pending garage callback', len(session.later) == 1)
        session.run_later()
        check('updates wait while the garage is unavailable', not pushed and len(session.later) == 1)
        garage[0] = True
        push = notices._push
        notices._push = lambda text, warning=False: False
        session.run_later()
        check('a garage whose notification centre is not ready is retried',
              not pushed and len(session.later) == 1)
        notices._push = push
        session.run_later()
        check('the deferred warning offers only the manual WGMods action',
              len(pushed) == 1 and pushed[0][1] and '1.0.0' in pushed[0][0]
              and '1.1.0' in pushed[0][0] and '1.2.0' not in pushed[0][0]
              and pushed[0][0].count('event:') == 1 and 'event:' + mod_updates.ACTION in pushed[0][0]
              and 'Download and install manually from WGMods' in pushed[0][0] and not opened)
        site.changed()
        session.run_later()
        check('the same target is announced only once this session', len(pushed) == 1)
        site.mod_update = mod_updates.read(_response(_update('01.01.000', '01.02.000', '01.02.000')), '1.0.0')
        site.changed()
        session.run_later()
        check('another numeric spelling does not rearm the same target', len(pushed) == 1)
        site.mod_update = mod_updates.read(_response(_update(github='1.3.0', target='1.3.0')), '1.0.0')
        site.changed()
        session.run_later()
        check('a newer GitHub release does not rearm the WGMods notice', len(pushed) == 1)
        site.mod_update = mod_updates.read(_response(_update(wg='1.2.0', github='1.3.0', target='1.3.0')), '1.0.0')
        site.changed()
        session.run_later()
        check('a newly approved update is announced in the same session',
              len(pushed) == 2 and '1.2.0' in pushed[-1][0])
        _Handlers().handleAction(None, 1, 2, mod_updates.ACTION)
        check('the action opens the public WGMods listing in the external browser',
              opened == ['https://wgmods.net/8053/'])
        obsolete = 'battle_conquest.install_update.1.2.0'
        check('an old install action is passed through to the game',
              _Handlers().handleAction(None, 1, 2, obsolete) == 'the client handled ' + obsolete
              and len(opened) == 1)
    finally:
        session.real.close()
        site_link.open_url = original
    check('closing restores the original notification handler by identity',
          _Handlers.__dict__['handleAction'] is ORIGINAL_HANDLE)

    _with_handlers(False)
    session = _Session()
    pushed = []
    try:
        Notices(session, site, places, _Account(), garage=lambda: True,
                push=lambda text, warning=False: pushed.append(text) or True).install()
        session.run_later()
        check('without a notification handler, the notice gives the WGMods address and manual steps',
              len(pushed) == 1 and 'https://wgmods.net/8053/' in pushed[0]
              and 'install the update manually' in pushed[0] and 'event:' not in pushed[0])
    finally:
        session.real.close()
        _with_handlers(True)


def check_mod_updates_teardown():
    from battle_conquest import mod_updates
    from battle_conquest.notices import Notices
    from battle_conquest.runtime import session as runtime
    from checks.engine import FakeBigWorld
    from checks.notices import _Account, _Site, _places, _with_handlers

    original = runtime.BigWorld
    engine = FakeBigWorld()
    runtime.BigWorld = engine
    session = runtime.Session(0)
    _with_handlers(True)
    pushed = []
    places = _places()
    site = _Site(places)
    site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
    try:
        Notices(session, site, places, _Account(), garage=lambda: True,
                push=lambda *args, **kwargs: pushed.append(args) or True).install()
        pending = list(engine.pending.values())
        session.fetch('https://example.test/api/mod/me', lambda response: pushed.append('late response'))
        session.close()
        for callback in pending:
            callback()
        engine.run_pending()
        check('closing cancels garage callbacks and gates in-flight responses', not pushed and not engine.scheduled)
    finally:
        session.close()
        runtime.BigWorld = original
