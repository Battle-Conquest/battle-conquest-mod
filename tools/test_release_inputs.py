"""Git regressions for deciding which changes need a new build."""
import unittest

import release_pr as proposer
from test_release_plan import ReleasePRRepository, planned, released


IGNORED = (
    "CHANGELOG.md",
    ".github/release-plan.json",
    "README.md",
    "docs/contributing.md",
    "AGENTS.md",
    "dev/mod_battle_conquest_dev.py.in",
    "tester/catalog.py",
    "src/battle_conquest/local_settings.py",
    "src/battle_conquest/runtime/local_settings.py",
    "src/battle_conquest/feature.pyc",
    "src/battle_conquest/runtime/feature.pyo",
    "src/battle_conquest/runtime/__pycache__/data.json",
    "vendor/openwg/README.md",
    "vendor/openwg/another-mod.wotmod",
    "vendor/openwg/archive/net.openwg.gameface_1.2.0.wotmod",
    ".github/workflows/release.yml",
    "tools/test_release_plan.py",
    "tools/test_garage.mjs",
    "tools/test_install.ps1",
    "tools/fixtures/garage.json",
    "tools/checks/garage.py",
    "tools/selftest.py",
    "tools/release_pr.py",
)


class ReleaseInputTests(ReleasePRRepository, unittest.TestCase):
    def test_ignored_paths_individually_do_not_propose_a_build(self):
        for path in IGNORED:
            with self.subTest(path=path):
                self.git(["git", "switch", "--detach", "v1.2.1"])
                self.commit("chore: change an ignored file", {path: "changed"})
                self.assertIsNone(proposer.proposal([released()], self.git))

    def test_finalizing_notes_or_combining_ignored_changes_leaves_release_pr_alone(self):
        self.git(["git", "tag", "-a", "v1.2.2", "-m", "Published test build"])
        self.commit("docs: finalize release notes", {"CHANGELOG.md": "# Changelog\n\nFinal notes.\n"})
        testing = released("v1.2.2", testing=True, identity=2)
        previous = dict(planned(True), game_version=proposer.GAME_VERSION)
        self.prs.append(dict(number=9, body=proposer.body(previous)))
        original_pr = self.prs[0].copy()

        for files in ({}, dict.fromkeys(IGNORED, "changed")):
            if files:
                self.commit("chore: update docs, tooling and fixtures", files)
            self.git(["git", "push", "origin", "main"])
            before = self.git(["git", "rev-parse", "HEAD"])
            for items in ([released()], [released(), testing]):
                with self.subTest(combined=bool(files), active=items[-1]["prerelease"]):
                    commands = self.propose_main(items, previous)
                    self.assertTrue(all(action in {"rev-parse", "merge-base", "log", "diff"}
                                        for _, action in commands))
                    self.assertEqual(self.git(["git", "rev-parse", "HEAD"]), before)
                    self.assertEqual(self.git(["git", "status", "--porcelain"]), "")
                    self.assertEqual(self.git(["git", "ls-remote", "origin", "refs/heads/release/next"]), "")
                    self.assertEqual(self.writes, [])
                    self.assertEqual(self.prs, [original_pr])

    def test_each_packaged_input_proposes_a_build_even_with_a_docs_subject(self):
        for path in ("src/battle_conquest/feature.py", "src/battle_conquest/translations_fr.py",
                     "src/battle_conquest/web/hangar/garage.js", "src/battle_conquest/web/hangar/garage.css",
                     "res/gui/maps/asset.dds", "dev/mod_battle_conquest.py.in",
                     "vendor/openwg/net.openwg.gameface_1.2.2.wotmod", "vendor/openwg/LICENSE-gameface"):
            with self.subTest(path=path):
                self.git(["git", "switch", "--detach", "v1.2.1"])
                self.commit("docs: adjust a packaged file", {path: "changed"})
                plan = proposer.proposal([released()], self.git)
                self.assertEqual(plan["source"], self.git(["git", "rev-parse", "HEAD"]))

    def test_rename_into_or_out_of_package_and_removal_are_packaged_changes(self):
        public = "src/battle_conquest/feature.py"
        private = "src/battle_conquest/runtime/local_settings.py"
        self.commit("chore: add files for the comparison", {public: "shipped", private: "excluded"})
        self.git(["git", "tag", "v1.2.2"])
        items = [released("v1.2.2")]
        for before, after in ((public, "src/battle_conquest/local_settings.py"),
                              (private, "src/battle_conquest/runtime/feature.py"), (public, None)):
            with self.subTest(before=before, after=after):
                self.git(["git", "switch", "--detach", "v1.2.2"])
                if after:
                    self.git(["git", "mv", before, after])
                else:
                    self.git(["git", "rm", "--", before])
                self.commit("chore: move or remove an input", {})
                self.assertIsNotNone(proposer.proposal(items, self.git))

    def test_fully_reverted_packaged_change_leaves_only_ignored_changes(self):
        self.commit("fix: change packaged code")
        self.git(["git", "revert", "--no-edit", "HEAD"])
        self.commit("docs: update the readme", {"README.md": "Documentation."})
        self.assertIsNone(proposer.proposal([released()], self.git))

    def test_manual_tag_on_squashed_notes_branch_can_be_refreshed(self):
        base = self.git(["git", "rev-parse", "HEAD"])
        self.git(["git", "switch", "--detach", base])
        (self.repo / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.2\n\nTesting notes.\n")
        self.commit("release proposal", {})
        self.git(["git", "tag", "v1.2.2"])
        self.git(["git", "switch", "main"])
        self.commit("fix(#3): a later source fix")
        plan = proposer.proposal([released("v1.2.2", testing=True)], self.git)
        self.assertEqual((plan["version"], plan["prerelease"]), ("1.2.2", True))

    def test_manual_tag_with_code_not_on_main_cannot_lose_that_code(self):
        base = self.git(["git", "rev-parse", "HEAD"])
        self.git(["git", "switch", "--detach", base])
        self.commit("feat(#3): unmerged feature")
        self.git(["git", "tag", "v1.2.2"])
        self.git(["git", "switch", "main"])
        self.commit("fix(#4): unrelated main fix")
        with self.assertRaisesRegex(ValueError, "source changes into main"):
            proposer.proposal([released("v1.2.2", testing=True)], self.git)

    def test_squashed_release_source_commits_already_on_main_do_not_block_refresh(self):
        self.git(["git", "switch", "-c", "manual-release"])
        self.commit("feat(#3): first source change")
        self.commit("fix(#4): second source change")
        self.git(["git", "tag", "v1.2.2"])
        self.git(["git", "switch", "main"])
        self.git(["git", "merge", "--squash", "manual-release"])
        self.git(["git", "commit", "-m", "feat(#3): integrate both source changes"])
        self.commit("fix(#5): later mod fix")
        plan = proposer.proposal([released("v1.2.2", testing=True)], self.git)
        self.assertEqual((plan["version"], plan["prerelease"]), ("1.2.2", True))
