"""Measured quest cards; display alone never changes scores or participation."""
import json
import math

from battle_conquest.quest_garage_text import clean, metric_value, pending_values, score_number, show_estimate
from battle_conquest import tournament_tracking
from battle_conquest.quest_details import METRICS
from battle_conquest.i18n import locale, tr
from battle_conquest.quest_garage_selector import choices, selected_key
from battle_conquest.quest_garage_widgets import label, place, surface, wrapped

NAMES = {'damage': 'Damage', 'damage_dealt': 'Damage dealt', 'kills': 'Kills',
         'xp': 'Experience', 'wins': 'Wins', 'frags': 'Tanks destroyed', 'spotted': 'Tanks spotted',
         'battles': 'Battles', 'shots': 'Shots', 'hits': 'Hits', 'piercings': 'Penetrations',
         'explosion_hits': 'Explosion hits', 'xp_base': 'Base XP', 'xp_total': 'Total XP',
         'credits_net': 'Net credits', 'credits_gross': 'Gross credits'}


def number(value):
    return u'{:,}'.format(value).replace(',', ' ') if isinstance(value, (int, long, float)) else unicode(value)


def progress_ratio(value, target):
    try:
        current, goal = float(value), float(target)
    except (TypeError, ValueError, OverflowError):
        return None
    if goal <= 0 or any(math.isnan(v) or math.isinf(v) for v in (current, goal)):
        return None
    return max(0.0, min(1.0, current / goal))


class Card(object):
    def __init__(self, parent, name, width, y, accent=None):
        self.node = surface(parent, name, 'card')
        self.node.width = width
        place(self.node, 0, y)
        self.width, self.y, self.index = width, 8, 0
        self.x, self.text_width = 12, width - 24
        if accent:
            self.edge = surface(self.node, 'edge', accent)
            self.edge.width = 3
        else:
            self.edge = None

    def text(self, value, color='text', translate=True):
        node = label(self.node, 'text%s' % self.index, color=color)
        self.index += 1
        width, height = wrapped(node, [tr(value) if translate else value], self.text_width)
        place(node, self.x, self.y)
        self.y += height + 2
        return node

    def progress(self, value, target, color):
        ratio = progress_ratio(value, target)
        if ratio is None:
            return
        track = surface(self.node, 'track%s' % self.index, 'track')
        track.width, track.height = self.text_width, 6
        place(track, self.x, self.y)
        if ratio:
            fill = surface(track, 'fill', color)
            fill.width, fill.height = track.width * ratio, 6
        self.index += 1
        self.y += 9

    def row(self, cells, widths=None):
        # Measure each cell independently. Long names must not push scores
        # into the next column or overlap the row below.
        widths = widths or [self.text_width / len(cells)] * len(cells)
        top, bottom, left = self.y, self.y, self.x
        for index, ((value, color), width) in enumerate(zip(cells, widths)):
            node = label(self.node, 'cell%s' % self.index, color=color)
            self.index += 1
            w, h = wrapped(node, [value], width - 6)
            place(node, left + (width - w if index else 0), top)
            bottom = max(bottom, top + h)
            left += width
        self.y = bottom + 3

    def rule(self):
        line = surface(self.node, 'line%s' % self.index, 'track')
        self.index += 1
        line.width, line.height = self.text_width, 1
        place(line, self.x, self.y)
        self.y += 5

    def finish(self):
        self.node.height = self.y + 6
        if self.edge is not None:
            self.edge.height = self.node.height
        return self.node.height + 4


STAGES = {'retrieving': u'Waiting for the WoT result...', 'queued': u'Waiting to send...',
          'sending': u'Sending to Battle-Conquest...', 'waiting': u'Delivery pending - result retained',
          'confirming': u'Awaiting confirmation', 'rejected': u'Battle rejected by Battle-Conquest',
          'received': u'Battle received by Battle-Conquest'}


def battle_card(parent, width, y, data):
    feedback = data.get('battle_feedback')
    if not feedback:
        return 0
    card = Card(parent, 'last_battle', width, y, 'estimate')
    card.text(u'LAST BATTLE - Battle-Conquest' if feedback.get('source') == 'site' else u'LAST BATTLE - provisional', 'accent')
    if 'mode' in feedback:
        card.text(tr(feedback['mode']), 'muted', translate=False)
    metrics = [c['criterion_type'] for c in data.get('criteria', [])] or ['damage_dealt', 'frags']
    for metric in dict.fromkeys(metrics):
        if 'totals' in feedback:
            key = 'xp_wg' if metric == 'xp' and (data.get('selected') or {}).get('kind') == 'individual' else metric
            card.text(u'%s: %s' % (tr(NAMES.get(metric, metric)),
                                   number(feedback['totals'].get(key, u'?'))), translate=False)
    if feedback.get('source') != 'site' and 'totals' in feedback:
        card.text(u'Eligibility and rewards are confirmed by the site.', 'muted')
    return card.finish()


def criterion_name(data, criterion):
    name = criterion['criterion_type']
    if data.get('language', 'en') == locale() and criterion.get('label'):
        return criterion['label']
    return tr(NAMES.get(name, name.replace('_', ' ').capitalize()))


def remaining(metric, score, target):
    # The server nulls affected totals. A missing credit value need not
    # prevent computing the remainder for a complete damage total.
    if (unavailable(score) or score.get('disqualified')
            or (metric not in NAMES and metric not in METRICS)):
        return u''
    value = score['totals'].get(metric)
    if not score_number(value) or not score_number(target) or target <= 0:
        return u''
    if value >= target:
        return tr(u'Reached')
    return tr(u'%s left') % number(target - value)


def pending_label(pending, metric):
    delta = pending.get(metric, 0)
    if delta is None:
        return tr(u'Calculation pending')
    if delta:
        return tr(u'%s pending') % ((u'+' if delta > 0 else u'') + number(delta))
    return u''


def unavailable(score):
    if score.get('comparable') is False:
        return tr(u'Not comparable with this quest.')
    if not score.get('available'):
        return tr(u'No data for this period.')


def personal(card, data, player):
    pending = pending_values(data) if player['participant'] else {}
    if not player['participant']:
        card.text(u'Followed only - no rewards', 'muted')
    if not player.get('official') and not player.get('estimate') and not pending:
        card.text(u'No results for this period.', 'muted')
    for source, title in (('official', u'My official progress'), ('estimate', u'MOD ESTIMATE')):
        official = source == 'official'
        score = player.get(source) or {}
        criteria = [c for c in data.get('criteria', []) if official or show_estimate(player, c['criterion_type'])]
        if (not score and not (official and pending)) or (not criteria and data.get('criteria')):
            continue
        count = tr(u'%s battles') % score['battles'] if score.get('battles') is not None else u''
        card.row([(tr(title), source), (count, 'muted')], [card.text_width * .68, card.text_width * .32])
        missing = unavailable(score)
        if missing:
            card.text(missing, 'muted', translate=False)
        if not criteria:
            card.text(u'No objectives to display.', 'muted')
        for criterion in criteria:
            metric, target = criterion['criterion_type'], criterion['target_value']
            waiting = pending_label(pending, metric) if official else u''
            if missing and not waiting:
                continue
            value = tr(u'Unavailable') if missing else number(metric_value(score, metric))
            card.y += 5
            card.row([(criterion_name(data, criterion), 'text'), (u'%s / %s' % (value, number(target)), 'text')])
            if not missing:
                card.progress(score['totals'].get(metric), target, source)
            left = remaining(metric, score, target) if official and player['participant'] else u''
            if left or waiting:
                card.row([(waiting, 'accent'), (left, 'official')])
        if score.get('incomplete'):
            card.text(u'Incomplete data (?)', 'muted')


def comparison(card, data, criteria):
    metrics = [c['criterion_type'] for c in criteria]
    card.row([(tr(u'Player / battles'), 'muted')] + [(criterion_name(data, c), 'muted') for c in criteria])
    card.rule()
    for player in data['players'][1:5]:
        name = clean(player['username'], 30)
        rows = 0
        for source in ('official', 'estimate'):
            score = player.get(source)
            if not score:
                continue
            estimate = source == 'estimate'
            shown = [not estimate or show_estimate(player, metric) for metric in metrics]
            if metrics and not any(shown):
                continue
            color = 'estimate' if estimate else 'text'
            if score.get('battles') is not None:
                battles = score['battles']
                name = u'%s / %s' % (name, battles) if name else tr(u'%s battles') % battles
            missing = unavailable(score)
            if missing or not metrics:
                card.row([(name, 'text'), (missing or tr(u'No objectives to display.'), 'muted')])
            else:
                values = [(number(metric_value(score, metric)) if include else u'', color)
                          for metric, include in zip(metrics, shown)]
                card.row([(name, 'text')] + values)
            notes = [tr(u'MOD ESTIMATE')] if estimate else []
            if score.get('incomplete'):
                notes.append(tr(u'Incomplete data (?)'))
            if notes:
                card.text(u' \u00b7 '.join(notes), 'estimate' if estimate else 'muted', translate=False)
            name, rows = u'', rows + 1
        if not rows:
            card.row([(name, 'text'), (tr(u'No results for this period.'), 'muted')])
        if not player['participant']:
            card.text(u'Followed only - no rewards', 'muted')
        card.rule()


class Content(object):
    def __init__(self, parent):
        self.parent = parent
        self.node = self.key = None
        self.height = 0
        self.targets = []
        self.target_ids = set()
        self.expanded = False
        self.column = 0
        self.focus = None
        self.focus_bar = None

    def clear(self):
        if self.node is not None:
            self.parent.delChild('snapshot')
        self.focus_bar = None
        self.node = self.key = None
        self.targets = []
        self.target_ids = set()
        self.height = 0

    def show(self, visible):
        if self.node is not None:
            self.node.visible = visible

    def button(self, command, title, width, x=0, role='button', color='text', option=None):
        node = surface(self.node, 'action%d' % len(self.targets), role)
        node.width = width
        place(node, x, self.height)
        text = label(node, 'caption', color=color)
        _, height = wrapped(text, [title], width - 24)
        place(text, 12, 6)
        node.height = height + 12
        self.targets.append((node, command, role, option))
        return node.height + 4

    def menu(self, data, width):
        selected = selected_key(data)
        group = None
        for key, category, title in choices(data):
            if category != group:
                group = category
                bar = Card(self.node, 'group%d' % len(self.targets), width, self.height)
                bar.text(category, 'accent', translate=False)
                self.height += bar.finish()
            prefix = tr(u'Selected') + u' \u00b7 ' if key == selected else u''
            self.height += self.button('select', prefix + title, width,
                                       role='primary' if key == selected else 'button', option=key)
        # A movable marker keeps even tightly wrapped titles independent of focus.
        self.focus_bar = surface(self.node, 'focusBar', 'accent')
        self.focus_bar.width = 4

    def render(self, data, width):
        if self.focus is not None:
            shown = {'choices': data.get('choices'), 'selection': selected_key(data)}
        else:
            shown = dict((name, data.get(name)) for name in
                         ('selected', 'criteria', 'players', 'language', 'battle_feedback', 'tracking', 'pending_progress'))
            shown['mode'] = data.get('config', {}).get('mode')
        key = (json.dumps(shown, sort_keys=True), width, locale(), self.expanded, self.column)
        if key == self.key:
            return False
        self.clear()
        self.node = surface(self.parent, 'snapshot')
        self.node.width = width
        if self.focus is not None:
            self.menu(data, width)
        else:
            self.summary(data, width)
        self.node.height = self.height = max(0, self.height - 4)
        self.target_ids = set(id(row[0]) for row in self.targets)
        self.key = key
        return True

    def summary(self, data, width):
        players = data.get('players', [])
        if data.get('tracking'):
            card = Card(self.node, 'tournament', width, 0, 'official')
            for line in tournament_tracking.lines(data['tracking'], pending_values(data, tracking=True))[1:]:
                card.text(line, translate=False)
            self.height += card.finish()
        elif players:
            card = Card(self.node, 'progress', width, 0)
            personal(card, data, players[0])
            self.height += card.finish()
        else:
            card = Card(self.node, 'empty', width, 0)
            card.text(u'No results for this period.' if data.get('selected') else u'Choose an objective', 'muted')
            self.height += card.finish()

        mode = tr(u'Mode: Manual' if data.get('config', {}).get('mode') == 'manual' else u'Mode: Platoon')
        manage = min(138, width * .44)
        first = self.button('mode', mode, width - manage - 6, role='card')
        second = self.button('manage', tr(u'Manage'), manage, width - manage)
        self.height += max(first, second)
        if len(players) > 1 and not data.get('tracking'):
            criteria = data.get('criteria', [])
            if len(criteria) > 2 or (width < 490 and len(criteria) > 1):
                index = self.column % len(criteria)
                self.height += self.button('next', tr(u'Criterion %s / %s  >') % (index + 1, len(criteria)), width)
                criteria = [criteria[index]]
            card = Card(self.node, 'team', width, self.height)
            comparison(card, data, criteria)
            self.height += card.finish()

        feedback = data.get('battle_feedback')
        if feedback:
            stage = feedback.get('stage')
            state = STAGES.get(stage, STAGES['confirming'])
            title = (u'- ' if self.expanded else u'+ ') + tr(u'Last battle')
            bar = Card(self.node, 'receipt', width, self.height)
            color = 'error' if stage == 'rejected' else 'accent'
            if width < 510:
                bar.text(title, translate=False)
                bar.text(state, color)
            else:
                bar.row([(title, 'text'), (tr(state), color)], [190, bar.text_width - 190])
            self.height += bar.finish()
            self.targets.append((bar.node, 'battle', 'card', None))
            if self.expanded:
                self.height += battle_card(self.node, width, self.height, data)
