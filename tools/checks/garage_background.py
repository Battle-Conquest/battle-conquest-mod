"""Work that should stop with the native window or run only once per reply."""
import json
import sys

from checks.common import check
from checks.garage_fallback import garage_display
from checks.native_gui import native_gui
from checks.report_sender import _answer


def snapshot(title):
    choice = {'key': 'individual:1', 'title': title, 'status': 'active'}
    return {'schema': 1, 'choices': [choice], 'selected': choice, 'players': [],
            'config': {'version': 1, 'selection': choice['key'], 'mode': 'manual', 'manual_ids': []}}


def check_garage_validation():
    from battle_conquest import quest_garage

    validate = quest_garage.is_snapshot
    calls = []
    try:
        quest_garage.is_snapshot = lambda data: calls.append(data) or validate(data)
        with garage_display() as client:
            garage = client.garage
            data = snapshot('Current')
            _answer(garage.session, 200, data)
            check('one validation accepts a garage GET', calls == [data] and garage.data == data)
            garage.save(mode='platoon')
            saved = dict(data, config=dict(data['config'], version=2, mode='platoon'))
            _answer(garage.session, 200, saved)
            check('one validation accepts a settings POST', calls == [data, saved] and garage.data == saved)
            garage.poll(force=True)
            _answer(garage.session, 200, {'schema': 1})
            check('one validation rejects malformed data without replacing the snapshot',
                  len(calls) == 3 and garage.offline and garage.data == saved)
            garage.poll(force=True)
            _answer(garage.session, 409, data)
            check('error responses bypass validation', len(calls) == 3 and garage.conflict)
    finally:
        quest_garage.is_snapshot = validate


def check_garage_background():
    from battle_conquest.quest_garage_view import Panel

    previous = sys.modules.get('GUI')
    sys.modules['GUI'] = native_gui()[0]
    panel = Panel(None, store='background-panel.json')
    try:
        with garage_display() as client:
            garage = client.garage
            client.display.panel = panel
            panel.garage = garage
            panel.dismiss = client.display.dismiss_details
            _answer(garage.session, 200, snapshot('First'))
            client.command('details')
            check('details initially show the active choice', panel.selection.text == 'First')
            layout, layouts = panel.layout, []
            panel.layout = lambda: layouts.append(True) or layout()
            panel.dismiss()
            # The pointer handler renders once more after running the close action.
            panel.render(garage)
            for _ in range(10):
                client.advance(1)
            garage.refresh_after_delivery()
            client.draw()
            _answer(garage.session, 200, snapshot('Updated'))
            check('delivery updates the live card without laying out closed details',
                  not layouts and json.loads(client.display.bridge.payload)['selected']['title'] == 'Updated')
            client.command('details')
            check('reopening lays out the latest choice immediately',
                  layouts and panel.root.visible and panel.selection.text == 'Updated')

            panel.edit()
            panel.picker.type(u'Bo')
            layouts[:] = []
            client.in_garage = False
            for _ in range(10):
                client.advance(1)
            check('battle suspends layout and keeps the editor draft',
                  not layouts and not panel.root.visible and panel.picker.query == u'Bo')
            client.in_garage = True
            client.draw()
            check('returning resumes the draft', layouts and panel.root.visible and panel.picker.query == u'Bo')
            client.ready = False
            client.draw()
            panel.dismiss()
            check('explicit closure still clears a suspended draft', panel.editing is None and not panel.picker.query)
    finally:
        panel.close()
        if previous is None:
            sys.modules.pop('GUI', None)
        else:
            sys.modules['GUI'] = previous
