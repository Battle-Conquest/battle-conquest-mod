"""One garage-owned WoT browser. Linking always uses the system browser."""
import logging

from battle_conquest import config
from battle_conquest.i18n import tr
from battle_conquest.runtime.session import Session

_logger = logging.getLogger('battle_conquest.site_browser')
HOME = config.OFFICIAL_SITE + '/'


def load_browser(ready):
    from adisp import adisp_process
    from helpers import dependency
    from skeletons.gui.game_control import IBrowserController

    @adisp_process
    def load():
        try:
            controller = dependency.instance(IBrowserController)
            browser_id = yield controller.load(url=HOME, title=tr('Battle-Conquest'),
                                               isAsync=True, isModal=True, showCloseBtn=True,
                                               showActionBtn=False)
        except Exception:
            ready(None, None)
            return
        ready(controller, browser_id)

    load()


def remove_browser(controller, browser_id):
    try:
        if controller.getBrowser(browser_id) is not None:
            from gui.shared.event_dispatcher import hideWebBrowser
            hideWebBrowser(browser_id)
    except Exception:
        _logger.debug('could not hide the site window')
    try:
        if controller.getBrowser(browser_id) is not None:
            controller.delBrowser(browser_id)
    except Exception:
        _logger.warning('could not release the site browser')


class SiteBrowser(object):
    def __init__(self, session, current, unavailable):
        self.session = session
        self.current = current
        self.unavailable = unavailable
        self.attempt = None
        self.controller = self.browser_id = None
        self.loaded = False

    def open(self):
        if self.attempt is not None or not self.session.alive or not self.current():
            return
        attempt = self.attempt = Session(self.session.generation)
        attempt.callback(15.0, self.timeout)

        def ready(controller, browser_id):
            # The client's asynchronous creation can finish after a reload.
            if not attempt.alive:
                if controller is not None and browser_id is not None:
                    remove_browser(controller, browser_id)
                return
            if controller is None or browser_id is None:
                self.fail()
                return
            self.controller, self.browser_id = controller, browser_id
            if not self.current():
                self.close()
                return
            try:
                browser = controller.getBrowser(browser_id)
                attempt.subscribe(controller.onBrowserDeleted, self.deleted)
                attempt.subscribe(browser.onLoadEnd, self.load_end)
            except Exception:
                self.fail()

        try:
            load_browser(ready)
        except Exception:
            self.fail()

    def load_end(self, url, isLoaded, httpStatusCode=None):
        # WoT also reports allowlist refusals here. Let the controller finish
        # dispatching its own load event before removing the failed browser.
        if not self.loaded:
            if not isLoaded or (httpStatusCode and httpStatusCode >= 400):
                self.attempt.callback(0.0, self.fail)
            else:
                self.loaded = True

    def deleted(self, browser_id):
        if browser_id == self.browser_id:
            self.controller = None
            if self.loaded:
                self.close()
            else:
                # The controller deletes the instance on failed creation.
                self.fail()

    def timeout(self):
        if not self.loaded:
            self.fail()

    def fail(self):
        if self.attempt is not None:
            self.close()
            if self.session.alive and self.current():
                self.unavailable()

    def close(self):
        if self.attempt is not None:
            self.attempt.close()
            self.attempt = None
            controller, browser_id = self.controller, self.browser_id
            self.controller = self.browser_id = None
            self.loaded = False
            if controller is not None:
                remove_browser(controller, browser_id)
