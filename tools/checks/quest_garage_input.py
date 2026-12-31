"""Drive real panel actions through the session-owned game input hooks."""
import os
import shutil
import sys
import tempfile
import types

from checks.common import check
from checks.native_gui import native_gui
from checks.report_sender import _Session, _Response


def check_quest_garage_input():
    from battle_conquest import i18n
    from battle_conquest.quest_garage import Garage
    from battle_conquest.quest_garage_input import Input
    from battle_conquest.quest_garage_view import Panel
    from battle_conquest.destinations import Destination, battles_url
    from battle_conquest.runtime.session import Session

    gui, roots, resolution, cursor, node, modes = native_gui()
    keys = types.ModuleType('Keys')
    keys.KEY_LEFTMOUSE, keys.KEY_RETURN, keys.KEY_ESCAPE, keys.KEY_BACKSPACE = 256, 13, 27, 8
    keys.KEY_UPARROW, keys.KEY_DOWNARROW = 200, 208
    previous = dict((name, sys.modules.get(name)) for name in ('GUI', 'Keys'))
    sys.modules.update(GUI=gui, Keys=keys)
    directory = tempfile.mkdtemp(prefix='bc-garage-input-')
    ownership = Session(958)
    panel = Panel(None, store=os.path.join(directory, 'panel.json'))
    visits = []
    panel.open_site = lambda: visits.append('site')
    try:
        panel.visible(True)
        in_garage = [True]
        transport = _Session()
        account = type('Account', (object,), {'account': '500883375'})()
        places = type('Places', (object,), {'current': Destination(battles_url(), enabled=True, modes=['random'], secret='a' * 64)})()
        garage = Garage(transport, account, places, panel, garage=lambda: in_garage[0], ready=lambda: in_garage[0], platoon=lambda: [], now=lambda: 100.0)
        garage.key = garage.identity()
        garage.data = {'schema': 1, 'config': {'version': 1, 'selection': '', 'mode': 'manual', 'manual_ids': [2]},
                       'choices': [], 'selected': None, 'players': []}
        panel.render(garage)
        game = types.ModuleType('game')
        delegated = []
        def original_key(event):
            delegated.append(('key', event))
            gui.handleKeyEvent(event)
            return 'game-key'
        def original_mouse(event):
            delegated.append(('mouse', event))
            gui.handleMouseEvent(event)
            return 'game-mouse'
        game.handleKeyEvent, game.handleMouseEvent = original_key, original_mouse
        router = Input(ownership, panel, game)
        router.install()

        def event(x, y, down=True, key=256, dz=0, character=None):
            return type('Event', (object,), {
                'key': key, 'dz': dz, 'character': character,
                'cursorPosition': (x * 2.0 / resolution[0] - 1, 1 - y * 2.0 / resolution[1]),
                'isKeyDown': lambda self: down, 'isMouseButton': lambda self: key == 256})()

        def center(component):
            x, y = component.screen_position()
            return x + component.width / 2, y + component.height / 2

        def click(component, release=None):
            x, y = center(component)
            game.handleKeyEvent(event(x, y))
            rx, ry = release or (x, y)
            return game.handleKeyEvent(event(rx, ry, False))

        start = panel.position
        x, y = start[0] + 100, start[1] + 20
        safe = True
        try:
            gui.handleKeyEvent(event(x, y))
        except TypeError:
            safe = False
        check('native GUI dispatch cannot enter the unsupported KeyEvent conversion bridge', safe)
        check('left mouse down on the header starts dragging through game input',
              game.handleKeyEvent(event(x, y)) is True and panel.drag is not None)
        game.handleMouseEvent(event(x + 700, y + 200))
        check('dragging continues after the cursor leaves the original window',
              abs(panel.position[0] - start[0] - 700) < 0.001 and abs(panel.position[1] - start[1] - 200) < 0.001)
        game.handleKeyEvent(event(x + 700, y + 200, False))
        restored = Panel(None, store=panel.store)
        check('releasing the mouse ends dragging and persists its pixel position',
              panel.drag is None and restored.position == panel.position)
        check('garage mouse and keyboard commands outside the window are delegated',
              game.handleKeyEvent(event(1, 1)) == 'game-key' and game.handleMouseEvent(event(1, 1)) == 'game-mouse'
              and game.handleKeyEvent(event(1, 1, key=65, character='a')) == 'game-key')
        check('the dashboard pins the objective and reload, reserving editor buttons for drafts',
              panel.root.textureName.endswith('/panel.dds') and panel.header.textureName.endswith('/header.dds')
              and panel.selector.visible and [b.visible for b in panel.buttons] == [False, False, False, True])
        click(panel.site_button, release=(1, 1))
        click(panel.site_button)
        check('Site opens once on release inside the button without dragging or polling',
              visits == ['site'] and not transport.sent and panel.drag is None)
        click(panel.fold_button)
        check('the Collapse button keeps only the header visible',
              panel.collapsed and panel.root.height == 64 and not panel.region.visible and not any(b.visible for b in panel.buttons))
        click(panel.site_button)
        check('the collapsed header still opens the site', visits == ['site', 'site'])
        click(panel.fold_button)
        check('Expand restores the content and controls', not panel.collapsed and panel.region.visible)
        x, y = center(panel.selector)
        game.handleMouseEvent(event(x, y))
        check('the objective selector has a baked hover state', panel.selector.textureName.endswith('/hover.dds'))
        game.handleMouseEvent(event(1, 1))
        check('leaving an action restores its normal surface', panel.selector.textureName.endswith('/button.dds'))
        def target(command):
            return next(node for node, name, _, _ in panel.content.targets if name == command)

        i18n.install(ownership, account, places)
        original_size = resolution[:]
        choices = [{'key': 'individual:%s' % i, 'title': 'Objective %s' % i, 'status': 'active'}
                   for i in range(1, 31)]
        garage.data.update(choices=choices, selected=choices[26])
        garage.data['config']['selection'] = choices[26]['key']
        for language in ('fr', 'en'):
            i18n.accept({'language': language, 'account_id': account.account}, account.account, places.current.secret)
            for width, height in ((1280, 720), (1920, 1080), (2560, 1440)):
                resolution[:] = width, height
                panel.render(garage)
                click(panel.selector)
                rows = panel.content.targets
                check('opening reveals the selected objective', panel.content.focus == 'individual:27'
                      and panel.contains(rows[27][0], center(rows[27][0])) and i18n.locale() == language)
                node.additions = node.measurements = 0
                for unused in range(10):
                    game.handleKeyEvent(event(1, 1, key=keys.KEY_UPARROW))
                print('Picker %s %dx%d: %d additions, %d measurements' %
                      (language, width, height, node.additions, node.measurements))
                check('ten moves reuse the measured rows and reveal the new focus',
                      node.additions == node.measurements == 0 and panel.content.targets is rows
                      and panel.content.focus == 'individual:17' and panel.contains(rows[17][0], center(rows[17][0]))
                      and panel.content.focus_bar.position[1] == rows[17][0].position[1])
                panel.scroller.wheel(-120)
                check('scrolling moves only the viewport and scrollbar', node.additions == node.measurements == 0
                      and panel.content.node.position[1] == -panel.scroll)
                garage.busy = object()
                panel.render(garage)
                game.handleKeyEvent(event(1, 1, key=keys.KEY_DOWNARROW))
                check('disabled rows ignore navigation and hide their focus marker',
                      panel.content.focus == 'individual:17' and not panel.content.focus_bar.visible)
                garage.busy = None
                panel.render(garage)
                check('refresh restores the focus marker without replacing stable rows',
                      panel.content.targets is rows and panel.content.focus_bar.visible)
                game.handleKeyEvent(event(1, 1, key=keys.KEY_ESCAPE))
        resolution[:] = original_size

        garage.data['choices'] = [
            {'key': 'session:2', 'title': 'Long challenge ' * 10, 'status': 'active'},
            {'key': 'individual:1', 'title': 'First quest', 'status': 'active'}]
        garage.data['choices'] += [{'key': 'event:%s' % index, 'title': 'Cup %s' % index,
                                    'status': 'registration'} for index in range(12)]
        garage.data['selected'] = garage.data['choices'][0]
        garage.data['config']['selection'] = 'session:2'
        panel.render(garage)
        click(panel.selector)
        check('the selected row has a marker, and categories follow the integrated card order',
              [key for _, _, _, key in panel.content.targets[:3]] == ['', 'individual:1', 'session:2']
              and panel.content.focus == 'session:2' and panel.content.targets[2][2] == 'primary'
              and not panel.selection.clipped())
        check('an open picker leaves unrelated garage shortcuts alone',
              game.handleKeyEvent(event(1, 1, key=65)) == 'game-key')
        x, y = center(panel.content.targets[2][0])
        game.handleMouseEvent(event(x, y))
        game.handleKeyEvent(event(x, y))
        game.handleKeyEvent(event(1, 1, key=keys.KEY_UPARROW))
        game.handleKeyEvent(event(x, y, down=False))
        check('keyboard movement cancels a pending row click', not transport.sent and panel.pressed is None)
        focused = panel.content.targets[1][0]
        check('keyboard focus moves independently of the selection', panel.content.focus == 'individual:1'
              and focused.textureName.endswith('/hover.dds') and panel.content.targets[2][0].textureName.endswith('/primary.dds'))
        panel.scroll = focused.position[1] + focused.height - 1
        panel.layout()
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        check('Enter reveals a row with only its bottom pixel visible without saving',
              not transport.sent and panel.content.focus == 'individual:1'
              and panel.scroll == focused.position[1] and focused.height <= panel.region.height)
        check('holding Enter cannot confirm the newly revealed row',
              game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN)) is True and not transport.sent)
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        check('the next Enter saves exactly the focused objective using the existing config version',
              len(transport.sent) == 1 and transport.sent[0]['body']['selection'] == 'individual:1'
              and transport.sent[0]['body']['version'] == 1 and panel.content.focus is None)
        click(panel.selector)
        check('a pending update disables the closed selector',
              panel.content.focus is None and panel.selector.textureName.endswith('/disabled.dds'))
        transport.sent.pop(0)['answer'](_Response(503))
        click(panel.selector)
        for unused in range(12):
            game.handleKeyEvent(event(1, 1, key=keys.KEY_DOWNARROW))
        last = panel.content.targets[-1][0]
        check('keyboard navigation reveals a distant objective and rejects clipped clicks',
              panel.scroll > 0 and panel.contains(last, center(last))
              and not panel.contains(target('select'), center(target('select'))))
        x, y = center(panel.region)
        game.handleMouseEvent(event(x, y, dz=120000))
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        check('Enter first reveals a choice scrolled out of view instead of committing it',
              not transport.sent and panel.contains(last, center(last)))
        panel.scroll = last.position[1] - panel.region.height + 1
        panel.layout()
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        check('Enter reveals a row with only its top pixel visible without saving',
              not transport.sent and panel.scroll + panel.region.height == last.position[1] + last.height)
        garage.data['choices'].insert(2, garage.data['choices'].pop())
        panel.render(garage)
        focused = panel.content.targets[3][0]
        check('reordering the menu keeps the focused option visible',
              panel.content.focus == 'event:11' and panel.contains(focused, center(focused)))
        original_size = resolution[:]
        resolution[:] = 320, 480
        garage.data['choices'][2]['title'] = u'W' * 256
        panel.render(garage)
        tall = panel.content.targets[3][0]
        panel.scroll = tall.position[1] + 30
        panel.layout()
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        check('oversized rows reveal their beginning on a small screen',
              tall.height > panel.region.height and not transport.sent and panel.scroll == tall.position[1])
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        game.handleKeyEvent(event(1, 1, down=False, key=keys.KEY_RETURN))
        check('the next Enter can confirm an oversized row', transport.sent[0]['body']['selection'] == 'event:11')
        transport.sent.pop(0)['answer'](_Response(503))
        resolution[:] = original_size
        garage.data['choices'][2]['title'] = 'Cup 11'
        panel.render(garage)
        click(panel.selector)
        game.handleKeyEvent(event(1, 1, key=keys.KEY_DOWNARROW))
        garage.data['choices'].append(garage.data['choices'].pop(2))
        panel.render(garage)
        garage.data['selected'] = garage.data['choices'][1]
        garage.data['config'].update(selection='individual:1', version=2)
        panel.render(garage)
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        check('a changed server selection closes the old menu without overwriting it',
              panel.content.focus is None and not transport.sent)
        click(panel.selector)
        game.handleKeyEvent(event(1, 1, key=keys.KEY_DOWNARROW))
        expired = garage.data['choices'].pop(0)
        panel.render(garage)
        game.handleKeyEvent(event(1, 1, key=keys.KEY_RETURN))
        check('losing the focused choice during refresh cannot clear the saved selection',
              panel.content.focus is None and not transport.sent)
        garage.data['choices'].insert(0, expired)
        garage.data['selected'] = None
        garage.data['selection_hidden'] = True
        hidden = garage.data['choices'].pop(1)
        panel.render(garage)
        click(panel.selector)
        check('a hidden saved objective still allows opening the selector', panel.content.focus == u'')
        garage.data['choices'].insert(1, hidden)
        garage.data['selected'] = hidden
        garage.data.pop('selection_hidden')
        game.handleKeyEvent(event(1, 1, key=keys.KEY_ESCAPE))
        check('Escape closes the menu without writes', panel.content.focus is None and not transport.sent)
        click(panel.selector)
        click(panel.content.targets[1][0])
        check('mouse selection saves the clicked key directly', transport.sent[0]['body']['selection'] == 'individual:1')
        transport.sent.pop(0)['answer'](_Response(503))
        click(panel.selector)
        panel.visible(False, preserve_draft=True)
        panel.visible(True)
        panel.render(garage)
        check('hiding the panel closes the selector and releases keyboard input',
              panel.content.focus is None and game.handleKeyEvent(event(1, 1, key=65)) == 'game-key')
        click(target('mode'))
        check('the comparison header switches back to platoon tracking',
              transport.sent[0]['body']['mode'] == 'platoon')
        transport.sent.pop(0)['answer'](_Response(503))
        click(target('manage'), release=(1, 1))
        check('releasing a button outside it cancels the click', panel.editing is None)
        click(target('manage'))
        check('Edit players opens a distinct input field and Save/Cancel controls',
              panel.editing == u'2' and panel.input_box.visible
              and [label.text for label in panel.button_labels[:2]] == [u'Save', u'Cancel'])
        click(panel.buttons[2])
        game.handleKeyEvent(event(1, 1, key=52, character=u'4'))
        check('Clear followed by keyboard input searches names without adding an arbitrary ID', panel.editing == u'' and panel.picker.query == u'4')
        panel.picker.results = [{'id': 4, 'username': u'Player Four'}]
        panel.render(garage)
        click(panel.picker.result_rows[0][0])
        check('clicking a name suggestion selects its hidden identifier', panel.editing == u'4' and not panel.picker.query)
        click(panel.buttons[0])
        check('Save sends the draft once and disables writes while the answer is pending',
              len(transport.sent) == 1 and transport.sent[0]['body']['manual_ids'] == [4]
              and id(panel.buttons[0]) in panel.disabled)
        click(panel.buttons[0])
        check('clicking a disabled Save cannot duplicate the request', len(transport.sent) == 1)
        transport.sent.pop(0)['answer'](_Response(503))
        check('a failed Save preserves the visible draft and exposes the offline state',
              panel.editing == u'4' and panel.input_box.visible and 'Offline' in panel.footer.text)
        click(panel.buttons[1])
        check('Cancel closes the editor without saving', panel.editing is None and not transport.sent)
        click(target('manage'))
        game.handleKeyEvent(event(1, 1, key=27))
        check('Escape closes the editor and its key release cannot open the game menu',
              panel.editing is None and game.handleKeyEvent(event(1, 1, down=False, key=27)) is True)
        feedback = {'stage': 'confirming', 'source': 'local', 'totals': {'damage_dealt': 650}}
        garage.feedback = type('Feedback', (object,), {'snapshot': lambda self: feedback})()
        panel.render(garage)
        before = panel.content.height
        click(target('battle'))
        check('the last battle expands on demand', panel.content.expanded and panel.content.height > before)
        click(target('battle'))
        check('the last battle folds back to one row', not panel.content.expanded and panel.content.height == before)
        feedback['stage'] = 'rejected'
        panel.render(garage)
        check('a rejected receipt is also visible in the pinned footer', 'Battle rejected' in panel.footer.text)
        game.handleMouseEvent(event(*center(target('battle'))))
        check('hover keeps the receipt warning on a high-contrast background',
              target('battle').textureName.endswith('/button.dds'))
        saved, garage.data = garage.data, None
        panel.render(garage)
        check('a rejection before the first successful poll remains visible offline',
              'Battle rejected' in panel.footer.text and 'Offline' in panel.footer.text)
        garage.data, garage.feedback = saved, None
        score = {'available': True, 'battles': 12, 'totals': {'damage': 350}, 'updated_at': None}
        garage.data['criteria'] = [{'criterion_type': 'damage', 'target_value': 1000}] * 10
        garage.data['players'] = [{'username': 'Test player %s' % i, 'participant': True, 'official': score, 'estimate': score} for i in range(5)]
        panel.render(garage)
        x, y = center(panel.region)
        game.handleMouseEvent(event(x, y, dz=-120))
        check('long content scrolls inside its region while all action buttons remain accessible',
              panel.scroll > 0 and panel.track.visible and all(not button.clipped() for button in panel.buttons)
              and panel.root.position[1] + panel.root.height <= resolution[1] - 16)
        game.handleMouseEvent(event(x, y, dz=-120000))
        check('scrolling is bounded at the final row', panel.scroll == panel.overflow)
        check('wheel events outside the card continue to reach the game', game.handleMouseEvent(event(1, 1, dz=-120)) == 'game-mouse')
        x, y = panel.position[0] + 100, panel.position[1] + 20
        game.handleKeyEvent(event(x, y))
        in_garage[0] = False
        check('battle immediately stops a drag and delegates input even before the next visibility tick',
              game.handleMouseEvent(event(x + 50, y + 50)) == 'game-mouse' and panel.drag is None
              and game.handleKeyEvent(event(x, y, False)) == 'game-key')
        check('native GUI dispatch also stays passive in battle before the visibility tick', not gui.handleKeyEvent(event(x, y)))
        in_garage[0] = True
        panel.visible(False)
        check('a hidden panel never captures game commands', game.handleKeyEvent(event(x, y)) == 'game-key')
        ownership.close()
        panel.close()
        check('session teardown restores game input handlers by identity and releases the native root',
              game.handleKeyEvent is original_key and game.handleMouseEvent is original_mouse and not roots and not router.owned_keys)
    finally:
        ownership.close()
        panel.close()
        for name, module in previous.items():
            if module is None:
                del sys.modules[name]
            else:
                sys.modules[name] = module
        shutil.rmtree(directory)
