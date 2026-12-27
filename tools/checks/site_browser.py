"""Exercise the WoT browser adapter, both entry points and the explicit fallback."""
import sys
import types

from checks.common import check
from checks.engine import FakeBigWorld, FakeEvent
from checks.notices import _Handlers, _notices


def fire(event, *args):
    for handler in list(event.handlers):
        handler(*args)


class BrowserClock(FakeBigWorld):
    """Run next-frame callbacks separately from the browser timeout."""

    def __init__(self):
        super(BrowserClock, self).__init__()
        self.immediate = []

    def callback(self, delay, func):
        handle = super(BrowserClock, self).callback(delay, func)
        if delay == 0:
            self.immediate.append(handle)
        return handle

    def next_frame(self):
        due, self.immediate = self.immediate, []
        for handle in due:
            func = self.pending.pop(handle, None)
            if func is not None:
                func()


class Windows(object):
    def __init__(self):
        self.containerManager = self.loaderManager = self
        self.loading, self.created = set(), set()

    def isViewCreated(self, key):
        return key in self.created

    def isViewLoading(self, key):
        return key in self.loading

    def cancelLoading(self, key):
        self.loading.remove(key)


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
    from battle_conquest import garage_display, notices, site_browser, site_link
    from battle_conquest.runtime import session as runtime
    from helpers import dependency

    controller, engine = Controller(), BrowserClock()
    saved = (dependency.instance, runtime.BigWorld, garage_display.at_garage,
             garage_display.garage_ready, site_link.open_url, notices.push)
    modules = ('skeletons.gui.game_control', 'adisp', 'notification', 'notification.actions_handlers',
               'gui.Scaleform.daapi.settings.views', 'gui.Scaleform.framework.entities.View',
               'gui.shared.utils.functions', 'skeletons.gui.app_loader')
    parents = ('gui.Scaleform', 'gui.Scaleform.daapi', 'gui.Scaleform.daapi.settings',
               'gui.Scaleform.framework', 'gui.Scaleform.framework.entities', 'gui.shared', 'gui.shared.utils')
    previous = dict((name, sys.modules.get(name)) for name in modules + parents)
    for name in parents:
        if name not in sys.modules:
            package = types.ModuleType(name)
            package.__path__ = []
            sys.modules[name] = package
    session = runtime.Session(1465)
    account = type('Account', (object,), {'account': '123', 'live_account': '123'})()
    places = type('Places', (object,), {'current': None, 'linked': False})()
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
    windows = Windows()
    views = types.ModuleType('gui.Scaleform.daapi.settings.views')
    views.VIEW_ALIAS = type('Alias', (object,), {'BROWSER_WINDOW_MODAL': 'modal'})
    keys = types.ModuleType('gui.Scaleform.framework.entities.View')
    keys.ViewKey = lambda alias, name: (alias, name)
    functions = types.ModuleType('gui.shared.utils.functions')
    functions.getViewName = lambda alias, key: '%s_%s' % (alias, key)
    loader = types.ModuleType('skeletons.gui.app_loader')
    loader.IAppLoader = object()
    for module in (views, keys, functions, loader):
        sys.modules[module.__name__] = module
    app = type('Loader', (object,), {'getApp': lambda self: windows})()
    dependency.instance = {native.IBrowserController: controller, loader.IAppLoader: app}.get
    runtime.BigWorld = engine
    garage_display.at_garage = garage_display.garage_ready = lambda: True
    site_link.open_url = external.append
    notices.push = lambda text, warning=False: warnings.append(text)
    handler, owned, _, _, _, _ = _notices(places=places)
    handler._garage = lambda: True
    home = 'https://battle-conquest.eu/'
    try:
        view.command(dict(payload, scope='old'))
        check('stale cards cannot request a browser', not controller.requests)
        view.garage.ready = lambda: False
        panel.open_site()
        check('an unavailable native panel cannot open the site', not controller.requests)
        view.command(payload)
        check('the visible card works independently of native window detection', len(controller.requests) == 1)
        view.garage.ready = lambda: True
        panel.open_site()
        check('unlinked card and native button share one pending request to the fixed public URL',
              controller.requests == [dict(url=home, title='Battle-Conquest', isAsync=True,
                                            isModal=True, showCloseBtn=True, showActionBtn=False)])
        event = controller.finish()
        fire(event, home, True, 200)
        windows.created.add(('modal', 'modal_1'))
        fire(controller.onBrowserDeleted, 900)
        engine.run_pending()
        panel.open_site()
        check('a loaded window stays open without duplicates or fallback', len(controller.requests) == 1
              and controller.windows and not warnings and not external)
        controller.delBrowser(1)
        windows.created.clear()
        check('normal close releases subscriptions silently', not event.handlers and not warnings
              and not controller.onBrowserDeleted.handlers)
        panel.open_site()
        event = controller.finish()
        fire(event, home, False, 418)
        fire(event, home, False, 418)
        engine.next_frame()
        check('allowlist denial offers the external browser on the next frame without launching it',
              len(warnings) == 1 and 'event:' + notices.EXTERNAL_SITE in warnings[0]
              and not controller.windows and not external)
        engine.run_pending()
        check('the timeout cannot repeat the denial notice', len(warnings) == 1 and not external)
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
        windows.loading.update([('modal', 'modal_6'), ('modal', 'modal_900')])
        fire(event, home, True, 503)
        engine.next_frame()
        check('HTTP error cancels only the failed window on the next frame',
              len(warnings) == 5 and windows.loading == set([('modal', 'modal_900')]))
        engine.run_pending()
        check('the timeout cannot repeat the HTTP error notice', len(warnings) == 5 and external == [home])
        view.command(payload)
        event = controller.finish()
        fire(event, home, True, 200)
        windows.created.add(('modal', 'modal_900'))
        engine.run_pending()
        check('a successful page without its Scaleform window falls back and permits a retry',
              len(warnings) == 6 and not controller.windows and not view.browser.attempt)
        view.command(payload)
        event = controller.finish()
        session.close()
        fire(event, home, False, 418)
        engine.run_pending()
        check('reload cancels all browser work and ignores late signals', not controller.windows
              and not controller.onBrowserDeleted.handlers and not engine.pending and len(warnings) == 6)

        # Reproduce the dev loader purging an old Python 2 module while adisp
        # still holds its generator. Keep a second request alive across it.
        old = types.ModuleType('old_site_browser')
        execfile(site_browser.__file__, old.__dict__)
        retiring = runtime.Session(1466)
        first = old.SiteBrowser(retiring, lambda: True, notices.site_unavailable)
        retiring.on_close(first.close)
        first.open()
        retiring.close()
        del old
        active = runtime.Session(1467)
        second = site_browser.SiteBrowser(active, lambda: True, notices.site_unavailable)
        active.on_close(second.close)
        try:
            second.open()
            controller.pending.reverse()
            current = controller.finish()
            fire(current, home, True, 200)
            controller.finish()
            check('a creation after module purge releases only the retired window',
                  list(controller.windows) == [second.browser_id] and second.loaded and len(warnings) == 6)
        finally:
            active.close()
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
