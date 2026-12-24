"""Account-bound garage snapshots and optimistic configuration writes."""
import json
import time
from urllib import quote

from battle_conquest import config, garage_history, i18n
from battle_conquest import tournament_tracking
from battle_conquest.destinations import battles_url
from battle_conquest.garage_ready import garage_ready
from battle_conquest.report_sender import at_garage, account_number, answer


def platoon_accounts():
    """Only the current small squad, never the complete friends/unit roster."""
    try:
        from gui.prb_control.dispatcher import g_prbLoader
        entity = g_prbLoader.getDispatcher().getEntity()
        from constants import PREBATTLE_TYPE
        squad_types = [getattr(PREBATTLE_TYPE, name, None) for name in
                       ('SQUAD', 'EVENT_SQUAD', 'COMP7_SQUAD', 'EPIC_SQUAD', 'RANKED_SQUAD', 'MAPBOX_SQUAD')]
        if entity.getEntityType() not in [value for value in squad_types if value is not None]:
            return []
        return [str(db_id) for db_id in entity.getPlayers() if db_id][:5]
    except Exception:
        return []


def is_snapshot(data):
    if not isinstance(data, dict) or data.get('schema') != 1:
        return False
    if data.get('automatic_selection') is not None and not isinstance(data['automatic_selection'], basestring):
        return False
    if not tournament_tracking.valid(data.get('tracking')):
        return False
    settings = data.get('config')
    if (not isinstance(settings, dict) or not isinstance(settings.get('version'), (int, long))
            or isinstance(settings['version'], bool) or settings['version'] < 0
            or settings.get('mode') not in ('platoon', 'manual')
            or not isinstance(settings.get('selection'), basestring)
            or not isinstance(settings.get('manual_ids'), list)):
        return False
    choices, players = data.get('choices'), data.get('players')
    manual = data.get('manual_players', [])
    if (not isinstance(manual, list) or len(manual) > 4
            or not all(isinstance(row, dict) and isinstance(row.get('id'), (int, long))
                       and not isinstance(row['id'], bool) and row['id'] > 0
                       and isinstance(row.get('username'), basestring) for row in manual)):
        return False
    if (not isinstance(choices, list) or not isinstance(players, list) or len(players) > 5
            or not all(isinstance(choice, dict) and all(isinstance(choice.get(key), basestring) for key in ('key', 'title', 'status'))
                       and all(choice.get(key) is None or isinstance(choice[key], basestring)
                               for key in ('kind', 'category', 'game_mode')) for choice in choices)
            or not all(isinstance(player, dict) and all(key in player for key in ('username', 'participant')) for player in players)):
        return False
    selected, period = data.get('selected'), data.get('period')
    if selected is not None and (not isinstance(selected, dict) or 'title' not in selected):
        return False
    if period is not None and (not isinstance(period, dict) or not all(key in period for key in ('start', 'end'))):
        return False
    criteria = data.get('criteria', [])
    if not isinstance(criteria, list) or not all(isinstance(c, dict) and isinstance(c.get('criterion_type'), basestring) and 'target_value' in c for c in criteria):
        return False
    for player in players:
        for source in ('official', 'estimate'):
            score = player.get(source)
            if score is None:
                continue
            if (not isinstance(score, dict) or not isinstance(score.get('known_totals', {}), dict)
                    or (score.get('updated_at') is not None and not isinstance(score['updated_at'], basestring))):
                return False
            if score.get('available') and score.get('comparable') is not False:
                if not isinstance(score.get('totals'), dict) or not isinstance(score.get('battles'), (int, long)):
                    return False
    return True


class Garage(object):

    def __init__(self, session, account, places, view, garage=at_garage,
                 platoon=platoon_accounts, now=time.time, ready=garage_ready):
        self.session = session
        self.account = account
        self.places = places
        self.view = view
        self.garage = garage
        self.ready = ready
        self.platoon = platoon
        self.now = now
        self.key = None
        self.data = None
        self.offline = False
        self.unavailable = False
        self.conflict = False
        self.error = None
        self.busy = None
        self.last_poll = 0
        self.last_received = None
        self.history_clock = None
        self.last_sent = None
        self.search_ticket = None
        self.feedback = None
        self.refresh_pending = False
        self.refresh_serial = 0

    def display_data(self):
        data = dict(self.data or {})
        data['battle_feedback'] = self.feedback.snapshot() if self.feedback is not None else None
        return data

    def expire_history(self):
        if self.data is not None and self.history_clock is not None:
            _, _, deadlines = self.history_clock
            if deadlines:
                self.data = garage_history.expire(self.data, deadlines, self.estimated_server_time(self.now()))

    def estimated_server_time(self, now):
        server_time, received_at, _ = self.history_clock
        return server_time + max(0, now - received_at)

    def remember_history(self, data, started_at, received_at):
        stamp = garage_history.utc_timestamp(data.get('server_time'))
        if stamp is None:
            self.history_clock = None
            return
        if self.history_clock is not None:
            # The server stamped the snapshot during the request, to the
            # nearest second below. Keep the previous estimate within that
            # interval so a delayed reply cannot reset a running countdown.
            elapsed = max(0, min(config.API_TIMEOUT, received_at - started_at))
            stamp = max(stamp, min(self.estimated_server_time(received_at), stamp + elapsed + 1))
        self.history_clock = (stamp, received_at, garage_history.deadlines(data))
        self.expire_history()

    def refresh_after_delivery(self):
        self.refresh_serial += 1
        self.refresh_pending = True
        self.last_poll = 0

    def identity(self):
        current = self.places.current
        account = getattr(self.account, 'account', None)
        if (account_number(account) is None or current is None or current.blocked or not current.enabled
                or not current.secret or current.url != battles_url()):
            return None
        return (account, current.url, current.secret)

    def install(self, sender):
        self.session.repeat(1.0, self.tick)
        self.account.on_change(self.tick)
        self.session.on_close(self.view.close)
        if sender is not None:
            def sent():
                if sender.last_sent != self.last_sent:
                    self.last_sent = sender.last_sent
                    if self.feedback is None:
                        self.refresh_after_delivery()
                        self.poll(force=True)
            sender.on_change(sent)
        self.tick()

    def tick(self):
        key = self.identity()
        if key != self.key:
            self.search_ticket = None
            self.key = key
            self.data = None
            self.busy = None
            self.conflict = False
            self.offline = False
            self.unavailable = False
            self.error = None
            self.last_received = None
            self.history_clock = None
            self.last_poll = 0
            self.refresh_pending = False
            self.refresh_serial += 1
            self.view.reset()
        if self.feedback is not None:
            self.feedback.snapshot()
        visible = self.garage() and key is not None
        ready = visible and self.ready()
        self.expire_history()
        self.view.visible(ready and not self.unavailable and (self.data is not None or self.offline),
                          preserve_draft=key is not None and not ready and not self.unavailable)
        if visible:
            self.poll()
        if visible or getattr(self.view, 'renders_unlinked', False) is True:
            self.view.render(self)

    def url(self, history=True):
        return (config.SITE.rstrip('/') + '/api/mod/quest-garage?account_id=%s&region=%s'
                % (account_number(self.key[0]), config.REGION)) + ('&history=recent' if history else '')

    def poll(self, force=False):
        key = self.identity()
        if key is None or key != self.key or not self.garage() or self.busy is not None:
            return
        if not force and not self.refresh_pending and self.now() - self.last_poll < 15.0:
            return
        members = [str(value) for value in self.platoon()
                   if str(value).isdigit() and str(value) != str(key[0])][:4]
        url = self.url() + ('&platoon=' + ','.join(members) if members else '')
        if self.feedback is not None and self.feedback.arena():
            url += '&receipt_arena=' + self.feedback.arena()
        self.request(url, key)

    def request(self, url, key, payload=None, on_saved=None, automatic=False):
        serial = self.refresh_serial
        original_config = dict(self.data['config']) if automatic else None
        expected_config = dict(original_config, selection=self.data['automatic_selection']) if automatic else None
        # A settings POST has no receipt query and cannot replace the fresh
        # read requested by an acknowledged battle.
        if payload is None:
            self.refresh_pending = False
        ticket = object()
        self.busy = ticket
        started_at = self.last_poll = self.now()

        def answered(response):
            if self.busy is not ticket or self.identity() != key or self.key != key:
                return
            self.busy = None
            code = getattr(response, 'responseCode', None)
            data = answer(response)
            if code == 200 and is_snapshot(data):
                i18n.accept(data, key[0], key[2])
            if code == 404:
                # Older servers may not expose garage tracking. Keep the last
                # known unavailable state until a supported response arrives.
                self.unavailable = True
                self.offline = False
                self.view.visible(False)
                return
            if code == 409:
                self.offline = False
                self.conflict = True
                self.error = 'Configuration changed elsewhere. Click Reload before editing.'
            elif code != 200 or not is_snapshot(data):
                self.offline = code != 422
                # An unsuccessful poll cannot replace the instructions for a blocked write.
                if not self.conflict:
                    self.error = 'Invalid configuration or access denied.' if code == 422 else None
            elif automatic and (data['config']['version'] not in (payload['version'], payload['version'] + 1)
                                or any(data['config'][name] != (original_config if data['config']['version'] == payload['version'] else expected_config)[name]
                                       for name in ('selection', 'mode', 'manual_ids'))):
                self.offline = False
                self.conflict = True
                self.error = 'Configuration changed again after saving. Click Reload before editing.'
            elif payload is not None and not automatic and (data['config']['version'] != payload['version'] + 1
                                          or any(data['config'][key] != payload[key] for key in ('selection', 'mode', 'manual_ids'))):
                self.offline = False
                self.conflict = True
                self.error = 'Configuration changed again after saving. Click Reload before editing.'
            else:
                # A poll cannot silently resolve a write conflict. The explicit
                # Reload action is the only way to accept its newer version.
                if not self.conflict:
                    self.data = data
                    self.remember_history(data, started_at, self.now())
                    if self.feedback is not None and serial == self.refresh_serial:
                        self.feedback.accept(data)
                    if payload is not None and on_saved is not None:
                        on_saved()
                self.last_received = self.now()
                self.unavailable = False
                self.offline = False
                self.error = None if not self.conflict else self.error
            if self.garage():
                self.view.render(self)
            if self.refresh_pending:
                self.session.callback(0.0, lambda: self.poll(force=True))
            elif payload is None and code == 200 and is_snapshot(data) and not self.conflict and data.get('automatic_selection'):
                self.session.callback(0.0, self.auto_select)

        try:
            self.session.fetch(url, answered, headers={'X-Mod-Secret': key[2], 'Content-Type': 'application/json'},
                               timeout=config.API_TIMEOUT, method='POST' if payload is not None else 'GET',
                               post_data=json.dumps(payload) if payload is not None else '')
        except Exception:
            # The engine can fail before it installs a response callback. A
            # dead ticket would otherwise block every subsequent garage poll.
            self.busy = None
            self.offline = True
            if not self.conflict:
                self.error = None
            return False
        return True

    def auto_select(self):
        if (not self.data or self.conflict or self.busy is not None or not self.garage()
                or self.identity() != self.key or getattr(self.view, 'editing', None) is not None):
            return
        self.expire_history()
        selected = self.data.get('automatic_selection')
        if selected and selected != self.data['config']['selection']:
            return self.request(self.url().replace('/quest-garage?', '/quest-garage/auto-select?'), self.key,
                                {'version': self.data['config']['version']}, automatic=True)

    def save(self, expected_version=None, on_saved=None, **changes):
        if self.data is None or self.conflict or self.busy is not None or not self.garage():
            return
        self.expire_history()
        config_data = dict(self.data['config'])
        visible = (self.data.get('selected') or {}).get('key')
        choices = [choice['key'] for choice in self.data['choices']]
        # The server can display the latest finished quest while retaining
        # an obsolete saved ID. An explicit settings save adopts that visible
        # choice; reads alone and explicit selection changes never do.
        if changes.get('selection') and changes['selection'] not in choices:
            return
        if ('selection' not in changes and not self.data.get('selection_hidden') and config_data['selection']
                and config_data['selection'] not in choices and visible in choices):
            config_data['selection'] = visible
        config_data.update(changes)
        if expected_version is not None:
            config_data['version'] = expected_version
        # identity() can change between input and request; never send one
        # account's draft with another account's secret.
        if self.identity() != self.key:
            self.tick()
            return
        return self.request(self.url(), self.key, config_data, on_saved)

    def search_players(self, query, completed):
        key = self.identity()
        if key is None or key != self.key or not self.garage():
            completed(None)
            return False
        ticket = object()
        self.search_ticket = ticket
        url = self.url(history=False).replace('/quest-garage?', '/quest-garage/players?') + '&q=' + quote(query.encode('utf-8'))
        def answered(response):
            if self.search_ticket is not ticket or self.identity() != key or not self.garage():
                return
            self.search_ticket = None
            data = answer(response)
            rows = data.get('results') if isinstance(data, dict) else None
            valid = (getattr(response, 'responseCode', None) == 200 and isinstance(rows, list)
                     and len(rows) <= 8 and all(isinstance(row, dict) and isinstance(row.get('id'), (int, long))
                     and not isinstance(row['id'], bool) and row['id'] > 0 and isinstance(row.get('username'), basestring)
                     and bool(row['username'].strip()) for row in rows))
            completed(rows if valid else None)
        try:
            self.session.fetch(url, answered, headers={'X-Mod-Secret': key[2]}, timeout=config.API_TIMEOUT)
        except Exception:
            if self.search_ticket is ticket:
                self.search_ticket = None
                completed(None)
            return False
        return True

    def reload(self):
        if self.busy is not None:
            return
        self.conflict = False
        self.error = None
        self.poll(force=True)

    def next_quest(self):
        if not self.data:
            return
        self.expire_history()
        keys = [''] + [choice['key'] for choice in tournament_tracking.ordered(self.data['choices'])]
        current = (self.data.get('selected') or {}).get('key', self.data['config']['selection'])
        index = keys.index(current) if current in keys else 0
        self.save(selection=keys[(index + 1) % len(keys)])

    def toggle_mode(self):
        if self.data:
            self.save(mode='manual' if self.data['config']['mode'] == 'platoon' else 'platoon')
