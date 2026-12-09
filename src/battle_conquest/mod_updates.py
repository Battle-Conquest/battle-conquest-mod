"""Optional server update information, safe to show in the game's HTML labels."""
import json

from battle_conquest.i18n import tr
import re

ACTION = 'battle_conquest.update'
INSTALL_ACTION = 'battle_conquest.install_update.'


def version(value):
    if not isinstance(value, basestring) or len(value) > 64:
        return None
    match = re.match(r'^v?([0-9]+\.[0-9]+\.[0-9]+)\Z', value.strip(), re.I)
    # Match the server's numeric spelling so equivalent source versions cannot
    # disagree on the target or rearm the same session's warning.
    return '.'.join(part.lstrip('0') or '0' for part in match.group(1).split('.')) if match else None


def numbers(value):
    return tuple(int(part) for part in value.split('.'))


def approved_target(update):
    if update:
        approved = update['wgmods_version']
        if approved and numbers(approved) > numbers(update['installed_version']):
            return approved
    return None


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
    result = {'installed_version': installed}
    newer = []
    for source in ('wgmods', 'github'):
        available = version(raw.get(source + '_version'))
        result[source + '_version'] = available
        if available and numbers(available) > numbers(installed):
            newer.append((source, available))
    # The target is verified against the advertised stable sources, including
    # the GitHub-only case, before it is allowed into a clickable notice.
    target = max((item[1] for item in newer), key=numbers) if newer else None
    declared = raw.get('target_version')
    if (declared is not None and version(declared) is None) or version(declared) != target:
        return None
    result['target_version'] = target
    result['recommended_source'] = newer[0][0] if newer else None
    return result


def text(update, installed=''):
    installed = version(installed) or tr('unknown')
    if update is None:
        return tr(u'Mod version: %s. Update information unavailable.') % installed
    sources = u', '.join(u'%s %s' % (label, update.get(source + '_version') or tr(u'unknown'))
                         for source, label in (('wgmods', 'WGMods'), ('github', 'GitHub')))
    if update.get('target_version'):
        recommended = 'WGMods' if update['recommended_source'] == 'wgmods' else 'GitHub'
        return (tr(u'Mod version: %s. Update available: %s. %s. Recommended download: %s.')
                % (installed, update['target_version'], sources, recommended))
    return tr(u'Mod version: %s. %s. No newer known version.') % (installed, sources)


def manual_action():
    return u'<a href="event:%s">%s</a>' % (ACTION, tr(u'Update my mod'))


def notice(update, clickable, approved=None, impact=None):
    detail = text(update, update['installed_version'])
    action = (manual_action() if clickable
              else tr(u'Open the mod settings and click Open to update your mod on the site.'))
    if clickable and approved:
        description = tr(u'Version %s: %s') % (approved, impact or tr(u'WoT restart required.'))
        action = u'%s <a href="event:%s%s">%s</a> %s' % (
            description, INSTALL_ACTION, approved,
            tr(u'Install version %s') % approved, action)
    return u'Battle-Conquest: %s %s' % (detail, action)
