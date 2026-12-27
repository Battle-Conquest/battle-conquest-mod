"""Exercise the WoT browser adapter, both entry points and the explicit fallback."""
import sys
import types

from checks.common import check
from checks.engine import FakeBigWorld, FakeEvent
from checks.notices import _Handlers, _notices


def fire(event, *args):
    for handler in list(event.handlers):
        handler(*args)


class Controller(object):
    def __init__(self):
        self.onBrowserDeleted = FakeEvent()
        self.requests = []
        self.pending = []
        self.windows = {}

    def load(self, **kwargs):
        self.requests.append(kwargs)
        return len(self.requests)

    def process(self, func):
        def start():
            task = func()
            self.pending.append((next(task), task))
        return start

    def finish(self):
        key, task = self.pending.pop(0)
        browser = type('Browser', (object,), {'onLoadEnd': FakeEvent()})()
        self.windows[key] = browser
        try:
            task.send(key)
        except StopIteration:
            pass
        return browser.onLoadEnd

    def getBrowser(self, key):
        return self.windows.get(key)

    def delBrowser(self, key):
        self.windows.pop(key)
        fire(self.onBrowserDeleted, key)


def check_site_browser():
    from battle_conquest import garage_display, notices, site_link
    from battle_conquest.runtime import session as runtime
    from helpers import dependency

    controller, engine = Controller(), FakeBigWorld()
    saved = (dependency.instance, runtime.BigWorld, garage_display.at_garage,
             garage_display.garage_ready, site_link.open_url, notices.push)
    modules = ('skeletons.gui.game_control', 'adisp', 'notification', 'notification.actions_handlers')
    previous = dict((name, sys.modules.get(name)) for name in modules)
    session = runtime.Session(1465)
    account = type('Account', (object,), {'account': '123', 'live_account': '123'})()
    places = type('Places', (object,), {'current': None})()
    panel = type('Panel', (object,), {'close': lambda self: None})()
    view = garage_display.Displays(session, account, places, None, panel, preferences=object())
    view.garage = type('Garage', (object,), {'ready': lambda self: True})()
    view.scope, view.scope_key = 'current', (123, None)
    session.on_close(view.close)
    external, warnings = [], []
    payload = {'scope': 'current', 'action': 'website', 'selection': 'https://example.org'}
    native = types.ModuleType('skeletons.gui.game_control')
    native.IBrowserController = object()
    adisp = types.ModuleType('adisp')
    adisp.adisp_process = controller.process
    sys.modules['skeletons.gui.game_control'] = native
    sys.modules['adisp'] = adisp
    dependency.instance = lambda interface: controller if interface is native.IBrowserController else None
    runtime.BigWorld = engine
    garage_display.at_garage = garage_display.garage_ready = lambda: True
    site_link.open_url = external.append
    notices.push = lambda text, warning=False: warnings.append(text)
    handler, owned, _, _, _, _ = _notices()
    handler._garage = lambda: True
    home = 'https://battle-conquest.eu/'
    try:
        view.command(dict(payload, scope='old'))
        check('stale cards cannot request a browser', not controller.requests)
        view.command(payload)
        panel.open_site()
        check('unlinked card and native button share one pending request to the fixed public URL',
              controller.requests == [dict(url=home, title='Battle-Conquest', isAsync=True,
                                            isModal=True, showCloseBtn=True, showActionBtn=False)])
        event = controller.finish()
        fire(event, home, True, 200)
        fire(controller.onBrowserDeleted, 900)
        engine.run_pending()
        panel.open_site()
        check('a loaded window stays open without duplicates or fallback', len(controller.requests) == 1
              and controller.windows and not warnings and not external)
        controller.delBrowser(1)
        check('normal close releases subscriptions silently', not event.handlers and not warnings
              and not controller.onBrowserDeleted.handlers)
        panel.open_site()
        event = controller.finish()
        fire(event, home, False, 418)
        fire(event, home, False, 418)
        engine.run_pending()
        check('allowlist denial offers the external browser once without launching it',
              len(warnings) == 1 and 'event:' + notices.EXTERNAL_SITE in warnings[0]
              and not controller.windows and not external)
        _Handlers().handleAction(None, 1, 2, notices.EXTERNAL_SITE)
        check('only the notification action opens the public home externally', external == [home])
        view.command(payload)
        controller.finish()
        controller.delBrowser(3)
        check('failed creation offers the fallback', len(warnings) == 2)
        view.command(payload)
        engine.run_pending()
        controller.finish()
        check('a late creation after timeout is disposed of', not controller.windows and len(warnings) == 3)
        view.command(payload)
        account.live_account = '456'
        controller.finish()
        view.command(payload)
        check('an account switch cancels pending and stale commands silently',
              not controller.windows and not controller.pending and len(warnings) == 3)
        account.live_account = '123'
        del sys.modules['adisp']
        view.command(payload)
        check('missing browser API offers an explicit fallback', len(warnings) == 4 and external == [home])
        sys.modules['adisp'] = adisp
        view.command(payload)
        event = controller.finish()
        fire(event, home, True, 503)
        engine.run_pending()
        check('a loaded HTTP error does not count as a successful visit', len(warnings) == 5)
        view.command(payload)
        event = controller.finish()
        session.close()
        fire(event, home, False, 418)
        engine.run_pending()
        check('reload cancels all browser work and ignores late signals', not controller.windows
              and not controller.onBrowserDeleted.handlers and not engine.pending and len(warnings) == 5)
    finally:
        session.close()
        owned.real.close()
        (dependency.instance, runtime.BigWorld, garage_display.at_garage,
         garage_display.garage_ready, site_link.open_url, notices.push) = saved
        for name, value in previous.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value
