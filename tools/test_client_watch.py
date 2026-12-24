"""Offline WoT comparison, release decisions and packaging inputs."""
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch
import zipfile

import build_release
import client_watch as watch
import release_pr as proposer
import release_publish as publisher
import release_state as shared
from test_release_plan import ReleasePRRepository, planned, released


def mirror(version):
    return f"<root><Paths><Path>./mods/{version}</Path></Paths></root>".encode()


def hub(*versions):
    data = json.dumps({"gameVersions": [{"version": value} for value in versions]})
    return data.replace('"', r"\u0022").encode()


def archive(*paths):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for path in paths:
            bundle.writestr(path, b"fixture")
    return buffer.getvalue()


class ClientWatchTests(unittest.TestCase):
    def setUp(self):
        self.responses = {watch.MIRROR: mirror("2.4.1.10"), watch.HUB: hub("2.4.1.10", "2.4.1.9")}
        self.latest = released("v1.2.1")
        self.testing = released("v1.2.2", testing=True, identity=2)
        self.url = self.ship(self.latest, "2.4.1.9")

    def ship(self, item, game):
        tag = item["tag_name"]
        name = f"battle-conquest-mod_{tag[1:]}.zip"
        item["assets"] = [dict(name=name)]
        url = f"https://github.com/o/r/releases/download/{tag}/{name}"
        self.responses[url] = archive(f"mods/{game}/eu.battle-conquest_{tag[1:]}.wotmod",
                                      f"mods/{game}/net.openwg/net.openwg.gameface_1.2.2.wotmod",
                                      "LICENSE-openwg-gameface.txt")
        return url

    def fetch(self, url):
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        return response

    def compare(self, current="2.4.1.9", baseline=None):
        request = Mock(return_value=self.latest)
        target = watch.newer_target("o/r", baseline or self.latest, current, request, self.fetch)
        request.assert_called_once_with(["repos/o/r/releases/latest"])
        return target

    def test_numeric_comparison_uses_latest_zip_including_openwg(self):
        self.assertEqual(self.compare(), "2.4.1.10")
        for version in ("2.4.1.10", "2.4.2.0"):
            self.ship(self.latest, version)
            self.assertIsNone(self.compare())

    def test_active_build_and_open_proposal_prevent_repeated_refreshes(self):
        self.ship(self.testing, "2.4.1.9")
        self.assertEqual(self.compare(baseline=self.testing), "2.4.1.10")
        self.ship(self.testing, "2.4.1.10")
        self.assertIsNone(self.compare(baseline=self.testing))
        self.assertIsNone(self.compare(current="2.4.1.10"))
        self.assertIsNone(self.compare(current="2.4.2.0"))

    def test_one_unavailable_source_still_works(self):
        for source in (watch.MIRROR, watch.HUB):
            for fault in (TimeoutError(), IncompleteRead(b"partial"), b"broken"):
                with self.subTest(source=source, fault=fault), patch.dict(self.responses, {source: fault}):
                    self.assertEqual(self.compare(), "2.4.1.10")

    def test_disagreement_and_no_valid_source_block_a_proposal(self):
        self.responses[watch.HUB] = hub("2.4.1.11")
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.compare()
        self.responses.update({watch.MIRROR: mirror("2.4.1"), watch.HUB: hub()})
        with self.assertRaisesRegex(ValueError, "neither"):
            self.compare()

    def test_only_mod_folders_and_released_game_versions_are_read(self):
        paths = b"<root><Paths><Path>./res_mods/9.9.9.9</Path><Path>./mods/2.4.1.1</Path></Paths></root>"
        self.assertEqual(watch.parse_mirror(paths), "2.4.1.1")
        with self.assertRaises(ValueError):
            watch.parse_mirror(paths.replace(b"res_mods", b"mods"))
        data = b'{"unreleasedGameVersions":[{"version":"9.9.9.9"}],"gameVersions":[{"version":"2.4.1.1"}]}'
        self.assertEqual(watch.parse_hub(data), "2.4.1.1")

    def test_bad_zip_ambiguous_path_and_digest_mismatch_block_proposals(self):
        package = "eu.battle-conquest_1.2.1.wotmod"
        for payload in (b"bad zip", archive(), archive(f"mods/../{package}"),
                        archive(f"mods/2.4.1.1/{package}", "mods/2.4.1.1/eu.battle-conquest_1.2.0.wotmod"),
                        archive(f"mods/2.4.1.1/{package}", f"mods/2.4.1.2/{package}")):
            with patch.dict(self.responses, {self.url: payload}), self.assertRaises((ValueError, zipfile.BadZipFile)):
                self.compare()
        self.latest["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.compare()
        self.latest["assets"] *= 2
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.compare()


class WoTProposalTests(unittest.TestCase):
    def setUp(self):
        prefix, patch_number = build_release.GAME_VERSION.rsplit(".", 1)
        self.target = f"{prefix}.{int(patch_number) + 1}"

    def test_schedule_waits_for_publication_then_passes_the_detected_folder_to_the_pr(self):
        items = [released(), released("v1.2.2", testing=True, identity=2)]
        with patch.object(proposer, "releases", return_value=items), \
                patch.object(proposer, "pending", side_effect=[True, False]), \
                patch.object(proposer, "open_plan", return_value=None), \
                patch.object(proposer, "newer_target", return_value=self.target) as check, \
                patch.object(proposer, "proposal", return_value=planned(True)) as proposal, \
                patch.object(proposer, "sync") as sync, \
                patch("sys.argv", ["release_pr.py", "--check-wot", "--dry-run"]):
            proposer.main()
            check.assert_not_called()
            proposer.main()
            check.assert_called_once_with(shared.REPOSITORY, items[1], build_release.GAME_VERSION)
            proposal.assert_called_once_with(items, prerelease_version=None, game_version=self.target,
                                             replacing_pending=False)
            sync.assert_not_called()

    def test_wot_only_change_proposes_patch_or_refresh_even_without_git_diff(self):
        def git(command):
            return "a" * 40 if command[1] in ("rev-parse", "merge-base") else ""

        for testing in (False, True):
            with self.subTest(testing=testing):
                items = [released()]
                if testing:
                    items.append(released("v1.2.2", testing=True, identity=2))
                plan = proposer.proposal(items, git, game_version=self.target)
                self.assertEqual(plan["version"], "1.2.2")
                self.assertTrue(plan["prerelease"])
                self.assertEqual(shared.refreshes_prerelease(plan), testing)
                self.assertEqual(plan["game_version"], self.target)
                self.assertIn(f"mods/{self.target}/", proposer.body(plan))
                self.assertIn(f"mods/{self.target}/", proposer.changelog("# Changelog", plan, []))

    def test_repeated_check_skips_writes_and_push_preserves_both_version_choices(self):
        previous = dict(planned(), version="1.4.0", game_version=self.target)
        with patch.object(proposer, "releases", return_value=[released()]), \
                patch.object(proposer, "pending", return_value=False), \
                patch.object(proposer, "open_plan", return_value=previous), \
                patch.object(proposer, "newer_target", return_value=None) as check, \
                patch.object(proposer, "proposal", return_value=None) as proposal, \
                patch.object(proposer, "sync") as sync:
            with patch("sys.argv", ["release_pr.py", "--check-wot"]):
                proposer.main()
            check.assert_called_once_with(shared.REPOSITORY, released(), self.target)
            proposal.assert_not_called()
            with patch("sys.argv", ["release_pr.py"]):
                proposer.main()
            proposal.assert_called_once_with([released()], prerelease_version="1.4.0", game_version=self.target,
                                             replacing_pending=False)
            check.assert_called_once()
            sync.assert_not_called()

    def test_build_uses_reviewed_target_and_preserves_legacy_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / shared.PLAN
            path.parent.mkdir()
            path.write_text(json.dumps(planned()))
            self.assertEqual(build_release.game_version(root), "2.4.2.1")
            plan = dict(planned(), game_version=self.target)
            path.write_text(json.dumps(plan))
            self.assertEqual(build_release.game_version(root), self.target)
            self.assertNotEqual(shared.digest(plan), shared.digest(planned()))
            for value in ("2.4.1", "2.4.1.0/..", "2.4.1.0\n", None):
                invalid = dict(plan, game_version=value)
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    shared.validate(invalid)
                with self.assertRaises(ValueError):
                    build_release.game_version(root)


class GitWoTProposalTests(ReleasePRRepository, unittest.TestCase):
    def test_replace_stale_wot_only_plan_keeps_its_unpublished_target(self):
        published_version = build_release.GAME_VERSION
        prefix, patch_number = published_version.rsplit(".", 1)
        target = f"{prefix}.{int(patch_number) + 1}"
        stable, old = self.merge_stale_plan(target)
        source = self.git(["git", "rev-parse", "HEAD"])

        with patch.object(proposer, "GAME_VERSION", target), \
                patch.object(proposer, "fetch", return_value=self.stable_bundle(published_version)) as fetch:
            self.propose_main([stable], is_pending=True)
            fetch.assert_not_called()
            self.assertEqual(self.writes, [])
            self.propose_main([stable], None, "--replace-pending", is_pending=True)
        fetch.assert_called_once_with(f"https://github.com/{shared.REPOSITORY}/releases/download/"
                                      "v1.2.2/battle-conquest-mod_1.2.2.zip")
        self.assertEqual(json.loads((self.repo / shared.PLAN).read_text()), dict(old, source=source))
        self.assertEqual(len(self.writes), 1)
        self.assertIn("POST", self.writes[0][0])

    def test_replace_stale_plan_without_shipped_changes_or_a_new_target_skips_build(self):
        version = build_release.GAME_VERSION
        stable, old = self.merge_stale_plan(version)

        with patch.object(proposer, "fetch", side_effect=[b"broken", self.stable_bundle(version)]):
            with self.assertRaises(zipfile.BadZipFile):
                self.propose_main([stable], None, "--replace-pending", is_pending=True)
            self.propose_main([stable], None, "--replace-pending", is_pending=True)
        self.assertEqual(json.loads((self.repo / shared.PLAN).read_text()), old)
        self.assertEqual(self.writes, [])
        self.assertEqual(self.git(["git", "ls-remote", "origin", "refs/heads/release/next"]), "")

    def stable_bundle(self, version):
        return archive(f"mods/{version}/eu.battle-conquest_1.2.2.wotmod",
                       f"mods/{version}/net.openwg/net.openwg.gameface_1.2.2.wotmod",
                       "LICENSE-openwg-gameface.txt")

    def merge_stale_plan(self, target):
        stable = released("v1.2.2", identity=2)
        stable["assets"] = [dict(name="battle-conquest-mod_1.2.2.zip")]
        base = self.git(["git", "rev-parse", "HEAD"])
        self.git(["git", "tag", "v1.2.2"])
        old = dict(version="1.2.3", prerelease=True, source=base, base_tag=stable["tag_name"],
                   base_ref=base, release_id=stable["id"], game_version=target, automatic_version=True)
        self.commit("docs: change main after the proposal", {"README.md": "More details."})
        self.commit("chore: merge the stale plan", {shared.PLAN: json.dumps(old)})
        self.git(["git", "push", "origin", "main"])
        with self.assertRaisesRegex(ValueError, "stale"):
            publisher.validate_checkout(old, self.git)
        self.git(["git", "switch", "--detach", "main"])
        return stable, old

    def test_wot_only_patch_ignores_docs_and_survives_the_next_push(self):
        self.check_wot_with_ignored_changes([released()])

    def test_wot_only_refresh_ignores_docs_and_keeps_prerelease_identity(self):
        self.git(["git", "tag", "v1.2.2"])
        self.check_wot_with_ignored_changes([released(), released("v1.2.2", testing=True, identity=2)])

    def check_wot_with_ignored_changes(self, items):
        prefix, patch_number = build_release.GAME_VERSION.rsplit(".", 1)
        target = f"{prefix}.{int(patch_number) + 1}"
        baseline = items[-1]
        self.commit("docs: finalize the release notes", {"CHANGELOG.md": "# Changelog\n\nFinal notes."})
        self.assertIsNone(proposer.proposal(items, self.git))
        self.git(["git", "push", "origin", "main"])
        self.git(["git", "switch", "--detach", "main"])

        with patch.object(proposer, "newer_target", side_effect=[target, None]) as newer_target:
            self.propose_main(items, None, "--check-wot")
            previous = json.loads((self.repo / shared.PLAN).read_text())
            self.assertEqual(previous["game_version"], target)
            self.assertEqual(previous["version"], "1.2.2")
            self.assertEqual(previous["release_id"], baseline["id"])
            self.assertEqual(shared.refreshes_prerelease(previous), baseline["prerelease"])
            self.assertEqual(len(self.writes), 1)
            self.assertIn("POST", self.writes[0][0])

            self.git(["git", "switch", "--detach", "main"])
            commands = self.propose_main(items, previous, "--check-wot")
            self.assertEqual(commands, [])
            self.assertEqual(len(self.writes), 1)

            self.git(["git", "switch", "main"])
            self.commit("docs: update the readme", {"README.md": "Documentation."})
            source = self.git(["git", "rev-parse", "HEAD"])
            self.git(["git", "push", "origin", "main"])
            self.git(["git", "switch", "--detach", source])
            self.propose_main(items, previous)
            self.assertEqual(json.loads((self.repo / shared.PLAN).read_text()), dict(previous, source=source))
            self.assertEqual(len(self.prs), 1)
            self.assertEqual(len(self.writes), 2)
            self.assertIn("PATCH", self.writes[1][0])
        self.assertEqual(newer_target.call_args_list, [
            call(shared.REPOSITORY, baseline, build_release.GAME_VERSION),
            call(shared.REPOSITORY, baseline, target),
        ])
