"""Load a built .wotmod the way the client does, outside the game.

    python2.7 tools/release_check.py dist/eu.battle-conquest_1.0.0.wotmod

The selftest drives the mod from its sources. A release is something else:
compiled modules only, imported from scripts/client/. This extracts the
package, imports it from its .pyc files with the fake client of tools/checks,
and checks that the entry point starts and stops the mod, and that nothing in
it is named after the mod it grew out of -- the two have to install side by
side.

Python 2.7, same as the client.
"""
import imp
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
from checks.fakes import FakeBattleResultsService, ORIGINAL_POST_RESULT


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    package_path = os.path.abspath(sys.argv[1])
    logging.basicConfig(level=logging.INFO, format='       %(name)s: %(message)s')
    workdir = tempfile.mkdtemp(prefix='battle-conquest-release-')
    try:
        with zipfile.ZipFile(package_path) as archive:
            names = archive.namelist()
            try:
                metadata = ET.fromstring(archive.read('meta.xml'))
            except (KeyError, ET.ParseError):
                raise SystemExit('package meta.xml is missing or invalid')
            stored = all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
            archive.extractall(workdir)
        res = os.path.join(workdir, 'res')
        check('no source file ships', not [n for n in names if n.endswith('.py')])
        updater_files = {'mod_installer.pyc', '_windows_installer.pyc', 'update_impact.pyc',
                         '_release_impact.pyc', 'update-impact.json'}
        check('the package ships without the garage updater',
              not any(os.path.basename(name) in updater_files or name.endswith('.ps1') for name in names))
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
            'res/scripts/client/battle_conquest/web/hangar/garage_layout.js',
            'res/scripts/client/battle_conquest/web/hangar/garage.css')))
        check('nothing is named after unicum.gg-mod, so the two install side by side',
              not [n for n in names if 'unicum' in n.lower()])

        game = os.path.join(workdir, 'game')
        os.makedirs(game)
        os.chdir(game)
        engine = FakeBigWorld()
        install_fake_client(engine)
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
        check('the entry point carries the released version',
              entry.__version__ == battle_conquest.VERSION == metadata.findtext('version'))
        from battle_conquest import hangar_inject
        reads, read = [], hangar_inject.read
        try:
            hangar_inject.read = lambda name: reads.append(name) or read(name)
            engine.run_pending()
            check('the released entry point does not poll garage resources after startup', not reads)
        finally:
            hangar_inject.read = read
        entry.fini()
        check('the entry point stops the mod', entry._loaded is None and battle_conquest._session is None)
        check('the released package restores the original result hook by identity',
              FakeBattleResultsService.__dict__['postResult'] is ORIGINAL_POST_RESULT)
    finally:
        os.chdir(TOOLS)
        shutil.rmtree(workdir, ignore_errors=True)
    # check() exits on the first failure.
    print('\nrelease check passed')


if __name__ == '__main__':
    main()
