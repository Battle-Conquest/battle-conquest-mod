"""Load a built .wotmod the way the client does, outside the game.

    python2.7 tools/release_check.py dist/eu.battle-conquest_1.0.0.wotmod [compatible-newer.wotmod]

The selftest drives the mod from its sources. A release is something else:
compiled modules only, imported from scripts/client/. This extracts the
package, imports it from its .pyc files with the fake client of tools/checks,
and checks that the entry point starts and stops the mod, and that nothing in
it is named after the mod it grew out of -- the two have to install side by
side.

Python 2.7, same as the client.
"""
import hashlib
import imp
import json
import logging
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

from checks.client import install_fake_client
from checks.common import check
from checks.engine import FakeBigWorld


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    package_path = os.path.abspath(sys.argv[1])
    update_path = os.path.abspath(sys.argv[2]) if len(sys.argv) == 3 else None
    logging.basicConfig(level=logging.INFO, format='       %(name)s: %(message)s')
    workdir = tempfile.mkdtemp(prefix='battle-conquest-release-')
    try:
        with zipfile.ZipFile(package_path) as archive:
            names = archive.namelist()
            package_id = ET.fromstring(archive.read('meta.xml')).findtext('id')
            stored = all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
            archive.extractall(workdir)
        res = os.path.join(workdir, 'res')
        check('no source file ships', not [n for n in names if n.endswith('.py')])
        # The client rejected deflated members outright in 2.3.1.3.
        check('every member is stored, not deflated', stored)
        check('the entry point is where the client loads mods from',
              'res/scripts/client/gui/mods/mod_battle_conquest.pyc' in names)
        check('the menu icon ships', 'res/gui/maps/icons/battle_conquest/icon.png' in names)
        check('Gameface card and native/legacy layout maps ship', all(path in names for path in (
            'res/gui/gameface/mods/battle_conquest/Garage/Garage.js',
            'res/gui/gen_resources/battle_conquest.json', 'res/mods/configs/res_map/battle_conquest.json',
            'res/scripts/client/battle_conquest/web/hangar/garage.js',
            'res/scripts/client/battle_conquest/web/hangar/garage_scroll.js',
            'res/scripts/client/battle_conquest/web/hangar/garage.css')))
        check('nothing is named after unicum.gg-mod, so the two install side by side',
              not [n for n in names if 'unicum' in n.lower()])

        game = os.path.join(workdir, 'game')
        os.makedirs(game)
        os.chdir(game)
        install_fake_client(FakeBigWorld())
        sys.path.insert(0, os.path.join(res, 'scripts', 'client'))

        entry = imp.load_compiled('mod_battle_conquest',
                                  os.path.join(res, 'scripts', 'client', 'gui', 'mods', 'mod_battle_conquest.pyc'))
        entry.init()
        import battle_conquest
        from battle_conquest.quest_garage_widgets import PALETTE, TEXTURES
        check('every native garage surface ships, including its transparent content texture',
              all('res/' + TEXTURES + role + '.dds' in names for role in PALETTE))
        from battle_conquest.quest_garage_widgets import FONT
        from checks.native_font import metrics
        font, glyphs, height = metrics(FONT, res)
        check('the isolated Unicode font, atlas and licence ship together',
              'res/' + font.findtext('generated/map') in names
              and 'res/system/fonts/battle_conquest/LICENSE-DejaVu.txt' in names
              and ord(u'\u00e9') in glyphs and ord(u'\u0153') in glyphs)
        check('the package is the compiled one from the package',
              os.path.dirname(battle_conquest.__file__) == os.path.join(res, 'scripts', 'client', 'battle_conquest'))
        check('the entry point started the mod', entry._loaded is battle_conquest and battle_conquest._session is not None)
        check('the entry point carries the released version', entry.__version__ == battle_conquest.VERSION)
        has_installer = 'res/scripts/client/battle_conquest/_windows_installer.pyc' in names
        if has_installer:
            from battle_conquest._windows_installer import SCRIPT
            check('the Windows installer ships in the compiled public mod',
                  package_id == 'eu.battle-conquest' and 'function Invoke-BattleConquestUpdate' in SCRIPT)
        impact_path = 'res/scripts/client/battle_conquest/update-impact.json'
        if impact_path in names:
            from battle_conquest._release_impact import IMPACT
            with zipfile.ZipFile(package_path) as package:
                check('the published impact manifest matches the installed metadata',
                      IMPACT == json.loads(package.read(impact_path)))

        if update_path:
            check_reload(entry, update_path)
        entry.fini()
        check('the entry point stops the mod', entry._loaded is None)
        if update_path:
            from checks.fakes import FakeBattleResultsService, ORIGINAL_POST_RESULT
            check('the updated package restores the original result hook by identity',
                  FakeBattleResultsService.__dict__['postResult'] is ORIGINAL_POST_RESULT)
    finally:
        os.chdir(TOOLS)
        shutil.rmtree(workdir, ignore_errors=True)
    # check() exits on the first failure.
    print('\nrelease check passed')


def check_reload(entry, path):
    from checks.fakes import FakeBattleResultsService

    old = entry._loaded
    old_version = old.VERSION
    old_session = old._session
    with open(path, 'rb') as stream:
        digest = hashlib.sha256(stream.read()).hexdigest()
    with zipfile.ZipFile(path) as package:
        target = ET.fromstring(package.read('meta.xml')).findtext('version')
    check('a mismatched receipt leaves the current session active',
          not entry._reload_update(path, '0' * 64, target) and entry._loaded is old and old_session.alive)
    held_hook = FakeBattleResultsService.__dict__['postResult']

    def foreign_hook(*args, **kwargs):
        return held_hook(*args, **kwargs)

    FakeBattleResultsService.postResult = foreign_hook
    try:
        check('a hook held by another mod forces restart before touching the live session',
              entry._reload_update(path, digest, target) is False and entry._loaded is old and old_session.alive
              and FakeBattleResultsService.__dict__['postResult'] is foreign_hook)
    finally:
        FakeBattleResultsService.postResult = held_hook
    check('an incompatible Python load restores the packaged version',
          not entry._reload_update(path, digest, '99.99.99') and entry._loaded.VERSION == old_version
          and entry._loaded._session.alive and not old_session.alive)

    from battle_conquest.mod_installer import Installer

    class Process(object):
        def poll(self):
            return None

    installer = Installer('powershell.exe', '# packaged script', os.getcwd(), lambda *args, **kw: Process(),
                          old_version, entry._reload_update)
    installer.start(old_version, target, digest)
    job = installer.status()[0]
    os.mkdir(job)
    shutil.copyfile(path, os.path.join(job, 'package.tmp'))
    with open('status', 'wb') as stream:
        stream.write('%s ready %s' % (job, target))
    check('a compatible verified package replaces the Python session',
          installer.apply_ready(installer.status()) and entry._loaded.VERSION == target
          and entry.__version__ == target and entry._loaded._session.alive)
    check('the stable bootstrap authorizes persistent replacement after the old callback resumes',
          not os.path.exists(os.path.join(job, 'cancel-install')))


if __name__ == '__main__':
    main()
