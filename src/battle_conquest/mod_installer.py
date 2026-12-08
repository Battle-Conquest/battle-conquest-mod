"""Hand an explicitly requested update to the Windows installer."""
import logging
import os
import re

from battle_conquest import config, mod_updates

_logger = logging.getLogger('battle_conquest.mod_installer')
_STATUS = re.compile(r'([a-f0-9]{32}) (preparing|ready|installed|failed) ([0-9.]+)\Z')


def create(site):
    if os.name != 'nt' or site.page != config.OFFICIAL_SITE + '/my-mod':
        return None
    try:
        from battle_conquest._windows_installer import SCRIPT
        from subprocess import Popen
    except ImportError:
        # Only the public release builder embeds the installer.
        return None
    system_root = os.environ.get('SystemRoot')
    if system_root:
        executable = os.path.join(system_root, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        if os.path.isabs(executable) and os.path.isfile(executable):
            return Installer(executable, SCRIPT, os.path.join(config.CONFIG_DIR, 'update'), Popen)
    return None


class Installer(object):
    def __init__(self, executable, script, directory, launch):
        self._executable = executable
        self._script = script
        self._directory = os.path.abspath(directory)
        self._launch = launch
        self._process = None
        self._job = None

    @property
    def running(self):
        return self._process is not None and self._process.poll() is None

    def start(self, installed, target):
        if self.running:
            return False
        installed, target = mod_updates.version(installed), mod_updates.version(target)
        if not installed or not target or mod_updates.numbers(target) <= mod_updates.numbers(installed):
            return False
        job = os.urandom(16).encode('hex')
        command = (self._script + "\nInvoke-BattleConquestUpdate %d '%s' '%s' '%s'\n"
                   % (os.getpid(), installed, target, job))
        # Pass the fixed script as a single command argument. The only job
        # inputs above are validated ASCII and no Windows command shell runs.
        try:
            if len(command) > 16000:
                raise ValueError('the Windows installer exceeds the command line budget')
            process = self._launch([self._executable, '-NoProfile', '-NonInteractive',
                                    '-Command', command], close_fds=True,
                                   creationflags=0x08000000)  # CREATE_NO_WINDOW
        except (OSError, ValueError):
            _logger.exception('could not start the Windows installer')
            self._process = None
            self._job = (job, target)
            return True
        self._process = process
        self._job = (job, target)
        return True

    def _read(self, name):
        try:
            with open(os.path.join(self._directory, name), 'rb') as handle:
                return handle.read(128)
        except (IOError, OSError):
            return ''

    def status(self):
        running = self.running
        raw = self._read('status')
        match = _STATUS.match(raw)
        result = match.groups() if match and mod_updates.version(match.group(3)) else None
        if self._job is not None:
            job, target = self._job
            if running:
                return result if result and result[0] == job else (job, 'preparing', target)
            if not result or result[0] != job or result[1] not in ('installed', 'failed'):
                return job, 'failed', target
        if result and not running and result[1] in ('preparing', 'ready'):
            result = (result[0], 'failed', result[2])
        return result

    def seen(self, status):
        return self._read('seen') == ' '.join(status)

    def acknowledge(self, status):
        try:
            with open(os.path.join(self._directory, 'seen'), 'wb') as handle:
                handle.write(' '.join(status))
        except (IOError, OSError):
            _logger.debug('could not acknowledge installer status', exc_info=True)
