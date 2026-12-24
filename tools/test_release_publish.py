"""Offline publication, retries and protection of releases already accepted."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_release
import release_publish as publisher
import release_state as shared
import release as manual
from test_release_plan import BASE, COMMIT, ReleasePRRepository, planned, released
from test_garage_packaging import write_bundle


class GitHub:
    def __init__(self, testing=False):
        self.items = [released("v1.2.2" if testing else "v1.2.1", testing=testing)]
        self.refs = {self.items[0]["tag_name"]: BASE}
        self.records, self.writes, self.uploads = {}, [], []
        self.fail_file = None

    def __call__(self, arguments, payload=None):
        endpoint = next(arg for arg in arguments if arg.startswith("repos/"))
        if payload is None:
            if "/releases?" in endpoint:
                return copy.deepcopy(self.items)
            if "/git/ref/tags/" in endpoint:
                return {"object": {"sha": self.refs[endpoint.rsplit("/", 1)[1]]}}
            if "/git/matching-refs/tags/" in endpoint:
                prefix = endpoint.rsplit("/", 1)[1]
                return [dict(ref="refs/tags/" + tag, object={"sha": value})
                        for tag, value in self.refs.items() if tag.startswith(prefix)]
            raise AssertionError(endpoint)
        self.writes.append((arguments, copy.deepcopy(payload)))
        if endpoint.endswith("/releases"):
            item = dict(payload, id=len(self.items) + 1, assets=[])
            self.items.append(item)
            return copy.deepcopy(item)
        if "/git/refs/tags/" in endpoint:
            self.refs[endpoint.rsplit("/", 1)[1]] = payload["sha"]
        elif endpoint.endswith("/git/refs"):
            self.refs[payload["ref"].removeprefix("refs/tags/")] = payload["sha"]
        elif "/releases/" in endpoint:
            item = next(item for item in self.items if item["id"] == int(endpoint.rsplit("/", 1)[1]))
            item.update(payload)
        else:
            raise AssertionError(endpoint)
        return {}

    def upload(self, command):
        self.uploads.append(command)
        self.assert_upload(command)
        target = next(item for item in self.items if item["tag_name"] == command[3])
        if target["draft"]:
            endpoint = "repos/owner/repo/releases/%s" % target["id"]
            assert all(endpoint not in args for args, _ in self.writes)
        paths = command[4:command.index("--repo")]
        for filename in paths:
            path = Path(filename)
            if self.fail_file == path.name:
                self.fail_file = None
                raise RuntimeError("simulated interrupted upload")
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            target["assets"] = [item for item in target["assets"] if item["name"] != path.name]
            target["assets"].append(dict(name=path.name, digest="sha256:" + checksum))
            if path.name == shared.RECEIPT:
                self.records[target["tag_name"]] = json.loads(path.read_text())

    def assert_upload(self, command):
        assert command[:3] == ["gh", "release", "upload"]
        assert command[-1] == "--clobber"

    def receipt(self, repo, target):
        return self.records.get(target["tag_name"])


class ReleasePublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.files = list(write_bundle(self.root))

    def test_invalid_bundle_blocks_automatic_and_manual_publication_before_writes(self):
        self.files[0].write_bytes(b'an unchecked replacement package')
        hub = GitHub(True)
        with self.assertRaisesRegex(ValueError, 'differ'):
            self.publish(hub, True)
        self.assertFalse(hub.writes)
        self.assertFalse(hub.uploads)
        dist = self.root / 'dist'
        dist.mkdir()
        for path in self.files:
            (dist / path.name).write_bytes(path.read_bytes())
        with patch.object(manual, 'REPO', str(self.root)), patch.object(manual, 'run') as command:
            with self.assertRaisesRegex(ValueError, 'differ'):
                manual.publish('1.2.2', 'Reviewed notes')
        command.assert_not_called()

    def publish(self, hub, testing=False):
        self.publish_plan(hub, planned(testing))

    def publish_plan(self, hub, plan):
        publisher.publish("owner/repo", plan, COMMIT, "## %s\n\nReviewed notes." % plan["version"],
                          self.files, request=hub, command=hub.upload, read_receipt=hub.receipt)

    def test_prerelease_refresh_moves_only_its_tag_and_keeps_its_identity(self):
        hub = GitHub(True)
        self.publish(hub, True)
        self.assertEqual(len(hub.items), 1)
        self.assertEqual(hub.items[0]["id"], 1)
        self.assertTrue(hub.items[0]["prerelease"])
        self.assertFalse(hub.items[0]["draft"])
        self.assertEqual(hub.refs, {"v1.2.2": COMMIT})
        self.assertIn("Reviewed notes", hub.items[0]["body"])
        self.assertNotIn("prerelease", hub.writes[-1][1])
        self.assertNotIn("make_latest", hub.writes[-1][1])
        self.assertEqual(hub.uploads[-1][4], str(self.root / shared.RECEIPT))
        self.assertTrue(shared.completed(planned(True), hub.records["v1.2.2"], hub.items[0]))

    def test_default_patch_is_published_as_prerelease_without_marking_latest(self):
        hub = GitHub()
        plan = dict(planned(), automatic_version=True)
        self.publish_plan(hub, plan)
        self.assertEqual(hub.refs, {"v1.2.1": BASE, "v1.2.2": COMMIT})
        target = hub.items[-1]
        self.assertTrue(target["prerelease"])
        self.assertFalse(target["draft"])
        self.assertTrue(hub.writes[0][1]["draft"])
        for payload in (hub.writes[0][1], hub.writes[-1][1]):
            self.assertTrue(payload["prerelease"])
            self.assertEqual(payload["make_latest"], "false")
        self.assertTrue(shared.completed(plan, hub.records["v1.2.2"], target))

    def test_legacy_stable_plan_is_rejected_before_github_calls(self):
        hub = GitHub()
        with patch.object(publisher, "releases") as releases:
            with self.assertRaisesRegex(ValueError, "requires a prerelease plan"):
                self.publish_plan(hub, dict(planned(), prerelease=False))
        releases.assert_not_called()
        self.assertFalse(hub.writes)
        self.assertFalse(hub.uploads)

    def test_new_prerelease_stays_draft_until_receipt_and_resumes_without_moving_stable(self):
        hub = GitHub()
        plan = dict(planned(), version="1.4.0", prerelease=True)
        self.files = list(write_bundle(self.root, plan["version"]))
        hub.fail_file = shared.RECEIPT
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            self.publish_plan(hub, plan)
        stable, target = hub.items
        self.assertEqual(stable["tag_name"], "v1.2.1")
        self.assertTrue(target["prerelease"])
        self.assertTrue(target["draft"])
        self.assertEqual(hub.refs, {"v1.2.1": BASE, "v1.4.0": COMMIT})
        self.publish_plan(hub, plan)
        self.assertEqual(hub.items, [stable, target])
        self.assertFalse(target["draft"])
        self.assertTrue(target["prerelease"])
        self.assertEqual(hub.writes[-1][1]["make_latest"], "false")
        self.assertTrue(shared.completed(plan, hub.records["v1.4.0"], target))
        writes = len(hub.writes)
        self.publish_plan(hub, plan)
        self.assertEqual(len(hub.writes), writes)

    def test_receipt_describes_the_exact_package_uploaded(self):
        hub = GitHub()
        self.publish(hub)
        receipt = hub.records['v1.2.2']
        self.assertEqual(receipt['files'], {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                            for path in self.files})

    def test_manual_draft_also_carries_a_release_receipt(self):
        dist = self.root / 'dist'
        dist.mkdir()
        for path in self.files:
            (dist / path.name).write_bytes(path.read_bytes())
        with patch.object(manual, 'REPO', str(self.root)), patch.object(manual, 'run') as command:
            manual.publish('1.2.2', 'Reviewed notes')
        receipt_path = dist / shared.RECEIPT
        self.assertIn(str(receipt_path), command.call_args.args[0])
        receipt = json.loads(receipt_path.read_text())
        self.assertEqual(receipt['game_version'], build_release.GAME_VERSION)
        self.assertEqual(receipt['files'][self.files[1].name], hashlib.sha256(self.files[1].read_bytes()).hexdigest())

    def test_completed_plan_is_idempotent_for_new_and_refreshed_prereleases(self):
        for testing in (False, True):
            with self.subTest(testing=testing):
                hub = GitHub(testing)
                self.publish(hub, testing)
                before = (len(hub.writes), len(hub.uploads), len(hub.items))
                self.publish(hub, testing)
                self.assertEqual((len(hub.writes), len(hub.uploads), len(hub.items)), before)

    def test_completed_receipt_cannot_hide_a_subsequent_tag_move(self):
        for testing in (False, True):
            with self.subTest(testing=testing):
                hub = GitHub(testing)
                self.publish(hub, testing)
                before = (len(hub.writes), len(hub.uploads))
                hub.refs["v1.2.2"] = "d" * 40
                with self.assertRaisesRegex(ValueError, "receipt.*tag"):
                    self.publish(hub, testing)
                self.assertEqual((len(hub.writes), len(hub.uploads)), before)

    def test_interrupted_upload_resumes_same_prerelease_without_publishing_a_partial_draft(self):
        for testing in (False, True):
            with self.subTest(testing=testing):
                hub = GitHub(testing)
                hub.fail_file = self.files[-1].name
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    self.publish(hub, testing)
                self.assertNotIn("v1.2.2", hub.records)
                if not testing:
                    self.assertTrue(hub.items[-1]["draft"])
                count = len(hub.items)
                self.publish(hub, testing)
                self.assertEqual(len(hub.items), count)
                self.assertIn("v1.2.2", hub.records)
                self.assertFalse(hub.items[-1]["draft"])

    def test_receipt_upload_failure_also_resumes_without_creating_another_version(self):
        hub = GitHub(True)
        hub.fail_file = shared.RECEIPT
        with self.assertRaises(RuntimeError):
            self.publish(hub, True)
        self.assertFalse(hub.records)
        self.publish(hub, True)
        self.assertEqual(len(hub.items), 1)
        self.assertTrue(hub.items[0]["prerelease"])

    def test_promotion_during_review_is_never_reversed(self):
        hub = GitHub(True)
        hub.items[0]["prerelease"] = False
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.publish(hub, True)
        self.assertFalse(hub.writes)
        self.assertFalse(hub.uploads)

    def test_other_prerelease_started_during_review_blocks_new_publication(self):
        hub = GitHub()
        hub.items.append(released("v1.3.0", testing=True, identity=2))
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.publish(hub)
        self.assertFalse(hub.writes)

    def test_moved_baseline_or_unrelated_draft_cannot_be_overwritten(self):
        hub = GitHub(True)
        hub.refs["v1.2.2"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "tag moved"):
            self.publish(hub, True)
        self.assertFalse(hub.writes)
        hub = GitHub()
        hub.items.append(released("v1.2.2", draft=True, identity=2))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.publish(hub)
        self.assertFalse(hub.writes)

    def test_existing_stable_release_is_never_replaced(self):
        hub = GitHub()
        hub.items.append(released("v1.2.2", identity=2))
        with self.assertRaises(ValueError):
            self.publish(hub)
        self.assertFalse(hub.writes)
        self.assertFalse(hub.uploads)

    def test_new_tag_pointing_to_another_commit_is_never_moved(self):
        hub = GitHub()
        hub.refs["v1.2.2"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "another build"):
            self.publish(hub)
        self.assertEqual(hub.refs["v1.2.2"], "d" * 40)
        self.assertFalse(hub.uploads)
        self.assertFalse(hub.writes)
        self.assertEqual(len(hub.items), 1)

    def test_build_failure_never_enters_publication(self):
        (self.root / ".github").mkdir()
        (self.root / shared.PLAN).write_text(json.dumps(planned()))
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.2\n\nNotes.\n")
        with patch.object(publisher, "REPO", self.root), \
                patch.object(publisher, "validate_checkout", return_value=COMMIT), \
                patch.object(publisher, "state", return_value=(None, False)), \
                patch.object(publisher, "build", side_effect=RuntimeError("failed check")), \
                patch.object(publisher, "publish") as publish, \
                patch("sys.argv", ["release_publish.py", "--python27", "/fake/python"]):
            with self.assertRaisesRegex(RuntimeError, "failed check"):
                publisher.main()
        publish.assert_not_called()

    def test_success_and_completed_retry_schedule_changes_queued_during_publication(self):
        (self.root / ".github").mkdir()
        (self.root / shared.PLAN).write_text(json.dumps(planned()))
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.2\n\nNotes.\n")
        for already_done in (False, True):
            with self.subTest(already_done=already_done), \
                    patch.object(publisher, "REPO", self.root), \
                    patch.object(publisher, "validate_checkout", return_value=COMMIT), \
                    patch.object(publisher, "state", return_value=(None, already_done)), \
                    patch.object(publisher, "build"), \
                    patch.object(publisher, "publish"), \
                    patch.object(publisher, "run") as command, \
                    patch("sys.argv", ["release_publish.py", "--python27", "/fake/python"]):
                publisher.main()
                command.assert_called_once_with(["gh", "workflow", "run", "release-pr.yml", "--repo",
                                                 shared.REPOSITORY, "--ref", "main"])

    def test_checkout_must_be_clean_merged_and_contain_only_reviewed_metadata(self):
        calls = []

        def git(arguments):
            calls.append(arguments)
            if arguments[1] == "rev-parse":
                return COMMIT
            if arguments[1] == "diff":
                return shared.PLAN + "\nCHANGELOG.md"
            return ""

        self.assertEqual(publisher.validate_checkout(planned(), git), COMMIT)
        self.assertIn(["git", "merge-base", "--is-ancestor", COMMIT, "origin/main"], calls)

        def stale(arguments):
            return git(arguments) + "\nsrc/battle_conquest/config.py" if arguments[1] == "diff" else git(arguments)

        with self.assertRaisesRegex(ValueError, "stale"):
            publisher.validate_checkout(planned(), stale)


class GitReleasePublicationTests(ReleasePRRepository, unittest.TestCase):
    def test_checkout_accepts_the_merged_plan_and_rejects_later_documentation(self):
        self.commit("fix(#1): mod change")
        source = self.git(["git", "rev-parse", "HEAD"])
        self.git(["git", "push", "origin", "main"])
        self.git(["git", "switch", "--detach", source])
        self.propose_main([released()])
        plan = json.loads((self.repo / shared.PLAN).read_text())
        with self.assertRaises(RuntimeError):
            publisher.validate_checkout(plan, self.git)
        self.git(["git", "push", "origin", "HEAD:main"])
        self.assertEqual(publisher.validate_checkout(plan, self.git), self.git(["git", "rev-parse", "HEAD"]))
        self.commit("docs: update the readme after review", {"README.md": "Unreviewed documentation."})
        self.git(["git", "push", "origin", "HEAD:main"])
        with self.assertRaisesRegex(ValueError, "stale"):
            publisher.validate_checkout(plan, self.git)


if __name__ == "__main__":
    unittest.main()
