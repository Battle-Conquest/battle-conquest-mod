"""Find newer WoT EU folders using the published installation ZIPs, without extracting them."""
import hashlib
from http.client import HTTPException
import io
import json
import re
import sys
from urllib.request import Request, urlopen
from xml.etree import ElementTree
import zipfile

from release_state import api, game_number, number


MIRROR = "https://raw.githubusercontent.com/izeberg/wot-src/EU/sources/paths.xml"
HUB = "https://wgmods.net/"


def fetch(url):
    request = Request(url, headers={"User-Agent": "battle-conquest-client-watch"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def parse_mirror(payload):
    paths = ElementTree.fromstring(payload).findall("./Paths/Path")
    folders = {(path.text or "").strip() for path in paths}
    versions = [path.removeprefix("./mods/") for path in folders if path.startswith("./mods/")]
    if len(versions) != 1:
        raise ValueError("paths.xml must name exactly one mods folder")
    game_number(versions[0])
    return versions[0]


def parse_hub(payload):
    # WGMods embeds JSON in a JS string. Ignore unrelated and unreleased versions.
    text = re.sub(r'\\+u0022', '"', payload.decode("utf-8"))
    match = re.search(r'"gameVersions"\s*:\s*(\[[^\]]*\])', text)
    if not match:
        raise ValueError("WGMods gameVersions is missing")
    return max((entry["version"] for entry in json.loads(match[1])), key=game_number)


def live_version(fetcher):
    versions = set()
    for url, parser in ((MIRROR, parse_mirror), (HUB, parse_hub)):
        try:
            version = parser(fetcher(url))
        except (OSError, HTTPException, ValueError, KeyError, TypeError, ElementTree.ParseError) as error:
            print(f"{url} unavailable: {error}", file=sys.stderr)
        else:
            print(f"{url} reports WoT {version}")
            versions.add(version)
    if not versions:
        raise ValueError("neither WoT version source could be read")
    if len(versions) > 1:
        raise ValueError("WoT sources disagree; wait for the next check")
    return versions.pop()


def shipped_version(repo, release, fetcher):
    tag = release["tag_name"]
    number(tag)
    name = f"battle-conquest-mod_{tag[1:]}.zip"
    assets = [asset for asset in release["assets"] if asset["name"] == name]
    if len(assets) != 1:
        raise ValueError(f"expected exactly one {name} asset")
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    payload = fetcher(url)
    digest = assets[0].get("digest")
    if digest and digest != "sha256:" + hashlib.sha256(payload).hexdigest():
        raise ValueError(f"{name} checksum mismatch")
    # OpenWG is a second .wotmod under net.openwg/. Only the mod sets the target.
    package = f"eu.battle-conquest_{tag[1:]}.wotmod"
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        paths = [path for path in archive.namelist()
                 if path.rsplit("/", 1)[-1].startswith("eu.battle-conquest_") and path.endswith(".wotmod")]
    if len(paths) != 1:
        raise ValueError(f"expected one {package} in {name}")
    root, version, filename = paths[0].split("/")
    if root != "mods" or filename != package:
        raise ValueError(f"invalid installation path in {name}")
    game_number(version)
    print(f"{tag} targets WoT {version}")
    return version


def newer_target(repo, baseline, current, request=api, fetcher=fetch):
    live = live_version(fetcher)
    latest = request([f"repos/{repo}/releases/latest"])
    shipped = shipped_version(repo, latest, fetcher)
    if game_number(live) <= max(game_number(shipped), game_number(current)):
        return None
    # Latest can lag behind a testing build or a manually selected stable.
    if baseline["id"] != latest["id"]:
        if game_number(live) <= game_number(shipped_version(repo, baseline, fetcher)):
            return None
    return live
