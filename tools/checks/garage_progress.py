# -*- coding: utf-8 -*-
"""Only confirmed comparable totals contribute to the garage card bars."""
import os

from checks.common import check
from checks.garage_fallback import garage_display


def check_garage_progress():
    from battle_conquest import i18n

    with garage_display() as client:
        display = client.display
        score = {'available': True, 'battles': 2, 'totals': {'damage_dealt': 12465},
                 'updated_at': '1970-01-01 00:01:19'}
        player = {'username': 'Self', 'participant': True, 'official': score}
        criterion = {'criterion_type': 'damage_dealt', 'target_value': 100000}
        data = {'criteria': [criterion], 'players': [player], 'pending_progress': {'criteria': {'damage_dealt': 451}},
                'choices': [{'key': 'individual:1', 'title': 'First', 'status': 'settled'},
                            {'key': 'individual:2', 'title': 'Second', 'status': 'active'}]}
        client.garage.data = data

        def row():
            return display.snapshot(True)['criteria'][0]

        item = row()
        check('the bar and remaining amount use only the confirmed score',
              item['percent'] == 12 and item['target'] == '100 000' and item['remaining'] == '87 535 left'
              and item['pending'] == '+451 pending')
        check('the card distinguishes recent from active choices independently of language',
              [choice['closed'] for choice in display.snapshot(True)['choices']] == [True, False])
        check('the card shows a short age', display.snapshot(True)['status'].endswith('21 s ago'))
        client.time += 60
        check('the card switches to whole minutes', display.snapshot(True)['status'].endswith('1 min ago'))
        client.time += 3600
        client.garage.offline = True
        check('an offline snapshot keeps its actual age', display.snapshot(True)['status'] == u'Offline · Updated 1 h 1 min ago')
        language, identity = i18n._language, i18n._identity
        try:
            i18n._language, i18n._identity = 'fr', None
            check('French card labels include source, status, progress and age',
                  row()['remaining'] == u'Reste 87 535' and row()['pending'] == u'+451 en attente'
                  and display.snapshot(True)['choices'][1]['status'] == u'En cours'
                  and display.snapshot(True)['status'] == u'Hors ligne · Mise à jour il y a 1 h 1 min')
        finally:
            i18n._language, i18n._identity = language, identity

        score['totals']['damage_dealt'] = 99999
        check('rounding cannot finish an objective', row()['percent'] == 99 and row()['remaining'] == '1 left')
        score['totals']['damage_dealt'] = 0
        check('zero remains a measured result', row()['percent'] == 0)
        for field in ('comparable', 'disqualified', 'available'):
            player['official'] = dict(score, **{field: field == 'disqualified'})
            check('no misleading bar for %s' % field, 'percent' not in row() and 'remaining' not in row())
        player['official'] = score
        player['participant'] = False
        check('a followed score never implies participation', 'percent' not in row() and not row()['pending'])
        player['participant'] = 'false'
        check('an ambiguous participant flag cannot confirm progress',
              'percent' not in row() and 'remaining' not in row() and not row()['pending'])
        player['participant'] = True
        player['estimate'] = dict(score, totals={'damage_dealt': 26}, updated_at='1970-01-01 00:00:19')
        for field, value in (('comparable', 0), ('available', 'false')):
            player['official'] = dict(score, **{field: value})
            item = row()
            check('ambiguous %s suppresses progress' % field,
                  item['values']['official'] == '?' and 'percent' not in item and 'remaining' not in item)
            check('an ambiguous official score keeps the valid estimate and its age',
                  item['values']['estimate'] == '26' and display.snapshot(True)['status'].endswith('1 h 2 min ago'))
        player['official'] = score
        check('confirmed zero hides the estimate and its timestamp',
              'estimate' not in row()['values'] and display.snapshot(True)['status'].endswith('1 h 1 min ago'))
        del player['estimate']
        for flag in ('', 0, 'rule_violation'):
            player['official'] = dict(score, disqualified=flag)
            check('an ambiguous disqualification flag cannot confirm progress',
                  'percent' not in row() and 'remaining' not in row())
        for flag in (None, False):
            player['official'] = dict(score, disqualified=flag)
            check('an explicit absence of disqualification preserves zero progress', row()['percent'] == 0)
        player['official'] = score
        for target in (0, None, -1, True, '100'):
            criterion['target_value'] = target
            check('invalid targets suppress progress', 'percent' not in row())
            if target in (None, True, '100'):
                check('malformed targets stay unknown', row()['target'] == '?')
        criterion['target_value'] = 100
        for value in (False, True, '25'):
            score['totals']['damage_dealt'] = value
            player['estimate'] = dict(score)
            item = row()
            check('malformed scores never appear as numbers',
                  item['values'] == {'official': '?', 'estimate': '?'} and 'percent' not in item)
        del player['estimate']
        score.update(known_totals={'damage_dealt': True}, totals={'damage_dealt': None})
        check('a boolean cannot become a partial score', row()['values']['official'] == '?')
        score.update(incomplete=True, known_totals={'damage_dealt': 10}, totals={'damage_dealt': None})
        check('partial scores keep their uncertainty', 'percent' not in row() and row()['values']['official'] == '10 + ?')
        criterion['criterion_type'] = 'rank'
        score['totals'] = {'rank': 5}
        check('ranks are not cumulative objectives', 'percent' not in row())


def check_compact_mode():
    from battle_conquest import config

    with garage_display() as client:
        check('old preferences default to the full card', not client.display.snapshot(True)['compact'])
        client.command('details')
        client.display.panel.dismiss()
        client.command('compact')
        client.restart()
        preferences = client.display.preferences
        check('compact persists without reviving dismissed fallback',
              client.display.snapshot(True)['compact'] and preferences.fallback_dismissed(123))
        client.command('details')
        client.restart()
        check('visibility changes preserve compact mode', client.display.snapshot(True)['compact'])
        previous = config.SITE, config.REGION
        try:
            config.REGION = 'other'
            check('compact is scoped by region', not preferences.compact(123))
            config.SITE, config.REGION = previous[0] + '/other', previous[1]
            check('compact is scoped by site', not preferences.compact(123))
        finally:
            config.SITE, config.REGION = previous
        old = client.display.scope
        client.account.account = '456'
        client.draw()
        client.command('compact', scope=old)
        check('stale clicks never change a new account', not client.display.snapshot(True)['compact'])
        client.account.account = '123'
        client.draw()
        client.command('compact')
        client.restart()
        check('the full card can be restored permanently', not client.display.snapshot(True)['compact'])

    with garage_display() as client:
        store = client.display.preferences.store
        client.command('details')
        client.command('compact')
        with open(store + '.bak', 'rb') as handle:
            backup = handle.read()
        for bad in ('{', '{"schema":2,"accounts":{}}', '{"schema":1,"accounts":[]}'):
            with open(store, 'wb') as handle:
                handle.write(bad)
            client.restart()
            client.command('compact')
            client.command('details')
            check('display changes still work for this session',
                  client.display.snapshot(True)['compact'] and client.display.panel.shown)
            with open(store, 'rb') as current, open(store + '.bak', 'rb') as previous:
                check('display changes preserve unreadable preferences and the good backup',
                      current.read() == bad and previous.read() == backup)
        os.remove(store)
        client.restart()
        client.command('compact')
        client.restart()
        check('a missing primary can recover the backup and save compact mode',
              client.display.snapshot(True)['compact'] and client.display.panel.shown)
