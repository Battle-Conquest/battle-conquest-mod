"""Verify acknowledged history from capture through the settings window."""
import os
import shutil
import sys
import tempfile
import types

from checks.battle_fixtures import ACCOUNT, Bonus, owned, results
from checks.common import check
from checks.native_gui import native_gui
from checks.report_sender import HERE, OTHER_ACCOUNT, THERE, _answer, _sender, _took
from checks.settings_window import _buttons, _install_api, _places, _Session, _Site

OWNER, OTHER = ('eu', ACCOUNT), ('eu', OTHER_ACCOUNT)


def _report(arena, start, account=ACCOUNT, **fields):
    from battle_conquest.battle_report import report_of

    return owned(report_of(results(arenaUniqueID=arena, common={'arenaCreateTime': start},
                                   vehicle=fields), constants=Bonus), account)


def check_battle_history_delivery():
    from battle_conquest import battle_history, report_queue
    from battle_conquest.local_store import save_json

    directory = tempfile.mkdtemp(prefix='bc-history-')
    try:
        store = os.path.join(directory, 'reports.json')
        start = battle_history.game_started_at()
        save_json(store, {'schema': 2, 'reports': []})
        queue = report_queue.Queue(store)
        check('an existing schema 2 file starts with an empty history', queue.history(HERE, OWNER) == [])
        reports = [_report(arena, start + arena) for arena in range(1, 14)]
        for report in reversed(reports):
            queue.add(report)
        queue.add(_report(13, start + 13, OTHER_ACCOUNT))
        session, sender = _sender(queue)
        sender.drain()
        request = session.sent[0]['body']['battles']
        check('history evidence stays local and pending reports stay out of the history',
              len(request) == 13 and 'history_observations' not in request[0]
              and not queue.history(HERE, OWNER))
        answer = _took(12, rejected=1)
        answer['results'][1]['status'] = 'duplicate'
        sender._account.account = OTHER_ACCOUNT
        _answer(session, 200, answer)
        rows = queue.history(HERE, OWNER)
        check('only the ten newest confirmed battles appear, ordered by battle time',
              [row['arena'] for row in rows] == [str(arena) for arena in range(12, 2, -1)])
        check('a confirmation arriving after a switch is recorded on the original account only',
              not queue.history(HERE, OTHER) and not queue.history(THERE, OWNER)
              and _queued_arenas(queue) == [(ACCOUNT, '1'), (OTHER_ACCOUNT, '13')])

        queue = report_queue.Queue(store)
        later = _report(12, start + 12, freeXP=0, originalFreeXP=0)
        queue.add(later)
        session, sender = _sender(queue)
        sender.drain()
        _answer(session, 200, {'results': [{'index': 1, 'status': 'duplicate'}]})
        rows = queue.history(HERE, OWNER)
        check('an enriched duplicate fills an existing row and preserves zero and missing values',
              len(rows) == 10 and rows[0]['arena'] == '12' and rows[0]['values']['free_xp_total'] == 0
              and 'credits_net' not in rows[0]['values'])

        session, other_sender = _sender(queue, account=OTHER_ACCOUNT)
        other_sender.drain()
        _answer(session, 200, _took(1))
        check('two accounts can acknowledge the same arena independently',
              queue.history(HERE, OTHER)[0]['arena'] == '13' and len(queue.history(HERE, OWNER)) == 10)

        original_save = report_queue.save_json
        def fail(*args):
            raise IOError('test: disk full')
        report_queue.save_json = fail
        try:
            check('a failed clear leaves the existing rows visible',
                  not queue.clear_history(HERE, OWNER) and len(queue.history(HERE, OWNER)) == 10)
        finally:
            report_queue.save_json = original_save
        check('the account can clear the persisted history', queue.clear_history(HERE, OWNER))
        queue = report_queue.Queue(store)
        check('a reload sees the cleared history, the other account and the pending report',
              not queue.history(HERE, OWNER) and len(queue.history(HERE, OTHER)) == 1
              and _queued_arenas(queue) == [(ACCOUNT, '1')])
        session, sender = _sender(queue)
        sender.drain()
        _answer(session, 200, _took(1))
        check('a new confirmation repopulates the cleared history', queue.history(HERE, OWNER)[0]['arena'] == '1')
    finally:
        shutil.rmtree(directory)


def _queued_arenas(queue):
    return sorted((report['account'], report['arena_unique_id']) for report in queue.all())


def check_battle_history_window():
    from battle_conquest import battle_history, i18n
    from battle_conquest.battle_history_view import HistoryWindow
    from battle_conquest.quest_garage_input import Input
    from battle_conquest.report_queue import Queue
    from battle_conquest.runtime.session import Session
    from battle_conquest.settings_window import HISTORY_VAR, LINKAGE, SettingsWindow

    gui, roots, resolution, _, _, _ = native_gui()
    resolution[:] = [800.0, 600.0]
    keys, game = types.ModuleType('Keys'), types.ModuleType('game')
    keys.KEY_LEFTMOUSE, keys.KEY_ESCAPE = 256, 27
    original_key = game.handleKeyEvent = lambda event: gui.handleKeyEvent(event) or 'game-key'
    original_mouse = game.handleMouseEvent = lambda event: gui.handleMouseEvent(event) or 'game-mouse'
    before = dict((name, sys.modules.get(name)) for name in ('GUI', 'Keys', 'game', 'gui.modsSettingsApi'))
    sys.modules.update(GUI=gui, Keys=keys, game=game)
    directory = tempfile.mkdtemp(prefix='bc-history-window-')
    session = Session(88)
    menu_session = _Session()
    try:
        places = _places()
        places.url = HERE
        queue = Queue(os.path.join(directory, 'reports.json'))
        start = battle_history.game_started_at()
        current = _report(1, start + 60, originalXP=800, dailyXPFactor10=20,
                          freeXP=0, originalFreeXP=0, originalCredits=12000,
                          autoLoadCost=[13500, 99], autoRepairCost=2000)
        current['quest_details'].setdefault('metrics', {})['credits_net'] = -3500
        late = _report(2, start - 60)
        for report in (current, late):
            queue.add(report)
        delivery, sender = _sender(queue)
        sender.drain()
        _answer(delivery, 200, _took(2))
        live, garage = [ACCOUNT], [True]
        history = HistoryWindow(session, queue, places, lambda: garage[0], lambda: live[0])
        check('reloading the history code in the same game keeps the session start',
              reload(battle_history).game_started_at() == start)
        api = _install_api()
        window = SettingsWindow(menu_session, _Site(places), places, history=history)
        window.install()
        api.open()
        check('settings offers an entry to the battle history', (HISTORY_VAR, 'Open') in _buttons(api.visible['column2']))
        for handler in api.onButtonClicked.handlers:
            handler(LINKAGE, HISTORY_VAR)
        menu_session.run_later()
        parts = dict(history._panel.children)
        check('the native table shows all seven columns and separates late battles from the current session',
              len(parts['header'].children) == 7 and 'current0_xp_total' in parts and 'previous0_xp_total' in parts
              and 'current1_xp_total' not in parts and len(roots) == 1)
        check('the row displays the mode and counters from the result',
              parts['current0_mode'].text == u'ranked' and parts['current0_damage_dealt'].text == u'3 120'
              and parts['current0_frags'].text == u'3')
        check('the date is fitted within its column and the table is within the viewport',
              not parts['current0_finished_at'].clipped() and not history._panel.clipped())

        def event(x, y, down=True, key=keys.KEY_LEFTMOUSE):
            return type('Event', (object,), {
                'key': key, 'cursorPosition': (x * 2.0 / resolution[0] - 1, 1 - y * 2.0 / resolution[1]),
                'isKeyDown': lambda self: down, 'isMouseButton': lambda self: key == keys.KEY_LEFTMOUSE})()

        def unexpected(*args):
            raise AssertionError('the garage panel took input from the open history')

        garage_panel = type('Panel', (object,), {
            'root': type('Root', (object,), {'visible': True})(), 'scroller': None,
            'pointer': unexpected, 'pointer_move': unexpected,
            'garage': type('Garage', (object,), {'garage': lambda self: True, 'ready': lambda self: True})(),
        })()
        Input(session, garage_panel, blocked=history.active).install()

        x, y = history._panel.screen_position()
        for name, amount, detail in (('xp_total', '1 420', 'Base XP 800'),
                                     ('free_xp_total', '0', 'Base free XP 0'),
                                     ('credits_net', '-3 500', 'Ammunition 13 500')):
            rect = next(rect for rect, row, key, _ in history._targets if key == name and row['arena'] == '1')
            game.handleMouseEvent(event(x + rect[0] + 4, y + rect[1] + 4))
            check('hover shows the matching total and detail for ' + name,
                  history._tooltip.visible and amount in history._tooltip_text.text
                  and detail in history._tooltip_text.text and not history._tooltip.clipped())
        game.handleMouseEvent(event(0, 0))
        check('moving away closes the tooltip', not history._tooltip.visible)

        live[0] = OTHER_ACCOUNT
        garage_panel.root.visible = False
        check('a stale window cannot clear the original account after switching',
              game.handleKeyEvent(event(0, 0)) == 'game-key' and not roots and len(queue.history(HERE, OWNER)) == 2)
        live[0] = ACCOUNT
        history.open()
        fields = dict((key, 200) for key, _ in battle_history.DETAILS['credits_net'])
        fields.update(autoLoadCost=[1000, 0], autoEquipCost=[1000, 0, 0], autoEquipBoostersCost=[1000, 0, 0])
        for arena in range(3, 11):
            report = _report(arena, start + arena * 60, **fields)
            report['quest_details'].setdefault('metrics', {})['credits_net'] = -10000000
            queue.add(report)
        sender.drain()
        _answer(delivery, 200, _took(8))
        resolution[:] = [640.0, 480.0]
        language, identity = i18n._language, i18n._identity
        try:
            i18n._language, i18n._identity = 'fr', None
            history.refresh()
            check('ten rows fit within the compact French viewport', not history._panel.clipped())
            rect = next(rect for rect, row, key, _ in history._targets if row['arena'] == '10' and key == 'credits_net')
            x, y = history._panel.screen_position()
            game.handleMouseEvent(event(x + rect[0] + 4, y + rect[1] + 4))
            check('a long credit breakdown fits in two columns on a compact screen',
                  history._tooltip.visible and history._tooltip_more.visible and not history._tooltip.clipped())
        finally:
            i18n._language, i18n._identity = language, identity
        clear = dict(history._panel.children)['clear']
        x, y = clear.screen_position()
        game.handleKeyEvent(event(x + 8, y + 8))
        game.handleKeyEvent(event(x + 8, y + 8, False))
        parts = dict(history._panel.children)
        check('the clear button preserves the current session band in an empty table',
              'current' in parts and 'empty' in parts and 'previous' not in parts)
        game.handleKeyEvent(event(0, 0, False, keys.KEY_ESCAPE))
        check('Escape closes the history, leaving regular input available', not roots)
        history.open()
        garage[0] = False
        history.refresh()
        check('the history closes on leaving the garage', not roots)
        garage[0] = True
        history.open()
        check('session shutdown removes the table and restores game hooks by identity',
              session.close() and not roots and game.handleKeyEvent is original_key
              and game.handleMouseEvent is original_mouse)
    finally:
        for close in reversed(menu_session.closers):
            close()
        session.close()
        for name, module in before.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        shutil.rmtree(directory)
