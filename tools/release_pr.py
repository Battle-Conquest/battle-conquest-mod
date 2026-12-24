"""Keep one release PR open for changes on main; merging stays manual."""
import argparse
import base64
import json
import os

from build_release import GAME_VERSION, release_input_paths
from client_watch import fetch, newer_target, shipped_version
from release import SUBJECT, TOLD
from release_state import (BRANCH, PLAN, REPO, REPOSITORY, api, choose, game_number, notes,
                           pending, refreshes_prerelease, releases, requested_version, run, validate)


START = "<!-- mod-release:start -->"
END = "<!-- mod-release:end -->"


def proposal(published, git=run, prerelease_version=None, game_version=GAME_VERSION, replacing_pending=False):
    baseline, version = choose(published, prerelease_version)
    source = git(["git", "rev-parse", "HEAD"])
    base = git(["git", "rev-parse", baseline["tag_name"] + "^{commit}"])
    common = git(["git", "merge-base", base, source])
    # Older manual releases were tagged on a release branch, then squash
    # merged. Their note commit need not be an ancestor of main. Do not,
    # however, discard mod changes which still live only on that branch.
    unpublished = git(["git", "log", "--cherry-pick", "--right-only", "--format=%H",
                       source + "..." + base, "--", ".", ":(exclude)CHANGELOG.md", ":(exclude)" + PLAN])
    if unpublished:
        # Several published commits may have landed as one squash, whose
        # patch ID matches none of them. An identical source snapshot in main
        # proves they landed, while later reviewed fixes/reverts remain valid.
        history = [common] + git(["git", "rev-list", "--first-parent", common + ".." + source]).splitlines()
        integrated = any(not git(["git", "diff", "--name-only", base, candidate, "--", ".",
                                   ":(exclude)CHANGELOG.md", ":(exclude)" + PLAN]) for candidate in history)
        if not integrated:
            raise ValueError("merge the published release's source changes into main before refreshing it")
    if game_version == GAME_VERSION:
        # Treat both sides of a rename as independent package inputs.
        changes = git(["git", "diff", "--name-only", "--no-renames", base, source, "--", *release_input_paths()])
        if not changes:
            if not replacing_pending:
                return None
            # A merged plan can set GAME_VERSION before its archive ships.
            shipped = shipped_version(REPOSITORY, baseline, fetch)
            if game_number(game_version) <= game_number(shipped):
                return None
    if baseline["tag_name"] != "v" + version and any(item["tag_name"] == "v" + version for item in published):
        raise ValueError("the next version already exists; finish or remove its draft first")
    plan = dict(version=version, prerelease=True, source=source, game_version=game_version,
                base_tag=baseline["tag_name"], release_id=baseline["id"],
                base_ref=git(["git", "rev-parse", "refs/tags/" + baseline["tag_name"]]))
    if not prerelease_version and not refreshes_prerelease(plan):
        plan["automatic_version"] = True
    validate(plan)
    return plan


def changelog(text, plan, subjects):
    entries = []
    if plan.get("game_version", GAME_VERSION) != GAME_VERSION:
        entries.append(f"- Package the mod and OpenWG for WoT EU in `mods/{plan['game_version']}/`. "
                       "In-game compatibility still needs testing.")
    for subject in subjects:
        match = SUBJECT.match(subject.strip())
        if match and match[1] in TOLD:
            entries.append("- " + match[2][0].upper() + match[2][1:])
    if not entries:
        entries = ["- Maintenance updates to the mod and its release tooling."]
    addition = "### Changes in this build\n\n" + "\n".join(dict.fromkeys(entries))
    try:
        section = notes(text, plan["version"])
    except ValueError:
        section = "## %s\n\nTesting prerelease. In-game acceptance remains pending." % plan["version"]
        text = "# Changelog\n\n" + section + "\n\n" + text.removeprefix("# Changelog").lstrip()
    # Existing installation instructions, observations and manual acceptance
    # notes remain part of the testing release, even after several refreshes.
    updated = section + "\n\n" + addition
    if refreshes_prerelease(plan):
        updated += ("\n\nThis refresh keeps the same version and prerelease status. "
                    "Download the ZIP again to replace an earlier build. In-game acceptance must be repeated.")
    return text.replace(section, updated, 1)


def body(plan, previous=""):
    if refreshes_prerelease(plan):
        action = "Actualise la prérelease **%s**, avec le même numéro et le même statut."
    else:
        action = "Publie une nouvelle prérelease **%s**."
    report = (START + "\n" + action % plan["version"] +
              "\n\nLa fusion **manuelle** construit et vérifie le paquet avant publication. "
              "Les notes viennent de `CHANGELOG.md` ; les relire dans cette PR. "
              f"Le ZIP cible le dossier `mods/{plan.get('game_version', GAME_VERSION)}/`.\n" + END)
    if not previous:
        return report + ("\n\n- [ ] Relire les changements et les notes de version."
                         "\n- [ ] Valider les contrôles et la recette en jeu utile avant de fusionner.")
    if previous.count(START) != 1 or previous.count(END) != 1:
        raise ValueError("release PR has no unambiguous managed section")
    left, rest = previous.split(START)
    _, right = rest.split(END)
    return left + report + right


def open_pr(repo, request):
    prs = request(["repos/%s/pulls?state=open&head=%s:%s&base=main" %
                   (repo, repo.split("/")[0], BRANCH)])
    if len(prs) > 1:
        raise ValueError("multiple release PRs")
    return prs[0] if prs else None


def open_plan(repo, request=api):
    pr = open_pr(repo, request)
    if pr:
        file = request(["repos/%s/contents/%s?ref=%s" % (repo, PLAN, pr["head"]["sha"])])
        plan = json.loads(base64.b64decode(file["content"]))
        validate(plan)
        return plan
    return None


def sync(repo, plan, request=api, git=run):
    current = git(["git", "ls-remote", "origin", "refs/heads/main"]).split()[0]
    if current != plan["source"]:
        raise ValueError("main moved while proposing the release; rerun the proposal")
    pr = open_pr(repo, request)
    # Validate the managed body before pushing and reconcile it separately from
    # the Git branch, since the API update can fail after a successful push.
    payload = dict(title="chore(#47): préparer la prérelease %s" % plan["version"],
                   body=body(plan, pr["body"] if pr else ""))
    remote = git(["git", "ls-remote", "origin", "refs/heads/" + BRANCH])
    remote_sha = remote.split()[0] if remote else ""
    same = False
    if remote_sha:
        git(["git", "fetch", "origin", BRANCH])
        # Never overwrite an unrelated branch which happens to use this name.
        previous_plan = json.loads(git(["git", "show", "FETCH_HEAD:" + PLAN]))
        validate(previous_plan)
        same = previous_plan == plan and not git(
            ["git", "diff", "--name-only", "FETCH_HEAD", "HEAD", "--", PLAN, "CHANGELOG.md"])
    if not same:
        git(["git", "push", "--force-with-lease=refs/heads/%s:%s" % (BRANCH, remote_sha),
             "origin", "HEAD:refs/heads/" + BRANCH])
    if pr:
        result = pr
        if not same or any(pr[key] != value for key, value in payload.items()):
            result = request(["--method", "PATCH", "repos/%s/pulls/%s" % (repo, pr["number"]),
                              "--input", "-"], payload)
    else:
        result = request(["--method", "POST", "repos/%s/pulls" % repo, "--input", "-"],
                         dict(payload, base="main", head=BRANCH))
    print(result["html_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="read state; do not change files or GitHub")
    parser.add_argument("--check-wot", action="store_true", help="only propose a newer WoT EU folder")
    parser.add_argument("--replace-pending", action="store_true",
                        help="replace a stale merged plan through a new manually reviewed PR")
    parser.add_argument("--prerelease", metavar="X.Y.Z", help="propose a new testing version")
    args = parser.parse_args()
    repo = os.environ.get("GH_REPO", REPOSITORY)
    if repo != REPOSITORY:
        raise ValueError("release automation is disabled outside the official repository")
    published = releases(repo)
    pending_version = None
    replacing_pending = pending(repo, published)
    if replacing_pending:
        if not args.replace_pending:
            if args.prerelease:
                raise ValueError("finish or replace the pending release plan before proposing a prerelease")
            return
        old = json.loads((REPO / PLAN).read_text())
        recovery = ("resume that plan instead" if old["prerelease"] else
                    "resolve the legacy stable release or tag manually before replacing the plan")
        if run(["git", "rev-parse", "refs/tags/" + old["base_tag"]]) != old["base_ref"]:
            raise ValueError("the baseline tag already moved; " + recovery)
        if not refreshes_prerelease(old):
            target_tag = "v" + old["version"]
            if any(item["tag_name"] == target_tag for item in published) or run(
                    ["git", "for-each-ref", "--format=%(refname)", "refs/tags/" + target_tag]):
                raise ValueError("publication already created the target release or tag; " + recovery)
        pending_version = requested_version(old)
    previous = open_plan(repo)
    version = args.prerelease or (requested_version(previous) if previous else None) or pending_version
    target = GAME_VERSION
    if previous:
        target = max(target, previous.get("game_version", target), key=game_number)
    if args.check_wot:
        baseline, _ = choose(published, version)
        target = newer_target(repo, baseline, target)
        if target is None:
            print("No newer WoT folder to propose.")
            return
    plan = proposal(published, prerelease_version=version, game_version=target,
                    replacing_pending=replacing_pending)
    if plan is None:
        print("No changes since the published build.")
        return
    print(json.dumps(plan, indent=2))
    if args.dry_run:
        return
    if run(["git", "status", "--porcelain"]):
        raise ValueError("release proposal requires a clean checkout")
    text = (REPO / "CHANGELOG.md").read_text()
    subjects = run(["git", "log", "--cherry-pick", "--right-only", "--reverse", "--pretty=%s",
                    plan["base_tag"] + "...HEAD"]).splitlines()
    (REPO / "CHANGELOG.md").write_text(changelog(text, plan, subjects))
    (REPO / PLAN).write_text(json.dumps(plan, indent=2) + "\n")
    run(["git", "add", "--", PLAN, "CHANGELOG.md"])
    run(["git", "commit", "-m", "chore(#47): prepare release " + plan["version"]])
    sync(repo, plan)


if __name__ == "__main__":
    main()
