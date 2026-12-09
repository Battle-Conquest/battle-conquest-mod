"""Exercise the advertised action and installer status in a simulated garage."""
import json
import os
import shutil
import tempfile

from checks.common import check
from checks.mod_updates import _response, _update
from checks.notices import ORIGINAL_HANDLE, _Account, _Handlers, _Session, _Site, _places, _with_handlers


class _Process(object):
    code = None

    def poll(self):
        return self.code


def check_mod_installer():
    from battle_conquest import mod_installer, mod_updates, notices

    directory = tempfile.mkdtemp()
    session = _Session()
    process, calls, pushed = _Process(), [], []

    def launch(args, **options):
        calls.append((args, options))
        return process

    installer = mod_installer.Installer('powershell.exe', '# bundled script', directory, launch)
    _with_handlers(True)
    places = _places()
    places.remember('Battle-Conquest', ['random'], 'a' * 64, enabled=False)
    site = _Site(places)
    site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
    controller = notices.Notices(session, site, places, _Account(), garage=lambda: True,
                                 push=lambda text, warning=False: pushed.append((text, warning)) or True)
    controller._installer = installer
    try:
        controller.install()
        session.run_later()
        action = mod_updates.INSTALL_ACTION + '1.1.0'
        check('an approved update uses its own version even when GitHub is ahead',
              len(pushed) == 1 and 'event:' + action in pushed[0][0]
              and 'event:' + mod_updates.ACTION in pushed[0][0] and not calls)
        handle = _Handlers().handleAction
        site.mod_update = mod_updates.read(_response(_update(wg=None)), '1.0.0')
        site.changed()
        session.run_later()
        handle(None, 1, 2, action)
        check('GitHub alone keeps the manual action and invalidates the displayed approval',
              not calls and mod_updates.INSTALL_ACTION not in pushed[-2][0]
              and mod_updates.ACTION in pushed[-1][0])
        site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
        site.changed()
        places.remember('Battle-Conquest', ['random'], 'b' * 64)
        site.changed()
        handle(None, 1, 2, action)
        check('a click cannot reuse a notice from a replaced link', not calls)
        session.run_later()
        handle(None, 1, 2, action)
        handle(None, 1, 2, action)
        check('a newly displayed offer starts one detached installer',
              len(calls) == 1 and calls[0][1].get('close_fds') is True
              and "'1.0.0' '1.1.0'" in calls[0][0][-1]
              and ('b' * 64) not in calls[0][0][-1])
        session.run_later()
        check('the installer announces preparation', u'Preparing update 1.1.0' in pushed[-1][0])
        job = installer.status()[0]
        with open(os.path.join(directory, 'status'), 'wb') as stream:
            stream.write('%s ready 1.1.0' % job)
        session.run_later()
        check('the garage tells the player when it is safe to close',
              u'Close World of Tanks' in pushed[-1][0])
        process.code = 1
        session.run_later()
        check('a job that exits without completing retains the manual link',
              pushed[-1][1] and u'could not be installed' in pushed[-1][0]
              and mod_updates.ACTION in pushed[-1][0])
        check('a terminal result is acknowledged across reloads',
              installer.seen((job, 'failed', '1.1.0')))

        def finish():
            with open(os.path.join(directory, 'status'), 'wb') as stream:
                stream.write('%s installed 1.1.0' % job)
            return 0

        process.poll = finish
        check('a result written just before process exit is read as complete',
              installer.status() == (job, 'installed', '1.1.0'))
    finally:
        session.real.close()
        shutil.rmtree(directory)
    check('the installer action hook is restored by identity', _Handlers.__dict__['handleAction'] is ORIGINAL_HANDLE)


def check_update_impact():
    from battle_conquest import mod_installer, mod_updates, update_impact
    from battle_conquest.notices import Notices

    active = dict(schema=1, game_version='2.4.2.0', bootstrap='b' * 64, resources='c' * 64,
                  openwg='d' * 64, python='e' * 64)
    target, digest = '2.0.0', 'a' * 64

    def receipt(changes):
        manifest = dict(active, **changes)
        return json.dumps(dict(impact=manifest, game_version=manifest['game_version'],
                               files={'eu.battle-conquest_%s.wotmod' % target: digest}))

    impact = update_impact.read(receipt({'python': 'f' * 64}), target, active)
    check('a skipped-version Python update can reload against the installed manifest',
          impact.digest == digest and impact.changes == ('python',) and 'No restart' in update_impact.text(impact))
    for key in ('game_version', 'bootstrap', 'resources', 'openwg'):
        different = '9.9.9.9' if key == 'game_version' else 'f' * 64
        impact = update_impact.read(receipt({key: different}), target, active)
        check('a change to %s requires a restart' % key,
              impact.digest is None and key in impact.changes and 'restart required' in update_impact.text(impact))
    for raw, version in (('{}', target), ('unreadable', target), (receipt({}), '3.0.0')):
        check('missing, corrupt or unrelated receipts require restart',
              update_impact.read(raw, version, active) == update_impact.UNKNOWN)

    eligible = update_impact.read(receipt({'python': 'f' * 64}), target, active)
    update = mod_updates.read(_response(_update(wg=target, github='2.1.0', target='2.1.0')), '1.0.0')
    notice = mod_updates.notice(update, True, target, update_impact.text(eligible))
    check('the garage ties the impact to the approved version before the install click',
          'Version 2.0.0: No restart needed.' in notice and 'Changes: mod code.' in notice
          and notice.index('No restart') < notice.index('event:' + mod_updates.INSTALL_ACTION))

    directory = tempfile.mkdtemp()
    reloaded = []
    session = _Session()
    _with_handlers(True)
    places = _places()
    places.remember('Battle-Conquest', ['random'], 'a' * 64)
    site = _Site(places)
    site.mod_update = update
    pushed = []
    requests = []
    fetch = update_impact.fetch
    process = _Process()

    def reload_update(path, expected, version, cancel):
        reloaded.append((path, expected, version, cancel))
        return True

    def launch(*args, **kwargs):
        return process

    try:
        installer = mod_installer.Installer('powershell.exe', '# script', directory, launch, '1.0.0', reload_update)
        update_impact.fetch = lambda session, approved, done: requests.append((approved, done))
        controller = Notices(session, site, places, _Account(), garage=lambda: True, reload_update=reload_update,
                             push=lambda text, warning=False: pushed.append(text) or True)
        controller._installer = installer
        controller.install()
        session.run_later()
        check('the exact WGMods receipt is requested before offering an install', requests[0][0] == target and not pushed)
        requests[0][1](eligible)
        session.run_later()
        check('the fetched impact appears in the actionable garage notice', 'No restart needed.' in pushed[0])
        _Handlers().handleAction(None, 1, 2, mod_updates.INSTALL_ACTION + target)
        job = installer.status()[0]
        os.mkdir(os.path.join(directory, job))
        with open(os.path.join(directory, 'status'), 'wb') as stream:
            stream.write('%s ready %s' % (job, target))
        installer.apply_ready(installer.status())
        installer.apply_ready(installer.status())
        staged = os.path.join(directory, job, 'package.tmp')
        check('a staged update is handed to the loader once with its exact receipt digest',
              reloaded == [(staged, digest, target, os.path.join(directory, job, 'cancel-install'))])
        successor = mod_installer.Installer('powershell.exe', '# script', directory, launch, target, reload_update)
        check('after the Python restart the already staged update is reported as live',
              successor.status() == (job, 'live', target) and not successor.start(target, '3.0.0'))
        process.code = 1
        check('the new session still detects an installer that exits without committing the live version',
              successor.status() == (job, 'failed', target))
        restarted = mod_installer.Installer('powershell.exe', '# script', directory, launch, target)
        check('a restarted game can confirm a completed replace after a missed status write',
              restarted.status() == (job, 'installed', target))
    finally:
        update_impact.fetch = fetch
        session.real.close()
        shutil.rmtree(directory)
