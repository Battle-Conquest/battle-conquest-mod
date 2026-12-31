"""Grouped objective picker inside the native panel's clipped viewport."""
from battle_conquest import tournament_tracking as tracking
from battle_conquest.i18n import tr
from battle_conquest.quest_garage_text import clean
from battle_conquest.quest_garage_widgets import caption, place


def selected_key(data):
    return (data.get('selected') or {}).get('key', data.get('config', {}).get('selection', ''))


def category(choice):
    return tr(dict(tracking.CATEGORIES).get(tracking.category(choice), u'Choose an objective'))


def description(choice):
    state = choice.get('status')
    if state == 'active':
        return tr(u'In progress')
    return tr({'receiving': u'Closed - receiving final results', 'settled': u'Closed - final results',
               'cancelled': u'Cancelled'}.get(state, tracking.choice_status(choice)))


def heading(choice):
    kind = tracking.category(choice)
    if choice.get('status') == 'active' and kind in ('individual', 'session'):
        return tr(u'Active quest' if kind == 'individual' else u'Active challenge')
    return u' \u00b7 '.join(filter(None, (category(choice), description(choice))))


def choices(data):
    yield u'', None, tr(u'No quest selected')
    for row in tracking.ordered(data.get('choices', [])):
        yield row['key'], category(row), u'%s  \u00b7  %s' % (clean(row['title'], 256), description(row))


def listed(data, key):
    return key == u'' or any(row['key'] == key for row in data['choices'])


def toggle(panel):
    if panel.content.focus is not None:
        panel.content.focus = None
    else:
        data = panel.garage.data
        key = selected_key(data)
        panel.content.focus = key if listed(data, key) else u''
    panel.render(panel.garage)


def reveal(panel):
    for node, command, _, key in panel.content.targets:
        if command == 'select' and key == panel.content.focus:
            top = node.position[1]
            # For a title taller than the viewport, show its first screenful.
            height = min(node.height, panel.region.height)
            if panel.scroll <= top and top + height <= panel.scroll + panel.region.height:
                return True
            panel.scroller.reveal(top, height)
            return False


def select(panel, key):
    garage = panel.garage
    if garage.busy is not None or garage.conflict or not garage.ready():
        return
    panel.content.focus = None
    garage.save(selection=key)


def focus_role(content, node, role):
    place(content.focus_bar, 0, node.position[1])
    content.focus_bar.height = node.height
    return 'primary_hover' if role == 'primary' else 'hover'


def move_focus(panel, step):
    content = panel.content
    rows = content.targets
    index = next(i for i, row in enumerate(rows) if row[3] == content.focus)
    previous, _, old_role, _ = rows[index]
    current, _, role, content.focus = rows[(index + step) % len(rows)]
    panel.styles[id(previous)] = old_role
    panel.styles[id(current)] = focus_role(content, current, role)
    # A pointer press on the old list must not commit after keyboard scrolling.
    changed = [previous, current]
    if panel.pressed and id(panel.pressed[0]) in content.target_ids:
        changed.append(panel.pressed[0])
        panel.pressed = None
    if id(panel.hovered) in content.target_ids:
        changed.append(panel.hovered)
        panel.hovered = None
    panel.restyle(changed)
    reveal(panel)


def key_event(panel, event):
    import Keys
    if not event.isKeyDown() or event.key not in (Keys.KEY_ESCAPE, Keys.KEY_RETURN,
                                                 Keys.KEY_DOWNARROW, Keys.KEY_UPARROW):
        return False
    content = panel.content
    if event.key == Keys.KEY_ESCAPE:
        toggle(panel)
    elif id(panel.selector) in panel.disabled:
        return True
    elif event.key == Keys.KEY_RETURN:
        if reveal(panel):
            select(panel, content.focus)
            panel.render(panel.garage)
    else:
        move_focus(panel, 1 if event.key == Keys.KEY_DOWNARROW else -1)
    return True


def bind(panel, editable):
    content = panel.content
    if content.focus_bar is not None:
        content.focus_bar.visible = editable
    actions = {'manage': panel.edit, 'mode': panel.garage.toggle_mode,
               'battle': lambda: expand(panel), 'next': lambda: advance(panel)}
    for node, command, role, key in content.targets:
        if command in ('mode', 'manage', 'select') and not editable:
            panel.disabled.add(id(node))
            role = 'disabled'
        elif command == 'select' and key == content.focus:
            role = focus_role(content, node, role)
        panel.styles[id(node)] = role
        action = (lambda value=key: select(panel, value)) if command == 'select' else actions[command]
        panel.actions.append((node, action))


def expand(panel):
    panel.content.expanded = not panel.content.expanded
    panel.render(panel.garage)
    if panel.content.expanded:
        panel.scroller.reveal(panel.content.height, 0)


def advance(panel):
    panel.content.column += 1


def bind_actions(panel, editable, busy, editing, choosing):
    callbacks = [panel.submit_edit, panel.cancel_edit, panel.clear_edit, panel.reload]
    enabled = [editable, True, True, not busy]
    panel.disabled = set(id(node) for node, ok in zip(panel.buttons, enabled) if not ok)
    panel.actions = [(panel.fold_button, panel.toggle), (panel.close_button, panel.dismiss),
                     (panel.site_button, panel.open_site),
                     (panel.selector, lambda: toggle(panel))] + list(zip(panel.buttons, callbacks))
    panel.styles = dict((id(node), 'disabled' if not ok else 'primary' if index == 0 else 'button')
                        for index, (node, ok) in enumerate(zip(panel.buttons, enabled)))
    if not editable or editing:
        panel.disabled.add(id(panel.selector))
        panel.styles[id(panel.selector)] = 'disabled'
    elif choosing:
        panel.styles[id(panel.selector)] = 'primary'
    if panel.cards_shown and not panel.collapsed:
        bind(panel, editable)
    panel.fixed_actions = len(panel.actions)
    panel.layout()
    titles = [u'Save', u'Cancel', u'Clear', u'Reload']
    for node, text, value, ok in zip(panel.buttons, panel.button_labels, titles, enabled):
        caption(node, text, value, ok)
