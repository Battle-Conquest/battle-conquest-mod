"""Display readiness, separate from the account gate used for report transport."""
import logging

from battle_conquest.report_sender import at_garage

_logger = logging.getLogger('battle_conquest.quest_garage')
_said_unavailable = False


def garage_ready():
    if not at_garage():
        return False
    try:
        from helpers import dependency
        from skeletons.gui.shared.utils import IHangarSpace
        from gui.Scaleform.Waiting import Waiting
        space = dependency.instance(IHangarSpace)
        return bool(space is not None and space.spaceInited and not Waiting.isVisible())
    except Exception:
        global _said_unavailable
        if not _said_unavailable:
            _said_unavailable = True
            _logger.warning('garage readiness unavailable; panel waits for the loaded hangar')
        return False


class DetailsReady(object):
    """The native root floats above the lobby, even when its hangar is covered."""

    def __init__(self, session, panel, account):
        self.session, self.panel, self.account = session, panel, account
        self.route_event = self.window_event = None
        self.warned = False

    def changed(self, *args):
        if self.panel.root is not None and self.panel.root.visible and not self():
            self.panel.visible(False, preserve_draft=True)

    def __call__(self):
        if (not garage_ready() or self.account.live_account != self.account.account
                or (self.panel.input_blocked and self.panel.input_blocked())):
            return False
        try:
            from gui.Scaleform.lobby_entry import getLobbyStateMachine
            from gui.impl.lobby.hangar.states import DefaultHangarState, HangarState, LegacyHangarState
            from frameworks.wulf.gui_constants import ShowingStatus, WindowLayer
            from helpers import dependency
            from skeletons.gui.impl import IGuiLoader
            machine = getLobbyStateMachine()
            if machine is None:
                return False
            if self.route_event is not machine.onVisibleRouteChanged:
                self.session.subscribe(machine.onVisibleRouteChanged, self.changed)
                self.route_event = machine.onVisibleRouteChanged
            # The parent hangar remains entered under loadout and other child views.
            if type(machine.visibleState) not in (DefaultHangarState, HangarState, LegacyHangarState):
                return False
            windows = dependency.instance(IGuiLoader).windowsManager
            if self.window_event is not windows.onWindowShowingStatusChanged:
                self.session.subscribe(windows.onWindowShowingStatusChanged, self.changed)
                self.window_event = windows.onWindowShowingStatusChanged

            def covers(window):
                return (window.showingStatus != ShowingStatus.HIDDEN and
                        (window.layer == WindowLayer.FULLSCREEN_WINDOW or
                         window.layer in (WindowLayer.WINDOW, WindowLayer.TOP_WINDOW) and
                         (window.isModal() or window.isFocused)))

            return not windows.findWindows(covers)
        except Exception:
            if not self.warned:
                self.warned = True
                _logger.warning('cannot identify the foreground hangar; hiding details', exc_info=True)
            return False
