"""Local display switches, independent of sending and scoped to game accounts."""
import errno
import logging
import os

from battle_conquest import config
from battle_conquest.local_store import load_json, save_json

_logger = logging.getLogger('battle_conquest.display_preferences')
STORE = os.path.join(config.CONFIG_DIR, 'garage-displays.json')


class Preferences(object):
    def __init__(self, store=STORE):
        self.store, self.accounts = store, {}
        self._writable = True
        try:
            data = load_json(store)
            if (not isinstance(data, dict) or type(data.get('schema')) not in (int, long)
                    or data['schema'] != 1 or not isinstance(data.get('accounts'), dict)):
                raise ValueError('unsupported display preferences')
            self.accounts = data['accounts']
        except (IOError, OSError) as error:
            self._writable = error.errno == errno.ENOENT
        except (ValueError, TypeError):
            self._writable = False
        if not self._writable:
            _logger.warning('garage display preferences unreadable or unsupported; changes are session-only')

    def key(self, account):
        return '%s|%s|%s' % (config.SITE.rstrip('/'), config.REGION, account)

    def get(self, account):
        row = self.accounts.get(self.key(account), {})
        if not isinstance(row, dict):
            row = {}
        return dict((key, row[key] if isinstance(row.get(key), bool) else default)
                    for key, default in (('widget', True), ('details', False)))

    def set(self, account, name, value, fallback_dismissed=None):
        if (not account or name not in ('widget', 'details', 'compact') or not isinstance(value, bool)
                or (fallback_dismissed is not None and not isinstance(fallback_dismissed, bool))):
            return
        row = self.get(account)
        # Save visibility and fallback intent together: a second write can fail
        # after the first has already committed a contradictory visible state.
        row['fallback_dismissed'] = (self.fallback_dismissed(account)
                                     if fallback_dismissed is None else fallback_dismissed)
        row['compact'] = self.compact(account)
        row[name] = value
        self.accounts[self.key(account)] = row
        # Rotating an unreadable file would replace the last usable backup.
        if not self._writable:
            return
        try:
            save_json(self.store, {'schema': 1, 'accounts': self.accounts})
        except (IOError, OSError):
            _logger.exception('could not save display preferences')

    def compact(self, account):
        row = self.accounts.get(self.key(account), {})
        return isinstance(row, dict) and row.get('compact') is True

    def fallback_dismissed(self, account):
        row = self.accounts.get(self.key(account), {})
        return isinstance(row, dict) and row.get('fallback_dismissed') is True
