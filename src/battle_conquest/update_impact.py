"""Compare the active build to the receipt of the exact approved release."""
import json
import re
from collections import namedtuple
from urlparse import urljoin, urlsplit

from battle_conquest.i18n import tr

Impact = namedtuple('Impact', ('changes', 'digest'))
UNKNOWN = Impact((), None)
_DOWNLOAD = 'https://github.com/Battle-Conquest/battle-conquest-mod/releases/download/v%s/release-build.json'
_HOSTS = ('github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com')
_COLD = ('game_version', 'bootstrap', 'resources', 'openwg')
_HASH = re.compile(r'[a-f0-9]{64}\Z')
_GAME_VERSION = re.compile(r'[0-9]+(?:\.[0-9]+){3}\Z')
_VERSION_XML = re.compile(r'v\.([0-9]+(?:\.[0-9]+){3})(?![0-9.])')


def _matches(pattern, value):
    return isinstance(value, basestring) and bool(pattern.match(value))


def _valid(impact):
    return (isinstance(impact, dict) and type(impact.get('schema')) is int and impact['schema'] == 1
            and _matches(_GAME_VERSION, impact.get('game_version'))
            and all(_matches(_HASH, impact.get(key)) for key in ('bootstrap', 'resources', 'openwg', 'python')))


def allows_reload(active, target):
    return _valid(active) and _valid(target) and all(active[key] == target[key] for key in _COLD)


def read(body, target, active):
    if not isinstance(body, basestring) or len(body) > 65536 or not _valid(active):
        return UNKNOWN
    try:
        receipt = json.loads(body)
        impact = receipt['impact']
        digest = receipt['files']['eu.battle-conquest_%s.wotmod' % target]
        if not _valid(impact) or impact['game_version'] != receipt['game_version'] or not _matches(_HASH, digest):
            return UNKNOWN
    except (ValueError, KeyError, TypeError, RuntimeError):
        return UNKNOWN
    changes = tuple(key for key in _COLD + ('python',) if active[key] != impact[key])
    return Impact(changes, digest if allows_reload(active, impact) else None)


def _redirect(response, url):
    try:
        headers = response.headers()
        location = next((value for name, value in headers.items() if name.lower() == 'location'), None)
        if not location:
            return None
        destination = urljoin(url, location)
        parts = urlsplit(destination)
        if parts.scheme == 'https' and parts.netloc.lower() in _HOSTS:
            return destination
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def fetch(session, approved, done):
    try:
        from battle_conquest._release_impact import IMPACT
    except ImportError:
        done(UNKNOWN)
        return

    try:
        with open('version.xml', 'rb') as handle:
            game = _VERSION_XML.search(handle.read(65536))
    except IOError:
        game = None

    def request(url, redirects):
        def answered(response):
            code = getattr(response, 'responseCode', None)
            if code == 200:
                impact = read(getattr(response, 'body', None), approved, IMPACT)
                if impact.digest and (game is None or game.group(1) != IMPACT['game_version']):
                    impact = Impact(impact.changes, None)
                done(impact)
            elif redirects and code in (301, 302, 303, 307, 308):
                destination = _redirect(response, url)
                if destination:
                    request(destination, redirects - 1)
                else:
                    done(UNKNOWN)
            else:
                done(UNKNOWN)

        try:
            session.fetch(url, answered, timeout=8.0)
        except Exception:
            done(UNKNOWN)

    request(_DOWNLOAD % approved, 2)


def text(impact):
    labels = {
        'game_version': u'World of Tanks version',
        'bootstrap': u'mod loader or installer',
        'resources': u'mod resources',
        'openwg': u'shared OpenWG package',
        'python': u'mod code',
    }
    restart = tr(u'No restart needed.') if impact.digest else tr(u'WoT restart required.')
    changes = u', '.join(tr(labels[key]) for key in impact.changes)
    return u'%s %s' % (restart, tr(u'Changes: %s.') % changes) if changes else restart
