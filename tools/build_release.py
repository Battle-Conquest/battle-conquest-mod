"""Build the released mod: what a player unzips into the game, with nothing else to install.

    python tools/build_release.py --version 1.0.0

Writes dist/eu.battle-conquest_<version>.wotmod, and
dist/battle-conquest-mod_<version>.zip laid out as the game folder, which is
what is published:

  mods/<game version>/eu.battle-conquest_<version>.wotmod
  mods/<game version>/net.openwg/net.openwg.gameface_1.2.2.wotmod
  LICENSE-openwg-gameface.txt

modsSettingsApi and modsListApi, which the settings page uses when they are
installed, are not shipped: they are other authors' work, and the garage's
notice (src/battle_conquest/notices.py) links the game without them.

The .wotmod holds:

  res/scripts/client/gui/mods/mod_battle_conquest.pyc   the entry point (dev/mod_battle_conquest.py.in)
  res/scripts/client/battle_conquest/...                the package, compiled with the
                                                        client's Python 2.7
  res/...                                               res/ as it is: the menu icon

Stored, never deflated: the client rejected deflated members in 2.3.1.3.

Runs on Python 3; compiling needs the client's Python 2.7 (--python27).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from install_dev import PYTHON27_CANDIDATES, RES
from bundle_check import check_bundle
from release_state import PLAN, game_number

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / 'src' / 'battle_conquest'
ENTRY = REPO / 'dev' / 'mod_battle_conquest.py.in'
DIST = REPO / 'dist'

MOD_ID = 'eu.battle-conquest'
ARCHIVE = 'battle-conquest-mod'
GAMEFACE = REPO / 'vendor' / 'openwg'

# Older plans predate the WoT target. Keep their original folder without
# rewriting the merged plan, whose digest identifies the published build.
def game_version(root):
    plan = json.loads((root / PLAN).read_text(encoding='utf-8'))
    version = plan.get('game_version', '2.4.2.1')
    game_number(version)
    return version


GAME_VERSION = game_version(REPO)
NAME = 'Battle-Conquest'
DESCRIPTION = 'Sends your battles to Battle-Conquest, for the tournaments and quests that score them.'

# Never shipped: a developer's own settings, compiled leftovers.
EXCLUDED = {'local_settings.py'}

VERSION = re.compile(r'^\d+\.\d+\.\d+$')
IMPACT_MEMBER = 'res/scripts/client/battle_conquest/update-impact.json'
INSTALLER = REPO / 'tools' / 'update_installer.ps1'


def python27(given: str | None) -> list[str]:
    candidates = [Path(given)] if given else PYTHON27_CANDIDATES
    for candidate in candidates:
        if candidate.is_file():
            return [str(candidate)]
    raise SystemExit('Python 2.7 not found; pass --python27')


def stage_package(stage: Path, version: str, *, include_updater: bool = True) -> Path:
    """The package's sources in a scratch tree, with the release's version in it."""
    package = stage / 'battle_conquest'
    shutil.copytree(SRC, package, ignore=shutil.ignore_patterns('*.pyc', '*.pyo', '__pycache__', *EXCLUDED))
    if include_updater:
        impact = release_impact(package)
        (package / '_release_impact.py').write_text('IMPACT = %r\n' % impact, encoding='ascii')
        (package / 'update-impact.json').write_text(json.dumps(impact, sort_keys=True), encoding='ascii')
        script = INSTALLER.read_text(encoding='ascii')
        (package / '_windows_installer.py').write_text('SCRIPT = %r\n' % script, encoding='ascii')
    init = package / '__init__.py'
    text = init.read_text(encoding='utf-8')
    text, count = re.subn(r"^VERSION = '[^']*'$", f"VERSION = '{version}'", text, flags=re.M)
    if count != 1:
        raise SystemExit('VERSION not found in src/battle_conquest/__init__.py')
    init.write_text(text, encoding='utf-8')
    entry = stage / 'mod_battle_conquest.py'
    shutil.copy2(ENTRY, entry)
    text, count = re.subn(r"^__version__ = '[^']*'$", f"__version__ = '{version}'",
                          entry.read_text(encoding='utf-8'), flags=re.M)
    if count != 1:
        raise SystemExit('__version__ not found in dev/mod_battle_conquest.py.in')
    entry.write_text(text, encoding='utf-8')
    return package


def fingerprint(files: list[tuple[Path, str]]) -> str:
    digest = hashlib.sha256()
    for path, name in sorted(files, key=lambda member: member[1]):
        digest.update(name.encode('utf-8') + b'\0')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def resources(package: Path) -> list[tuple[Path, str]]:
    package_files = [(path, 'res/scripts/client/battle_conquest/' + path.relative_to(package).as_posix())
                     for path in package.rglob('*') if path.is_file() and path.suffix not in ('.py', '.pyc')]
    game_files = [(path, 'res/' + path.relative_to(RES).as_posix()) for path in RES.rglob('*') if path.is_file()]
    return sorted(package_files + game_files, key=lambda member: member[1])


def release_impact(package: Path) -> dict:
    return dict(schema=1, game_version=GAME_VERSION,
                bootstrap=fingerprint([(ENTRY, 'loader'), (INSTALLER, 'installer')]),
                resources=fingerprint(resources(package)),
                openwg=fingerprint([(path, path.name) for path in GAMEFACE.glob('*.wotmod')]),
                python=fingerprint([(path, path.relative_to(package).as_posix()) for path in package.rglob('*.py')]))


def release_receipt(package: Path, bundle: Path, game_version: str) -> dict:
    record = dict(game_version=game_version,
                  files={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (package, bundle)})
    with zipfile.ZipFile(package) as archive:
        if IMPACT_MEMBER in archive.namelist():
            record['impact'] = json.loads(archive.read(IMPACT_MEMBER))
    return record


def compile_all(py27: list[str], stage: Path) -> None:
    """Every .py to .pyc with the client's Python, so the magic matches; the sources are not shipped."""
    result = subprocess.run(
        py27 + ['-c',
                'import compileall, sys; sys.exit(0 if compileall.compile_dir(sys.argv[1], quiet=1, force=1) '
                'else 1)', str(stage)],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f'compiling failed:\n{result.stdout}\n{result.stderr}')


def members(stage: Path) -> list[tuple[Path, str]]:
    """(file on disk, path inside the .wotmod), in a stable order."""
    out: list[tuple[Path, str]] = []
    out.append((stage / 'mod_battle_conquest.pyc', 'res/scripts/client/gui/mods/mod_battle_conquest.pyc'))
    package = stage / 'battle_conquest'
    for path in sorted(package.rglob('*.pyc')):
        out.append((path, 'res/scripts/client/battle_conquest/' + path.relative_to(package).as_posix()))
    return out + resources(package)


def meta(version: str) -> str:
    return ('<root>\n'
            f'    <id>{MOD_ID}</id>\n'
            f'    <version>{version}</version>\n'
            f'    <name>{NAME}</name>\n'
            f'    <description>{DESCRIPTION}</description>\n'
            '</root>\n')


def main() -> None:
    parser = argparse.ArgumentParser(description='Build the released Battle-Conquest .wotmod.')
    parser.add_argument('--version', required=True, help='x.y.z')
    parser.add_argument('--python27', help='path to Python 2.7 (the client\'s version)')
    args = parser.parse_args()
    if not VERSION.match(args.version):
        raise SystemExit('--version must be x.y.z')

    py27 = python27(args.python27)
    DIST.mkdir(exist_ok=True)
    target = DIST / f'{MOD_ID}_{args.version}.wotmod'
    with tempfile.TemporaryDirectory() as scratch:
        stage = Path(scratch)
        stage_package(stage, args.version)
        compile_all(py27, stage)
        files = members(stage)
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as archive:
            archive.writestr('meta.xml', meta(args.version))
            for path, inside in files:
                archive.write(path, inside)
    size = target.stat().st_size
    print(f'wrote {target} ({len(files)} files, {size / 1024:.0f} KB)')
    bundle(target, args.version)


def bundle(package: Path, version: str) -> None:
    """The zip a player unzips into the game folder, laid out as that folder."""
    target = DIST / f'{ARCHIVE}_{version}.zip'
    dependencies = sorted(GAMEFACE.glob('net.openwg.gameface_*.wotmod'))
    if len(dependencies) != 1:
        raise SystemExit('expected exactly one pinned openwg_gameface package')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.write(package, f'mods/{GAME_VERSION}/{package.name}')
        archive.write(dependencies[0], f'mods/{GAME_VERSION}/net.openwg/{dependencies[0].name}')
        archive.write(GAMEFACE / 'LICENSE-gameface', 'LICENSE-openwg-gameface.txt')
    checksum = check_bundle(target, package, GAME_VERSION)
    print(f'wrote {target} ({target.stat().st_size / 1024:.0f} KB)')
    print(f'complete installation verified; WGMods submission ZIP SHA-256: {checksum}')


if __name__ == '__main__':
    main()
