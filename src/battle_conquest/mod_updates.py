"""Optional server update information, safe to show in the game's HTML labels."""
import json
import re

from battle_conquest.i18n import tr

ACTION = 'battle_conquest.update'
WGMODS_URL = 'https://wgmods.net/8053/'


def version(value):
    if not isinstance(value, basestring) or len(value) > 64:
        return None
    match = re.match(r'^v?([0-9]+\.[0-9]+\.[0-9]+)\Z', value.strip(), re.I)
    # Equivalent spellings must not rearm the same session warning.
    return '.'.join(part.lstrip('0') or '0' for part in match.group(1).split('.')) if match else None


def numbers(value):
    return tuple(int(part) for part in value.split('.'))


def read(response, installed):
    """Old servers and malformed extensions leave linking fully usable."""
    installed = version(installed)
    if getattr(response, 'responseCode', None) != 200:
        return None
    try:
        payload = json.loads(response.body)
    except (ValueError, TypeError, AttributeError):
        return None
    raw = payload.get('mod_update') if isinstance(payload, dict) else None
    if not isinstance(raw, dict) or installed is None:
        return None
    # The server's combined target can be newer than the approved WGMods release.
    approved = version(raw.get('wgmods_version'))
    if approved is None:
        return None
    target = approved if numbers(approved) > numbers(installed) else None
    return {'installed_version': installed, 'wgmods_version': approved, 'target_version': target}


def text(update, installed=''):
    installed = version(installed) or tr('unknown')
    if update is None:
        return tr(u'Mod version: %s. WGMods version unavailable.') % installed
    if update['target_version']:
        return tr(u'Mod version: %s. Update available on WGMods: %s.') % (installed, update['target_version'])
    return tr(u'Mod version: %s. Latest version on WGMods: %s.') % (installed, update['wgmods_version'])


def notice(update, clickable):
    detail = text(update, update['installed_version'])
    action = (u'<a href="event:%s">%s</a>' % (ACTION, tr(u'Download and install manually from WGMods'))
              if clickable else tr(u'Download and install the update manually from %s.') % WGMODS_URL)
    return u'Battle-Conquest: %s %s' % (detail, action)
