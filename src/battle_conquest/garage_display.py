"""Two presentations over one authenticated garage controller and one poller."""
import logging
import time
import uuid

from battle_conquest import config, site_link, tournament_tracking
from battle_conquest.display_preferences import Preferences
from battle_conquest.garage_ready import DetailsReady, garage_ready
from battle_conquest.i18n import locale, tr
from battle_conquest.notices import link_info
from battle_conquest.quest_garage_content import criterion_name, number, pending_label, remaining
from battle_conquest.quest_garage_selector import description
from battle_conquest.quest_garage_text import card_status, pending_values, score_number, show_estimate
from battle_conquest.report_sender import account_number, at_garage

_logger = logging.getLogger('battle_conquest.garage_display')
_active = None
CARD_LOADING_GRACE = 30.0

LABELS = ('Compact', 'Compact mode', 'Closed objectives', 'Official',
          'Link my account', 'Account: confirm in your browser', 'Cancel', 'Details',
          'Open Battle-Conquest in your browser',
          'Settings', 'Close', 'No active quest', 'Choose a quest', 'Battle-Conquest', 'MOD ESTIMATE',
          'random', 'ranked', 'stronghold', 'onslaught', 'frontline', 'training', 'other',
          'Quests', 'Challenges', 'Battle FFA', 'Tournaments', 'Map', 'Choose an objective',
          'Unavailable', 'Reload', 'Scroll', 'Sending: paused', 'Quest tracking unavailable',
          'Configuration conflict - Reload', 'Link suspended: link this account again. Reports retained.')


def card_choice(row):
    closed = row.get('status') in ('receiving', 'settled', 'cancelled', 'completed', 'expired', 'failed', 'succeeded')
    return dict(row, status=description(row), closed=closed)


def card_value(score, metric):
    value = score['totals'].get(metric)
    if value is not None:
        return number(value) if score_number(value) else u'?'
    known = score.get('known_totals', {}).get(metric)
    return u'%s + ?' % number(known) if known and score_number(known) else u'?'


def card_criterion(data, player, pending, criterion):
    metric, target = criterion['criterion_type'], criterion['target_value']
    values, official = {}, {}
    for source in ('official', 'estimate'):
        if source == 'estimate' and not show_estimate(player, metric):
            continue
        score = player.get(source)
        if not score or score.get('available') is False or score.get('comparable') is False:
            values[source] = tr(u'Unavailable')
        elif score.get('available') is not True or score.get('comparable', True) is not True:
            values[source] = u'?'
        else:
            values[source] = card_value(score, metric)
            # Sessions send a reason string when disqualified and null otherwise.
            reason = score.get('disqualified')
            if source == 'official' and (reason is None or reason is False):
                official = score
    row = {'label': criterion_name(data, criterion), 'target': number(target) if score_number(target) else u'?',
           'values': values, 'pending': pending_label(pending, metric)}
    # Use the same eligibility as Details. Never project pending or estimated
    # points onto a confirmed total, or round an unfinished objective to 100%.
    left = remaining(metric, official, target) if player.get('participant') is True else u''
    if left:
        row['remaining'] = left
        row['percent'] = max(0, min(100, official['totals'][metric] * 100 // target))
    return row


def on_item(payload):
    if _active is not None:
        _active.command(payload)


class Displays(object):
    renders_unlinked = True

    def __init__(self, session, account, places, site, panel, preferences=None, now=time.time):
        self.session, self.account, self.places, self.site, self.panel = session, account, places, site, panel
        self.preferences = preferences or Preferences()
        self.now = now
        self.bridge = None
        self.garage = None
        self.scope_key = None
        self.scope = None
        self.started = None
        self.allowed = False
        self.notified = set()
        self.restore_scopes = set()
        self.panel.dismiss = self.dismiss_details
        self.panel.open_site = self.open_site

    def open_site(self, from_card=False):
        current = self.places.current
        account = self.account_id()
        if (self.session.alive and at_garage() and account is not None
                and self.account.live_account == self.account.account
                and self.scope_key == (account, current.secret if current else None)
                and (from_card or (self.garage is not None and self.garage.ready()))):
            site_link.open_url(config.OFFICIAL_SITE + '/')

    def account_id(self):
        return account_number(getattr(self.account, 'account', None))

    @property
    def editing(self):
        return self.panel.editing

    def switches(self):
        return self.preferences.get(self.account_id())

    def switch(self, name, value, dismiss_fallback=False):
        previous = self.switches().get(name)
        dismissed = None
        if name == 'widget' and value != previous:
            self.started = None
        if name == 'details' and value is False and (previous is True or dismiss_fallback):
            dismissed = True
        elif name == 'widget' and value is True and previous is False:
            dismissed = False
        self.preferences.set(self.account_id(), name, value, fallback_dismissed=dismissed)
        if dismissed:
            self.panel.visible(False)
        if self.garage is not None:
            self.garage.tick()

    def dismiss_details(self):
        # A fallback must not override an explicit closure on the next launch.
        self.switch('details', False, dismiss_fallback=True)

    def visible(self, visible, preserve_draft=False):
        self.allowed = visible
        self.preserve_draft = preserve_draft

    def reset(self):
        self.panel.reset()
        self.scope_key = None

    def fallback(self, ready):
        if not ready or not self.switches()['widget'] or self.preferences.fallback_dismissed(self.account_id()):
            self.started = None
            return False
        if self.started is None:
            self.started = self.now()
        # Hangar readiness precedes Gameface's first rendered card on a cold
        # start. A late first heartbeat is not an installation failure (#45).
        return (self.bridge is None or not self.bridge.installed
                or (self.now() - self.started >= CARD_LOADING_GRACE and not self.bridge.healthy(self.scope)))

    def render(self, garage):
        self.garage = garage
        current = self.places.current
        key = (self.account_id(), current.secret if current else None)
        if key != self.scope_key:
            self.scope_key, self.scope = key, uuid.uuid4().hex
            self.started = None
        ready = at_garage() and garage_ready() and self.account_id() is not None
        if ready and self.account_id() not in self.restore_scopes:
            self.restore_scopes.add(self.account_id())
            self.restore_notice()
        foreground = ready and garage.ready()
        fallback = self.fallback(foreground)
        if fallback and key not in self.notified:
            self.notified.add(key)
            _logger.warning('garage fallback: installed=%s, acknowledged=%s',
                            bool(self.bridge and self.bridge.installed),
                            bool(self.bridge and self.bridge.last_scope == self.scope))
            from battle_conquest.notices import push
            push(tr('Battle-Conquest: integrated card unavailable; using the detailed window.'), warning=True)
        # A reply can render between the route change and the next tick.
        # Automatic fallback dismissal on card recovery is not a user close.
        show_details = foreground and self.allowed and (self.switches()['details'] or fallback)
        self.panel.visible(show_details, preserve_draft=self.preserve_draft or self.allowed)
        if show_details:
            self.panel.render(garage)
        if self.bridge is not None:
            self.bridge.publish(self.snapshot(ready))

    def snapshot(self, ready):
        garage = self.garage
        data = garage.data or {}
        # The server orders the authenticated viewer first. Never expose the
        # following players, link secrets or unrelated preferences to Gameface.
        player = (data.get('players') or [{}])[0]
        pending = pending_values(data) if player.get('participant') is True else {}
        criteria = [card_criterion(data, player, pending, criterion) for criterion in data.get('criteria', [])]
        incomplete = bool((player.get('official') or {}).get('incomplete')
                          or ((player.get('estimate') or {}).get('incomplete')
                              and any('estimate' in row['values'] for row in criteria)))
        current = self.places.current
        linked = self.places.linked and current is not None and not current.blocked
        notice = (garage.error or ('Link suspended: link this account again. Reports retained.' if current and current.blocked else
                  'Account: not linked' if not linked else 'Sending: paused' if not current.enabled else
                  'Quest tracking unavailable' if garage.unavailable else
                  'Connecting...' if garage.data is None and not garage.offline else None))
        return {'scope': self.scope, 'language': locale(), 'shown': ready and self.switches()['widget'],
                'compact': self.preferences.compact(self.account_id()),
                'linked': linked, 'running': self.site.running, 'busy': garage.busy is not None,
                'link_info': link_info() if not linked else '',
                'labels': dict((label, tr(label)) for label in LABELS),
                'selected': data.get('selected'),
                'choices': [card_choice(row) for row in tournament_tracking.ordered(data.get('choices', []))],
                'automatic': data.get('automatic_selection') is not None,
                'tracking': tournament_tracking.lines(data.get('tracking'), pending_values(data, tracking=True)),
                'criteria': criteria, 'status': tr(notice) if notice else card_status(garage),
                'blocked': garage.conflict, 'has_data': garage.data is not None,
                'incomplete': incomplete,
                'incomplete_label': tr('Incomplete data (?)')}

    def accepts(self, payload):
        return (self.session.alive and isinstance(payload, dict) and payload.get('scope') == self.scope
                and self.scope_key == (self.account_id(), self.places.current.secret if self.places.current else None)
                and at_garage() and garage_ready())

    def command(self, payload):
        if not self.accepts(payload):
            return
        action = payload.get('action')
        if action == 'ready' and self.bridge is not None:
            self.bridge.received(self.scope)
        elif action == 'close':
            self.switch('widget', False)
        elif action == 'compact':
            self.switch('compact', not self.preferences.compact(self.account_id()))
        elif action == 'details':
            self.switch('details', True)
        elif action == 'website':
            self.open_site(from_card=True)
        elif action == 'link':
            self.site.start()
        elif action == 'cancel':
            self.site.unlink()
        elif action == 'settings':
            from battle_conquest.mods_list import open_settings
            open_settings(session=self.session, on_unavailable=self.restore_notice,
                          can_open=lambda: self.accepts(payload))
        elif action == 'reload':
            self.garage.reload()
        elif action == 'select' and self.garage.data:
            selected = payload.get('selection')
            if selected in [row['key'] for row in self.garage.data['choices']] + ['']:
                self.garage.save(selection=selected)

    def restore_notice(self):
        from battle_conquest.notices import push
        text = u'Battle-Conquest: <a href="event:battle_conquest.show_widget">%s</a> | <a href="event:battle_conquest.show_details">%s</a>'
        push(text % (tr('Show garage card'), tr('Show detailed window')))

    def close(self):
        global _active
        if self.bridge is not None:
            self.bridge.close()
        self.panel.close()
        if _active is self:
            _active = None


def install(session, account, places, sender, site, input_blocked=None):
    global _active
    from battle_conquest.quest_garage import Garage
    from battle_conquest.quest_garage_view import Panel
    displays = Displays(session, account, places, site, Panel(session, input_blocked=input_blocked))
    _active = displays
    from battle_conquest.hangar_inject import Bridge
    displays.bridge = Bridge(session)
    displays.bridge.install()
    garage = Garage(session, account, places, displays, ready=DetailsReady(session, displays.panel, account))
    displays.panel.garage = garage
    garage.install(sender)
    # The development bootstrap passes 0 on its first load. Releases call start().
    if session.generation is not None:
        session.repeat(2.0, displays.bridge.refresh)
    return garage
