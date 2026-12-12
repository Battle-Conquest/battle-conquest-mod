"""The garage's notifications: the way to link that needs no other mod.

The settings page lives in modsSettingsApi's window, and that mod is optional:
most modpacks carry it, a fresh client does not. Without it the page's Link
button does not exist, and a mod that cannot be linked sends nothing at all.
unicum.gg-mod never had that problem, because its own AS3 tab in the game's
settings window held the button; this mod has no AS3 any more.

So while the game is not linked, the garage says so once a session, in the
client's own notification centre, with a link that starts the linking: the
same one click through the player's browser as the page's button. Nothing
opens by itself -- the player clicks, or not.

The link is an `event:` anchor, which the notification centre hands to its
actions handler by name. That handler is patched to catch this mod's action
and pass every other one on. Where the client has no such handler, the notice
says what to do instead rather than show a link that does nothing.

How linking ended is said here too, since the browser is where the player last
looked and the garage is where they come back to.
"""
import logging

from battle_conquest.i18n import tr, variants

from battle_conquest import mod_installer, mod_updates, update_impact
from battle_conquest.report_sender import at_garage

_logger = logging.getLogger('battle_conquest.notices')

ACTION = 'battle_conquest.link'

# After the garage first shows an account: the notification centre is built
# with the garage, and a message pushed in the same frame can be lost.
_DELAY = 5.0

PREFIX = u'Battle-Conquest: '

NOT_LINKED = u'this game is not linked to your account yet, so your battles are not sent.'


def link_info():
    return tr(u'After you confirm, the mod sends battle results from the garage for modes the site tracks. '
              u'Pausing in mod settings keeps queued reports. Without the menu, revoke access on the site.')


def link_anchor(text=u'Link my account'):
    return u'<a href="event:%s">%s</a>' % (ACTION, tr(text))


def not_linked_text(clickable, page):
    """The notice for a game not linked, by what the player can do about it."""
    message = u'%s %s' % (tr(NOT_LINKED), link_info())
    if clickable:
        return u'%s%s %s' % (PREFIX, message, link_anchor())
    if page:
        return tr(u'%s%s Open the mods list, choose Battle-Conquest and click Link.') % (PREFIX, message)
    return (tr(u'%s%s Install modsSettingsApi and modsListApi (see the mod\'s README), then link it '
            u'from the mods list.') % (PREFIX, message))


def ended_text(destination, clickable):
    """How linking ended, for the notice that says so."""
    if destination is not None:
        return (tr(u'%slinked. Your %s battles are sent from the garage shortly after they end.')
                % (PREFIX, u', '.join(tr(mode) for mode in destination.modes) or tr(u'chosen')))
    again = u' %s' % link_anchor(tr(u'Try again')) if clickable else u''
    return tr(u'%slinking did not complete: it was not confirmed in the browser in time.%s') % (PREFIX, again)


def push(text, warning=False):
    """A message in the garage's notification centre; False where there is none."""
    try:
        from gui import SystemMessages
        from gui.shared.notifications import NotificationPriorityLevel
        kind = SystemMessages.SM_TYPE.Warning if warning else SystemMessages.SM_TYPE.Information
        SystemMessages.pushMessage(text, type=kind, priority=NotificationPriorityLevel.MEDIUM)
        return True
    except Exception:
        _logger.debug('could not push a notification', exc_info=True)
        return False


def dismiss_reminders():
    """Remove only this mod's obsolete reminders where the client allows it.

    SystemMessages.pushMessage returns no notification ID. The collection's
    public iterator is how we find our own message without clearing history
    belonging to the game or to another mod.
    """
    try:
        from notification.NotificationMVC import g_instance
        from notification.settings import NOTIFICATION_TYPE
        model = g_instance.getModel()
        if model is None:
            return
        for item in list(model.collection.getListIterator((NOTIFICATION_TYPE.MESSAGE,))):
            message = item.getListVO().get('message', {})
            if not isinstance(message, dict):
                continue
            if any(isinstance(value, basestring) and any(PREFIX + text in value for text in variants(NOT_LINKED))
                   for value in message.values()):
                model.removeNotification(item.getType(), item.getID())
    except Exception:
        _logger.debug('could not remove old linking reminders', exc_info=True)


def _actions_handlers():
    """The class the notification centre dispatches clicked actions through, or None."""
    try:
        from notification.actions_handlers import NotificationsActionsHandlers
    except Exception:
        _logger.debug('no notification actions handler in this client', exc_info=True)
        return None
    if not callable(getattr(NotificationsActionsHandlers, 'handleAction', None)):
        return None
    return NotificationsActionsHandlers


class Notices(object):

    def __init__(self, session, site, destinations, account, page=None, push=push, garage=at_garage,
                 reload_update=None):
        self._session = session
        self._site = site
        self._destinations = destinations
        self._account = account
        self._page = page
        self._push = push
        self.clickable = False
        self._said = False
        self._reminder_pending = False
        self._linked = destinations.linked
        self._garage = garage
        self._updates_said = set()
        self._update_pending = False
        self._installer = mod_installer.create(site, reload_update)
        self._installer_pending = False
        self._installer_said = None
        self._offered_install = None
        self._reload_update = reload_update
        self._impacts = {}

    def install(self):
        holder = _actions_handlers()
        if holder is not None:
            self._session.patch(holder, 'handleAction', self._wrap)
            self.clickable = True
        _logger.info('notices %s', 'carry a link to start linking' if self.clickable
                     else 'cannot carry a link in this client; they say what to do instead')
        self._account.on_change(self._account_changed)
        self._site.on_done(self._ended)
        self._site.on_change(self._changed)
        # A reload in the garage starts with the account already known.
        if getattr(self._account, 'account', None):
            self._account_changed()
        self._schedule_update()
        self._watch_installer()

    def _wrap(self, original):

        def handleAction(handlers, *args, **kwargs):
            # The action's name comes last, whatever comes before it on a given
            # client: (model, typeID, entityID, actionName) on the ones seen.
            name = kwargs.get('actionName', args[-1] if args else None)
            if name == ACTION:
                self.clicked()
                return None
            if name in ('battle_conquest.show_widget', 'battle_conquest.show_details'):
                from battle_conquest import garage_display
                if garage_display._active is not None:
                    garage_display._active.switch('widget' if name.endswith('widget') else 'details', True)
                return None
            if name == mod_updates.ACTION:
                from battle_conquest.site_link import open_url
                open_url(self._site.page)
                return None
            if isinstance(name, basestring) and name.startswith(mod_updates.INSTALL_ACTION):
                self._install_update(name[len(mod_updates.INSTALL_ACTION):])
                return None
            return original(handlers, *args, **kwargs)

        return handleAction

    def _account_changed(self):
        if self._said:
            return
        self._said = True
        self._schedule_reminder()

    def _schedule_reminder(self):
        if self._reminder_pending:
            return
        self._reminder_pending = True
        self._session.callback(_DELAY, self.remind)

    def remind(self):
        """Say the game is not linked, if it still is not."""
        self._reminder_pending = False
        if self._destinations.linked or self._site.running:
            return False
        page = bool(self._page is not None and self._page.available)
        return self._push(not_linked_text(self.clickable, page))

    def clicked(self):
        if self._destinations.linked:
            dismiss_reminders()
            self._push(tr(u'%salready linked. Your battles are sent when sending is enabled.') % PREFIX)
            return
        if not self._site.start() and not self._site.running:
            self._push(tr(u'%sopen the garage with your account first, then try again.') % PREFIX, warning=True)

    def _ended(self, destination):
        # Success comes from the state transition, including a link made from
        # the settings page. on_done follows it and must not announce it twice.
        if destination is None:
            self._push(ended_text(None, self.clickable), warning=True)

    def _changed(self):
        self._schedule_update()
        linked = self._destinations.linked
        if linked and not self._linked:
            dismiss_reminders()
            self._push(ended_text(self._destinations.current, self.clickable))
        elif self._linked and not linked and getattr(self._account, 'account', None):
            # The startup response can arrive after the first reminder was
            # skipped. Offer linking again, coalescing with any reminder
            # already waiting for the garage to finish loading.
            self._schedule_reminder()
        self._linked = linked

    def _schedule_update(self):
        offer = self._update_offer()
        if offer and offer not in self._updates_said and not self._update_pending:
            self._update_pending = True
            self._session.callback(_DELAY, self._update_notice)

    def _update_offer(self):
        update = getattr(self._site, 'mod_update', None)
        if not update or not update['target_version']:
            return None
        approved = (mod_updates.approved_target(update)
                    if self.clickable and self._installer and self._destinations.linked else None)
        return update['target_version'], approved, self._destinations.current if approved else None

    def _update_notice(self):
        self._update_pending = False
        offer = self._update_offer()
        if not offer or offer in self._updates_said:
            return
        # Account.account remembers the last login even during battle. Ask
        # for the current garage entity before pushing, and retry on return.
        if not self._garage():
            self._schedule_update()
            return
        approved = offer[1]
        impact = None
        if approved and self._reload_update:
            if approved not in self._impacts:
                self._request_impact(approved)
            impact = self._impacts[approved]
            if impact is None:
                return
            can_reload = getattr(self._reload_update, 'can_reload', None)
            if impact.digest and can_reload is not None and not can_reload():
                impact = update_impact.Impact(impact.changes, None)
        description = update_impact.text(impact) if impact else None
        if self._push(mod_updates.notice(self._site.mod_update, self.clickable, approved, description), warning=True):
            self._updates_said.add(offer)
            if approved:
                self._offered_install = offer[1:] + (impact.digest if impact else None,)
        else:
            self._schedule_update()

    def _request_impact(self, approved):
        self._impacts[approved] = None

        def finish(impact):
            if self._impacts.get(approved) is None:
                self._impacts[approved] = impact
                self._schedule_update()

        self._session.callback(12.0, lambda: finish(update_impact.UNKNOWN))
        update_impact.fetch(self._session, approved, finish)

    def _install_update(self, target):
        offer = self._update_offer()
        if (not self._garage() or not offer or offer[1] != target
                or not self._offered_install or self._offered_install[:2] != (target, self._destinations.current)):
            self._push(tr(u'%sThis update is no longer available from the garage.') % PREFIX
                       + u' ' + mod_updates.manual_action(), warning=True)
            return
        if not self._installer.start(self._site.mod_update['installed_version'], target, self._offered_install[2]):
            self._push(PREFIX + tr(u'A mod update is already pending.'))
        self._watch_installer()

    def _watch_installer(self):
        if self._installer and not self._installer_pending:
            self._installer_pending = True
            self._session.callback(_DELAY, self._installer_status)

    def _installer_status(self):
        self._installer_pending = False
        status = self._installer.status()
        pending = status and status != self._installer_said and not self._installer.seen(status)
        if pending and self._garage():
            phase, version = status[1:]
            if phase == 'ready' and self._reload_update:
                self._installer.apply_ready(status)
                if not self._session.alive:
                    return
            messages = {
                'preparing': u'Preparing update %s.',
                'ready': u'Update %s is ready. Close World of Tanks to install it.',
                'installed': u'Update %s installed.',
                'live': u'Update %s is active. The mod file will be updated when you close WoT.',
                'failed': u'Update %s could not be installed.',
            }
            text = PREFIX + tr(messages[phase]) % version
            if phase == 'failed' and self.clickable:
                text += u' ' + mod_updates.manual_action()
            if self._push(text, warning=phase == 'failed'):
                self._installer_said = status
                pending = False
                if phase in ('installed', 'failed', 'live'):
                    self._installer.acknowledge(status)
        if pending or self._installer.running:
            self._watch_installer()


def install(session, site, destinations, account, page=None, reload_update=None):
    notices = Notices(session, site, destinations, account, page, reload_update=reload_update)
    notices.install()
    return notices
