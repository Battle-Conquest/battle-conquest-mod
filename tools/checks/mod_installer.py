"""Exercise the advertised action and installer status in a simulated garage."""
import os
import shutil
import tempfile

from checks.common import check
from checks.mod_updates import _response, _update
from checks.notices import ORIGINAL_HANDLE, _Account, _Handlers, _Session, _Site, _places, _with_handlers


class _Process(object):
    code = None

    def poll(self):
        return self.code


def check_mod_installer():
    from battle_conquest import mod_installer, mod_updates, notices

    directory = tempfile.mkdtemp()
    session = _Session()
    process, calls, pushed = _Process(), [], []

    def launch(args, **options):
        calls.append((args, options))
        return process

    installer = mod_installer.Installer('powershell.exe', '# bundled script', directory, launch)
    _with_handlers(True)
    places = _places()
    places.remember('Battle-Conquest', ['random'], 'a' * 64, enabled=False)
    site = _Site(places)
    site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
    controller = notices.Notices(session, site, places, _Account(), garage=lambda: True,
                                 push=lambda text, warning=False: pushed.append((text, warning)) or True)
    controller._installer = installer
    try:
        controller.install()
        session.run_later()
        action = mod_updates.INSTALL_ACTION + '1.1.0'
        check('an approved update uses its own version even when GitHub is ahead',
              len(pushed) == 1 and 'event:' + action in pushed[0][0]
              and 'event:' + mod_updates.ACTION in pushed[0][0] and not calls)
        handle = _Handlers().handleAction
        site.mod_update = mod_updates.read(_response(_update(wg=None)), '1.0.0')
        site.changed()
        session.run_later()
        handle(None, 1, 2, action)
        check('GitHub alone keeps the manual action and invalidates the displayed approval',
              not calls and mod_updates.INSTALL_ACTION not in pushed[-2][0]
              and mod_updates.ACTION in pushed[-1][0])
        site.mod_update = mod_updates.read(_response(_update()), '1.0.0')
        site.changed()
        places.remember('Battle-Conquest', ['random'], 'b' * 64)
        site.changed()
        handle(None, 1, 2, action)
        check('a click cannot reuse a notice from a replaced link', not calls)
        session.run_later()
        handle(None, 1, 2, action)
        handle(None, 1, 2, action)
        check('a newly displayed offer starts one detached installer',
              len(calls) == 1 and calls[0][1].get('close_fds') is True
              and "'1.0.0' '1.1.0'" in calls[0][0][-1]
              and ('b' * 64) not in calls[0][0][-1])
        session.run_later()
        check('the installer announces preparation', u'Preparing update 1.1.0' in pushed[-1][0])
        job = installer.status()[0]
        with open(os.path.join(directory, 'status'), 'wb') as stream:
            stream.write('%s ready 1.1.0' % job)
        session.run_later()
        check('the garage tells the player when it is safe to close',
              u'Close World of Tanks' in pushed[-1][0])
        process.code = 1
        session.run_later()
        check('a job that exits without completing retains the manual link',
              pushed[-1][1] and u'could not be installed' in pushed[-1][0]
              and mod_updates.ACTION in pushed[-1][0])
        check('a terminal result is acknowledged across reloads',
              installer.seen((job, 'failed', '1.1.0')))

        def finish():
            with open(os.path.join(directory, 'status'), 'wb') as stream:
                stream.write('%s installed 1.1.0' % job)
            return 0

        process.poll = finish
        check('a result written just before process exit is read as complete',
              installer.status() == (job, 'installed', '1.1.0'))
    finally:
        session.real.close()
        shutil.rmtree(directory)
    check('the installer action hook is restored by identity', _Handlers.__dict__['handleAction'] is ORIGINAL_HANDLE)
