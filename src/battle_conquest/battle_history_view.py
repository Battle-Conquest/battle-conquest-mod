"""A native history table opened from the optional mod settings page."""
import logging
import time

from battle_conquest import battle_history, service_hooks
from battle_conquest.account import current_account_id
from battle_conquest.i18n import locale, tr
from battle_conquest.quest_garage_input import point
from battle_conquest.quest_garage_widgets import (caption, label, paint, place, screen_size,
                                                surface, text_pixels, wrapped)
from battle_conquest.report_sender import at_garage

_logger = logging.getLogger('battle_conquest.battle_history')

TITLE = 'Battle history'
_COLUMNS = (
    ('finished_at', 'Date and time', 22), ('mode', 'Game mode', 20),
    ('xp_total', 'Total net XP', 11), ('free_xp_total', 'Free XP', 11),
    ('credits_net', 'Net credits', 14), ('damage_dealt', 'Damage dealt', 13),
    ('frags', 'Eliminations', 9),
)
_COMPACT_HEADINGS = {'xp_total': 'Net XP', 'frags': 'Elims'}
_MARGIN = 14
_HEAD = 39
_MISSING = u'\u2014'
_COSTS = ('autoRepairCost', 'autoLoadCost', 'autoEquipCost', 'autoEquipBoostersCost')
_BASES = ('originalCredits', 'subtotalCredits', 'credits', 'originalXP', 'subtotalXP',
          'originalFreeXP', 'subtotalFreeXP')
_MULTIPLIERS = {'appliedPremiumCreditsFactor100': 100, 'appliedPremiumXPFactor100': 100,
                'dailyXPFactor10': 10}


def _number(value):
    return format(value, ',').replace(',', ' ')


def _cell(row, key, compact=False):
    if key == 'finished_at':
        stamp = row[key] or row['started_at']
        if not stamp:
            return _MISSING
        if locale() == 'fr':
            return time.strftime('%d/%m %H:%M' if compact else '%d/%m/%y %H:%M', time.localtime(stamp))
        return time.strftime('%m-%d %H:%M' if compact else '%Y-%m-%d %H:%M', time.localtime(stamp))
    if key == 'mode':
        mode = row['mode']
        if mode == 'random':
            return tr('Random')
        return tr('Frontline') if mode == 'frontline' and compact else tr(mode)
    value = row['values'].get(key)
    return _number(value) if value is not None else _MISSING


def _details(row, key, title):
    value = row['values'].get(key)
    lines = [u'%s  %s' % (tr(title), _number(value) if value is not None else tr('Unavailable'))]
    for field, name in battle_history.DETAILS[key]:
        value = row['details'].get(field)
        if value is None or (value == 0 and field not in _BASES + _COSTS
                             and field not in ('credits_net_base', 'credits_net_premium')):
            continue
        if field in _MULTIPLIERS:
            if value != _MULTIPLIERS[field]:
                lines.append(u'%s  \u00d7%g' % (tr(name), float(value) / _MULTIPLIERS[field]))
        elif field.endswith('Factor100'):
            lines.append(u'%s  %s%%' % (tr(name), _number(value)))
        else:
            lines.append(u'%s  %s' % (tr(name), _number(value)))
    if len(lines) == 1:
        lines.append(tr('No breakdown available'))
    return lines


class HistoryWindow(object):
    def __init__(self, session, queue, places, garage=at_garage, live_account=current_account_id):
        self._session, self._queue, self._places = session, queue, places
        self._garage, self._live_account = garage, live_account
        self._start = battle_history.game_started_at()
        self._root = self._scope = self._layout_key = None
        self._panel = self._tooltip = self._tooltip_text = self._tooltip_more = None
        self._attached = False
        self._pressed = self._hovered = None
        self._clear_failed = self._installed = False

    def _identity(self):
        owner = self._places.identity()
        if self._session.alive and owner and self._garage() and self._live_account() == owner[1]:
            return self._places.url, owner
        return None

    def available(self):
        return self._identity() is not None

    def active(self):
        return self._root is not None and self._scope == self._identity()

    def open(self):
        scope = self._identity()
        if scope is None:
            return
        if self.active():
            return
        self.close()
        try:
            import GUI
            if not self._installed:
                self._install_input()
                self._session.on_close(self.close)
                self._installed = True
                avatar = getattr(service_hooks.account_events(), 'onAvatarBecomePlayer', None)
                if hasattr(avatar, '__iadd__'):
                    self._session.subscribe(avatar, self._leave_garage)
            self._root = surface(None, 'root')
            self._root.position = (0, 0, 0.1)
            self._scope = scope
            self._clear_failed = False
            GUI.addRoot(self._root)
            self._attached = True
            self.refresh()
        except Exception:
            _logger.exception('could not open the native battle history')
            self.close()

    def close(self):
        root = self._root
        self._root = self._scope = self._layout_key = None
        self._pressed = self._hovered = None
        self._panel = self._tooltip = self._tooltip_text = self._tooltip_more = None
        self._buttons, self._targets = (), ()
        if self._attached:
            self._attached = False
            import GUI
            GUI.delRoot(root)

    def _leave_garage(self, *args):
        self.close()

    def refresh(self):
        if self._root is None:
            return
        if not self.active():
            self.close()
            return
        rows = self._queue.history(*self._scope)
        size = screen_size()
        key = (rows, size, locale(), self._clear_failed)
        if self._layout_key == key:
            return
        self._draw(rows, size)
        self._layout_key = key

    def _draw(self, rows, size):
        self._pressed = self._hovered = None
        if self._panel is not None:
            self._root.delChild('panel')
        if self._tooltip is not None:
            self._root.delChild('tooltip')
        self._root.width, self._root.height = size
        self._panel = panel = surface(self._root, 'panel', 'panel')
        panel.width = min(940, size[0] - 2 * _MARGIN)
        compact = panel.width < 740
        row_height = 25 if size[1] < 540 else 29
        self._targets = []
        width = panel.width - 2 * _MARGIN
        title = label(panel, 'title', TITLE, 'accent')
        place(title, _MARGIN, 7)
        header = surface(panel, 'header', 'header')
        header.width = width
        place(header, _MARGIN, _HEAD)
        x, header_height = 0, row_height
        for key, title, weight in _COLUMNS:
            span = width * weight / 100
            if compact:
                title = _COMPACT_HEADINGS.get(key, title)
            node = label(header, key, title)
            _, height = wrapped(node, [tr(title)], span - 8)
            header_height = max(header_height, height + 6)
            place(node, x + 4, 3)
            x += span
        header.height = header_height
        y = _HEAD + header_height
        current = [row for row in rows if battle_history.in_session(row, self._start)]
        previous = [row for row in rows if not battle_history.in_session(row, self._start)]
        y = self._section(y, width, row_height, compact, 'current', 'Current session', current)
        if previous:
            y = self._section(y, width, row_height, compact, 'previous', 'Previous sessions', previous)
        if not rows:
            empty = label(panel, 'empty', 'No confirmed battles', 'muted')
            place(empty, _MARGIN + 4, y)
            y += row_height
        elif self._clear_failed:
            status = label(panel, 'error', 'Could not clear the history', 'error')
            place(status, _MARGIN + 4, y)
            y += row_height
        elif any(_cell(row, key) == _MISSING for row in rows for key, _, _ in _COLUMNS):
            legend = label(panel, 'legend', u'%s %s' % (_MISSING, tr('Unavailable')), 'muted')
            place(legend, _MARGIN + 4, y)
            y += row_height
        panel.height = y + 48
        place(panel, (size[0] - panel.width) / 2, max(0, (size[1] - panel.height) / 2))
        clear = self._button('clear', 'Clear table', _MARGIN, y + 8, 152, bool(rows))
        close = self._button('close', 'Close', panel.width - _MARGIN - 90, y + 8, 90)
        self._buttons = ((clear, self._clear, bool(rows)), (close, self.close, True))
        self._tooltip = surface(self._root, 'tooltip', 'header')
        self._tooltip_text = label(self._tooltip, 'text')
        self._tooltip_more = label(self._tooltip, 'more')
        self._tooltip.visible = False

    def _section(self, y, width, row_height, compact, section, title, rows):
        band = surface(self._panel, section, 'card')
        band.width, band.height = width, row_height
        place(band, _MARGIN, y)
        inset = (row_height - 25) / 2
        heading = label(band, 'heading', title, 'accent')
        place(heading, 4, inset)
        y += row_height
        for index, row in enumerate(rows):
            x = _MARGIN
            for key, title, weight in _COLUMNS:
                span = width * weight / 100
                text = _cell(row, key, compact)
                node = label(self._panel, '%s%d_%s' % (section, index, key), text)
                if key not in ('mode', 'finished_at') and text_pixels(node)[0] > span - 8:
                    node.text = text.replace(' ', '')
                place(node, x + 4, y + inset)
                if key in battle_history.DETAILS:
                    self._targets.append(((x, y, span, row_height), row, key, title))
                x += span
            y += row_height
        return y

    def _button(self, name, title, x, y, width, enabled=True):
        node = surface(self._panel, name, 'button' if enabled else 'disabled')
        node.width, node.height = width, 30
        place(node, x, y)
        caption(node, label(node, 'caption'), title, enabled)
        return node

    def _clear(self):
        if self.active():
            self._clear_failed = not self._queue.clear_history(*self._scope)
            self.refresh()

    def _install_input(self):
        import game
        if not all(callable(getattr(game, name, None)) for name in ('handleKeyEvent', 'handleMouseEvent')):
            raise RuntimeError('client input handling unavailable')

        def route(handler):
            def wrap(original):
                def handle(event):
                    if self._root is not None:
                        if self.active():
                            handler(event)
                            return True
                        self.close()
                    return original(event)
                return handle
            return wrap

        self._session.patch(game, 'handleKeyEvent', route(self._key))
        self._session.patch(game, 'handleMouseEvent', route(self._mouse))

    def _point(self, event):
        x, y = point(event)
        panel_x, panel_y = self._panel.position[:2]
        return x - panel_x, y - panel_y

    @staticmethod
    def _contains(rect, pos):
        x, y, width, height = rect
        return x <= pos[0] < x + width and y <= pos[1] < y + height

    def _key(self, event):
        import Keys
        if event.key == Keys.KEY_ESCAPE:
            if not event.isKeyDown():
                self.close()
            return
        if event.isMouseButton() and event.key == Keys.KEY_LEFTMOUSE:
            pos = self._point(event)
            action = next((action for node, action, enabled in self._buttons if enabled
                           and self._contains(self._bounds(node), pos)), None)
            if event.isKeyDown():
                self._pressed = action
            else:
                pressed, self._pressed = self._pressed, None
                if action is not None and action == pressed:
                    action()
    def _mouse(self, event):
        pos = self._point(event)
        target = next((target for target in self._targets if self._contains(target[0], pos)), None)
        if target != self._hovered:
            self._hovered = target
            self._tooltip.visible = target is not None
            if target is not None:
                self._show_tooltip(*target)
        for node, _, enabled in self._buttons:
            if enabled:
                paint(node, 'hover' if self._contains(self._bounds(node), pos) else 'button')

    @staticmethod
    def _bounds(node):
        x, y = node.position[:2]
        return x, y, node.width, node.height

    def _show_tooltip(self, rect, row, key, title):
        x, y, _, row_height = rect
        screen_width, screen_height = screen_size()
        panel_x, panel_y = self._panel.position[:2]
        width = min(345, screen_width - 2 * _MARGIN)
        lines = _details(row, key, title)
        _, height = wrapped(self._tooltip_text, lines, width - 18)
        self._tooltip_more.visible = height + 14 > screen_height - 2 * _MARGIN
        if self._tooltip_more.visible:
            width = min(2 * width, screen_width - 2 * _MARGIN)
            split = (len(lines) + 1) // 2
            _, first_height = wrapped(self._tooltip_text, lines[:split], width / 2 - 18)
            _, second_height = wrapped(self._tooltip_more, lines[split:], width / 2 - 18)
            place(self._tooltip_more, width / 2 + 9, 7)
            height = max(first_height, second_height)
        place(self._tooltip_text, 9, 7)
        self._tooltip.width, self._tooltip.height = width, height + 14
        top = panel_y + y + row_height
        if top + self._tooltip.height > screen_height - _MARGIN:
            top = max(_MARGIN, panel_y + y - self._tooltip.height)
        place(self._tooltip, min(panel_x + x, screen_width - width - _MARGIN), top)
