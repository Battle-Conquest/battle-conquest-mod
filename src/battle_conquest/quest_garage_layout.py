"""Pinned objective, status and editor controls around a scrolling body."""
from battle_conquest.i18n import tr
from battle_conquest.quest_garage_selector import heading
from battle_conquest.quest_garage_text import clean
from battle_conquest.quest_garage_widgets import caption, place, screen_size, text_pixels, wrapped


def layout(self):
    width, screen_height = screen_size()
    width = max(240, min(640, width - 32))
    data = self.garage.data if self.garage and self.garage.data else {}
    selected = data.get('selected')
    editing = self.editing is not None
    self.root.width = self.header.width = width
    self.header.height = 64 if self.collapsed else 108
    place(self.title, 16, 10)
    self.accent.width, self.accent.height = width, 3
    self.fold_button.width, self.fold_button.height = (112 if width >= 450 else 36), 32
    place(self.fold_button, width - 56 - self.fold_button.width, 6)
    fold = u'Expand' if self.collapsed else u'Collapse'
    caption(self.fold_button, self.fold_label, fold if width >= 450 else u'+' if self.collapsed else u'-')
    self.site_button.width, self.site_button.height = 60, 32
    site_x = self.fold_button.position[0] - 68
    place(self.site_button, site_x, 6)
    caption(self.site_button, self.site_label, u'Site')
    self.title.text = u'BATTLE-CONQUEST'
    if text_pixels(self.title)[0] + 24 > site_x:
        self.title.text = u'BC'
    self.close_button.width, self.close_button.height = 36, 32
    place(self.close_button, width - 48, 6)
    caption(self.close_button, self.close_label, u'\u00d7')
    self.selector.width, self.selector.height = width - 32, 36
    self.selector.visible = not self.collapsed
    place(self.selector, 16, 64)
    title = clean(selected['title'], 256) if selected else tr(u'Choose an objective')
    self.picker.fit(self.selection, title, self.selector.width - 48)
    place(self.selection, 10, 5)
    title_right = self.title.position[0] + text_pixels(self.title)[0]
    grip_x = width / 2 - 18
    for index, line in enumerate(self.grip):
        line.width, line.height = 36, 2
        line.visible = title_right + 8 <= grip_x and grip_x + line.width + 8 <= site_x
        place(line, grip_x, 19 + index * 5)
    for index, stroke in enumerate(self.arrow):
        stroke.width, stroke.height = 2, 3
        y = abs(5 - index)
        place(stroke, self.selector.width - 26 + index, 14 + (y if self.content.focus is not None else 5 - y))
    subtitle = tr(u'Edit players') if editing else u''
    if selected and not editing:
        subtitle = heading(selected)
    self.picker.fit(self.subtitle, title if self.collapsed else subtitle, width - 32)
    place(self.subtitle, 16, 38)

    for node in [self.region, self.input_box, self.footer, self.status_dot, self.track, self.thumb] + self.buttons:
        node.visible = not self.collapsed
    if self.collapsed:
        self.root.height = self.header.height
        self.scroller.cancel()
        self.place()
        return
    self.root.height = min(580, screen_height - 32)
    self.actions = self.actions[:self.fixed_actions]
    self.input_box.visible = editing
    self.input_box.width = width - 48
    if editing:
        self.actions += self.picker.layout(self.input_box.width)
    height = self.input_box.height if editing else self.content.height if self.cards_shown else text_pixels(self.body)[1]
    stacked = width < 510 or editing
    footer_width = width - 48 if stacked else width - 186
    _, footer_height = wrapped(self.footer, [self.status], footer_width)
    bottom = self.root.height - 8
    columns = 2 if editing and width < 510 else 4
    footer_y = bottom - (44 if stacked else 0) - max(36, footer_height) - (42 if columns == 2 else 0)
    place(self.footer, 32, footer_y + max(0, (36 - footer_height) / 2))
    self.status_dot.width = self.status_dot.height = 8
    place(self.status_dot, 16, footer_y + max(0, (36 - footer_height) / 2) + 8)
    button_width = (width - 32 - 6 * (columns - 1)) / columns
    for index, button in enumerate(self.buttons):
        button.visible = editing or index == 3
        button.width, button.height = button_width if editing else 132, 36
        if editing:
            place(button, 16 + (index % columns) * (button_width + 6), bottom - 36 - (3 - index) // columns * 42)
        else:
            place(button, width - 148, bottom - 36)
    top = self.header.height + 8
    self.region.width = width - 32
    self.region.height = max(24, footer_y - top - 8)
    place(self.region, 16, top)
    self.scroller.layout(height)
    self.place()
