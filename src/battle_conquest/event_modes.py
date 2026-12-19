"""Session-local event mappings and minimal post-battle observations."""
import json
import logging
import re
import weakref

from battle_conquest import config, modes
from battle_conquest.battle_owner import account_id, report_owner
from battle_conquest.destinations import battles_url, valid_url
from battle_conquest.report_sender import retry_later
from battle_conquest.report_wire import answer

_logger = logging.getLogger('battle_conquest.event_modes')
_SYMBOL = re.compile(r'\A[A-Z][A-Z0-9_]{0,95}\Z')
_SLUG = re.compile(r'\A[a-z][a-z0-9_]{0,31}\Z')


def _positive(value):
    return isinstance(value, (int, long)) and not isinstance(value, bool) and 0 < value <= 2147483647


def _version():
    try:
        from helpers import getClientVersion
        version = getClientVersion().strip()
        if isinstance(version, unicode):
            version = version.encode('utf-8')
        if isinstance(version, str) and 0 < len(version) <= 96:
            return version.decode('utf-8')
    except Exception:
        return None


def _resolve(rules, version):
    """Symbolic mappings follow the game. Numeric ones require the exact build."""
    try:
        from constants import ARENA_BONUS_TYPE as constants
    except ImportError:
        return {}
    matches = {}
    for rule in rules:
        if not isinstance(rule, dict) or not _positive(rule.get('id')) or not _positive(rule.get('revision')):
            continue
        slug, symbol = rule.get('slug'), rule.get('symbol')
        if not isinstance(slug, basestring) or not _SLUG.match(slug):
            continue
        if isinstance(symbol, basestring) and _SYMBOL.match(symbol):
            value = getattr(constants, symbol, None)
        elif 'symbol' in rule and symbol is None and version and rule.get('client_version') == version:
            value = rule.get('bonus_type')
        else:
            continue
        if not _positive(value) or modes.mode_of(value, constants) != 'other' or modes.event_submode(value, constants):
            continue
        matches.setdefault(value, set()).add((slug, rule['id'], rule['revision']))
    return dict((value, next(iter(entries))) for value, entries in matches.items() if len(entries) == 1)


class EventModes(object):
    def __init__(self, session, destinations, account, site):
        self._session = session
        self._destinations = destinations
        self._account = account
        self._site = site
        # A login switch cancels in-flight work, but not receipts for the same saved link.
        self._confirmed = weakref.WeakKeyDictionary()
        self.reset()

    def reset(self):
        self._link = None
        self._rules = {}
        self._seen = set()
        self._pending = {}
        self._checking = None
        self._early = {}
        self._secret = None
        self._version = None

    def checking(self, link):
        if self._link is None:
            self._checking = link

    def unavailable(self):
        self._checking = None
        self._early = {}

    def defer(self, report, bonus, queue):
        """Keep the original queued report until the initial mapping lookup completes."""
        link = self._checking
        if (link is None or link is not self._destinations.current or report_owner(report) != link.owner
                or not _positive(bonus) or bonus not in self._pending.get(link, ())):
            return
        if not self._early:
            waiting = self._early

            def expired():
                if self._early is waiting:
                    self.unavailable()

            self._session.callback(config.API_TIMEOUT + 1.0, expired)
        self._early[id(report)] = (report, bonus, queue)

    def waiting(self, report):
        return id(report) in self._early

    def _active(self):
        current = self._destinations.current
        return (current is not None and current is self._link and current.secret and current.secret == self._secret
                and not current.blocked and current.url == battles_url(self._site)
                and valid_url(current.url) and getattr(self._session, 'alive', True))

    def supported(self):
        if not self._active():
            return []
        return sorted(set(rule[0] for rule in self._rules.values()))

    def refresh(self, payload):
        """Called only for a verified /me response for the current secret."""
        before = self.supported()
        data = payload.get('event_modes') if isinstance(payload, dict) else None
        if (not isinstance(data, dict) or data.get('schema') != 1
                or isinstance(data.get('schema'), bool) or not isinstance(data.get('rules'), list)):
            self.reset()
            return bool(before)
        current = self._destinations.current
        if current is None or current.blocked:
            self.reset()
            return False
        pending = self._pending.pop(current, set())
        early = self._early if self._checking is current else {}
        if self._link is not current or self._secret != current.secret:
            self.reset()
            self._link = current
            self._secret = current.secret
        self._version = _version()
        self._rules = _resolve(data['rules'], self._version)
        # A first result can arrive before /me. Persist its classification before delivery.
        changed = set()
        for report, bonus, queue in early.values():
            if bonus in self._rules and self._active() and report_owner(report) == current.owner:
                report['event_submode'], report['event_rule_id'], report['event_rule_revision'] = self._rules[bonus]
                changed.add(queue)
        for queue in changed:
            queue.save()
        for bonus in pending:
            self.observe({'bonusType': bonus}, {'region': current.owner[0], 'id': current.owner[1]})
        return before != self.supported()

    def observe(self, data, owner):
        """Return a known rule or signal the type, independently of report eligibility."""
        try:
            current = self._destinations.current
            if current is None or not current.enabled or current.blocked or not isinstance(owner, dict):
                return
            identity = (owner.get('region'), account_id(owner.get('id')))
            if identity != current.owner or not isinstance(data, dict):
                return
            bonus = data.get('bonusType')
            if not _positive(bonus) or modes.mode_of(bonus) != 'other' or modes.event_submode(bonus):
                return
            if not self._active():
                # Keep only the technical type while the startup /me is in flight.
                if self._link is None and len(self._pending.get(current, ())) < 32:
                    self._pending.setdefault(current, set()).add(bonus)
                return
            if bonus in self._rules:
                return self._rules[bonus]
            if bonus in self._seen or bonus in self._confirmed.get(current, ()) or not self._version:
                return
            from constants import ARENA_BONUS_TYPE as constants
            symbols = []
            for name in dir(constants):
                if _SYMBOL.match(name):
                    value = getattr(constants, name, None)
                    if _positive(value) and value == bonus:
                        symbols.append(name)
            body = json.dumps({'schema': 1, 'region': identity[0], 'client_version': self._version,
                               'bonus_type': bonus, 'symbols': sorted(symbols)[:16]})
            self._seen.add(bonus)
            self._send(bonus, body, self._seen, 0)
        except Exception:
            _logger.warning('event discovery unavailable; normal capture continues')

    def _send(self, bonus, body, generation, attempt):
        if generation is not self._seen or not self._active():
            return
        link = self._link
        if not link.enabled or bonus in self._rules:
            self._seen.discard(bonus)
            return
        live = getattr(self._account, 'live_account', self._account.account)
        if live is None:
            # Avatar transitions can hide the account until the garage is ready.
            self._session.callback(5.0, lambda: self._send(bonus, body, generation, attempt))
            return
        if account_id(live) != link.owner[1]:
            self._seen.discard(bonus)
            return
        secret = link.secret
        # A silent transport and its late callback must settle the attempt only once.
        pending = [True]

        def answered(response):
            if not pending[0]:
                return
            pending[0] = False
            if generation is not self._seen or not self._active() or link.secret != secret:
                return
            code = getattr(response, 'responseCode', None)
            if code is not None and 200 <= code < 300:
                receipt = (answer(response) or {}) if code == 200 else {}
                if (type(receipt.get('schema')) in (int, long) and receipt['schema'] == 1
                        and receipt.get('ok') is True):
                    self._confirmed.setdefault(link, set()).add(bonus)
                    return
                # A proxy can return an HTML page with status 200 during maintenance.
                code = None
            if code == 401:
                self._destinations.block(link.owner, secret, 'revoked')
            elif retry_later(code):
                if not link.enabled or attempt >= 3:
                    # A later battle can signal this type again if no request succeeded.
                    self._seen.discard(bonus)
                    return
                delay = 900.0 if code == 429 else (10.0, 60.0, 300.0)[attempt]
                self._session.callback(delay, lambda: self._send(bonus, body, generation, attempt + 1))

        try:
            self._session.callback(config.API_TIMEOUT + 5.0, lambda: answered(None))
            self._session.fetch(self._site + '/api/mod/event-mode-observations', answered,
                                headers={'X-Mod-Secret': secret, 'Content-Type': 'application/json'},
                                timeout=config.API_TIMEOUT, method='POST', post_data=body)
        except Exception:
            answered(None)
