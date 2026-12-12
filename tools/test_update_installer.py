"""Run the packaged PowerShell logic against offline release and game fixtures."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

import build_release


POWERSHELL = os.environ.get('BC_UPDATE_TEST_POWERSHELL') or shutil.which('pwsh') or shutil.which('powershell.exe')
SCRIPT = build_release.REPO / 'tools' / 'update_installer.ps1'
GAME = build_release.GAME_VERSION
GAME_PREFIX, GAME_REVISION = GAME.rsplit('.', 1)
OTHER_GAME = f'{GAME_PREFIX}.{int(GAME_REVISION) + 1}'
JOB = 'a' * 32
MOD = 'eu.battle-conquest_1.2.0.wotmod'
BUNDLE = 'battle-conquest-mod_1.2.0.zip'
GAMEFACE = 'net.openwg.gameface_1.2.2.wotmod'
FIXTURE = r"""
function Get-GameProcess($GameProcessId, $Root) { return Get-Process -Id $PID }
function Assert-GameClosed($Root) {}
function Wait-GameExit($Game, $Root) {
    if ((Get-FileHash -LiteralPath 'mods/%s/eu.battle-conquest_1.1.0.wotmod').Hash -ne $env:BC_OLD_HASH) {
        throw 'Package was modified before WoT exited.'
    }
    if ($env:BC_TEST_CASE -eq 'changed while waiting') {
        [IO.File]::WriteAllText((Join-Path $Root 'version.xml'), '<version>v.%s</version>')
    }
    if ($env:BC_TEST_CASE -eq 'cancelled after reload') {
        New-Item -Path 'mods/configs/battle_conquest/update/%s/cancel-install' -ItemType File | Out-Null
    }
    if ($env:BC_TEST_CASE -eq 'modified stage') {
        Set-Content -LiteralPath 'mods/configs/battle_conquest/update/%s/package.tmp' -Value 'modified'
    }
}
function Receive-File([uri]$Url, $Path, [long]$Limit) {
    $name = $Url.Segments[-1]
    if ($name -eq 'v1.2.0') { $name = 'release.json' }
    Copy-Item -LiteralPath (Join-Path 'fixtures' $name) -Destination $Path
}
Invoke-BattleConquestUpdate 123 '1.1.0' '1.2.0' '%s'
""" % (GAME, OTHER_GAME, JOB, JOB, JOB)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package(path, identity, version):
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('meta.xml', f'<root><id>{identity}</id><version>{version}</version></root>')
        if identity == 'eu.battle-conquest':
            archive.writestr('res/scripts/client/gui/mods/mod_battle_conquest.pyc', b'fixture')


class UpdaterPackagingTest(unittest.TestCase):
    def test_build_impact_is_stable_across_version_stamping_and_distinguishes_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            a = build_release.stage_package(root / 'a', '1.1.0')
            b = build_release.stage_package(root / 'b', '1.2.0')
            impact = json.loads((a / 'update-impact.json').read_text())
            self.assertEqual(impact['game_version'], GAME)
            self.assertEqual(impact, json.loads((b / 'update-impact.json').read_text()))
            (b / '_release_impact.py').unlink()
            (b / '_windows_installer.py').unlink()
            (b / 'update-impact.json').unlink()
            (b / 'fixture.py').write_text('pass')
            (b / 'fixture.js').write_text('void 0')
            changed = build_release.release_impact(b)
            self.assertNotEqual(impact['python'], changed['python'])
            self.assertNotEqual(impact['resources'], changed['resources'])
            self.assertEqual(impact['bootstrap'], changed['bootstrap'])

    def test_windows_command_fits_create_process(self):
        command = SCRIPT.read_text(encoding='ascii') + f"\nInvoke-BattleConquestUpdate 123 '1.1.0' '1.2.0' '{JOB}'\n"
        args = ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
                '-NoProfile', '-NonInteractive', '-Command', command]
        self.assertLess(len(command), 16000)
        self.assertLess(len(subprocess.list2cmdline(args)), 32767)


@unittest.skipUnless(POWERSHELL, 'PowerShell is required for installer behavior tests')
class UpdateInstallerTest(unittest.TestCase):
    def run_update(self, case):
        with tempfile.TemporaryDirectory(prefix='bc [mise à jour] ') as temporary:
            root = Path(temporary)
            (root / 'version.xml').write_text(f'<version>v.{GAME}</version>')
            active = root / 'mods' / GAME
            shared = active / 'net.openwg'
            states = root / 'mods/configs/battle_conquest'
            shared.mkdir(parents=True)
            states.mkdir(parents=True)
            existing = states / 'update' / JOB / 'existing.txt'
            if case == 'workspace already exists':
                existing.parent.mkdir(parents=True)
                existing.write_text('leave this intact')
            config = states / 'link.json'
            config.write_text('fixture that must stay unchanged')
            old = active / 'eu.battle-conquest_1.1.0.wotmod'
            package(old, 'eu.battle-conquest', '1.1.0')
            old_data = old.read_bytes()
            package(shared / GAMEFACE, 'net.openwg.gameface', '1.2.2')
            fixtures = root / 'fixtures'
            fixtures.mkdir()
            mod = fixtures / MOD
            package(mod, 'eu.battle-conquest', '1.9.0' if case == 'wrong mod version' else '1.2.0')
            bundle = fixtures / BUNDLE
            with zipfile.ZipFile(bundle, 'w') as archive:
                archive.write(mod, f'mods/{GAME}/{MOD}')
                archive.write(shared / GAMEFACE, f'mods/{GAME}/net.openwg/{GAMEFACE}')
                archive.writestr('LICENSE-openwg-gameface.txt', 'MIT Licence')
            if case == 'mismatched dependency':
                package(shared / GAMEFACE, 'net.openwg.gameface', '1.2.3')
            if case == 'duplicate':
                (active / 'renamed.wotmod').write_bytes(old_data)
            if case == 'wrong game version':
                (root / 'version.xml').write_text(f'<version>v.{OTHER_GAME}</version>')
                (root / 'mods' / OTHER_GAME).mkdir()
            receipt = fixtures / 'release-build.json'
            receipt.write_text(json.dumps({'game_version': GAME, 'files': {
                BUNDLE: '0' * 64 if case == 'bad checksum' else sha(bundle), MOD: sha(mod),
            }}))
            assets = [
                {'name': name, 'size': (fixtures / name).stat().st_size, 'state': 'uploaded',
                 'browser_download_url': 'https://github.com/Battle-Conquest/battle-conquest-mod'
                                         f'/releases/download/v1.2.0/{name}'}
                for name in (BUNDLE, receipt.name)
            ]
            (fixtures / 'release.json').write_text(json.dumps({
                'tag_name': 'v1.2.0', 'draft': False, 'prerelease': case == 'prerelease', 'assets': assets,
            }))
            result = subprocess.run(
                [POWERSHELL, '-NoProfile', '-NonInteractive', '-Command', SCRIPT.read_text() + FIXTURE],
                cwd=root, env={**os.environ, 'BC_TEST_CASE': case, 'BC_OLD_HASH': sha(old).upper()},
                capture_output=True, text=True, timeout=30,
            )
            status = states / 'update/status'
            if case == 'success':
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(status.read_text(), f'{JOB} installed 1.2.0')
                self.assertEqual(old.read_bytes(), mod.read_bytes())
                self.assertEqual((states / f'update/previous-{JOB}.wotmod.bak').read_bytes(), old_data)
                self.assertEqual(list(active.glob('*.wotmod')), [old])
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(status.is_file(), result.stdout + result.stderr)
                self.assertEqual(status.read_text(), f'{JOB} failed 1.2.0')
                self.assertEqual(old.read_bytes(), old_data)
                self.assertFalse(list((states / 'update').glob('*.wotmod.bak')))
            self.assertEqual(config.read_text(), 'fixture that must stay unchanged')
            if case == 'workspace already exists':
                self.assertEqual(existing.read_text(), 'leave this intact')
            else:
                self.assertFalse((states / 'update' / JOB).exists())
            return result.stderr

    def test_applies_only_after_close_and_keeps_a_backup(self):
        self.run_update('success')

    def test_refusals_preserve_the_installed_package(self):
        cases = {
            'prerelease': 'not a stable release',
            'bad checksum': 'ZIP checksum mismatch',
            'wrong mod version': 'does not match the reviewed release',
            'wrong game version': 'No matching build receipt',
            'mismatched dependency': 'requires manual installation',
            'duplicate': 'Cannot identify exactly one matching public mod',
            'changed while waiting': 'installation changed while waiting',
            'cancelled after reload': 'updated code could not start in WoT',
            'modified stage': 'staged package changed while waiting',
            'workspace already exists': 'update workspace already exists',
        }
        for case, message in cases.items():
            with self.subTest(case=case):
                self.assertIn(message, self.run_update(case))
