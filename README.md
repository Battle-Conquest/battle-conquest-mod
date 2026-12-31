# battle-conquest-mod

World of Tanks client mod for [Battle-Conquest](https://battle-conquest.eu). It
reads the results of the battles you play and sends them to the site, for the
tournaments and quests that score them: Onslaught, which Wargaming's public API
does not cover at all, and random battles one by one, so a quest objective
reached within its battle cap counts even if you keep playing.

Not affiliated with Wargaming.net. Derived from
[unicum.gg-mod](https://github.com/unicum-gg/unicum.gg-mod), see
[NOTICE](./NOTICE).

## Install

1. Link your Wargaming account on [battle-conquest.eu](https://battle-conquest.eu)
   first: until it is, every battle the mod sends is refused.
2. For manual installation, download the **full `battle-conquest-mod_<version>.zip`**
   from the [Battle-Conquest listing on WGMods](https://wgmods.net/8053/) for the
   Wargaming-approved version or from the
   [latest GitHub release](https://github.com/Battle-Conquest/battle-conquest-mod/releases/latest).
   The site shows both versions when available, including during WGMods review.
   The current ZIP contains the Battle-Conquest and OpenWG Gameface 1.2.2
   `.wotmod` packages, with the Gameface licence. Gameface is a separate file inside
   the ZIP and is required by the integrated garage card from version **1.2.1**
   onward. Older approved versions can have different requirements. If you use
   the standalone Battle-Conquest `.wotmod` without Gameface, the detailed garage
   window serves as the fallback.

   In `mods/x.x.x.x/`, `x.x.x.x` is your installed World of Tanks version.
   Close the game and check the ZIP's version folder under `mods/`. When it
   matches your installed version, extract the complete ZIP into your World of
   Tanks folder to install both packages in one step.
   If the ZIP still targets an older version, extract it to a temporary folder.
   Copy the Battle-Conquest WOTMOD into your current `mods/x.x.x.x/` folder and
   keep one copy there. If the ZIP includes OpenWG, keep its WOTMOD under
   `mods/x.x.x.x/net.openwg/`. Leave `mods/configs/battle_conquest/` in place.
   A folder change alone does not need a new mod release. Changes to the game's
   APIs may still require a mod fix.
3. Start the game. In the garage notification, click **Link my account** and
   confirm in your browser. Once confirmed, the mod sends results from the
   garage for the modes the site tracks. Pausing in the mod settings preserves
   reports already queued. You can revoke access on
   [your mod page](https://battle-conquest.eu/my-mod).
4. Play. Battles leave from the garage shortly after they end, including those
   whose results screen you never opened.

### Updating an existing installation

Fully close the game. Back up `mods/configs/battle_conquest/` privately and leave
it in place: it contains the account link, queues and display preferences.
Remove only the previous Battle-Conquest `.wotmod` and disable any development
bootstrap, then download the complete ZIP from [WGMods](https://wgmods.net/8053/)
and [install it for your game version](#install).
Keep one Battle-Conquest package in the current game folder. The shared
dependency is exactly
`mods/<game version>/net.openwg/net.openwg.gameface_1.2.2.wotmod` (MIT); both its
Python module and JavaScript libraries are inside that file. The **ZIP** contains
it alongside `eu.battle-conquest_<version>.wotmod`.

If another mod already installed the same OpenWG version at this path, keep
one copy there; do not also install it at the root of the version folder.
If a different version is installed, check the other mod's requirements before
replacing it; this release pins and tests 1.2.2, not arbitrary OpenWG versions.
Do not leave multiple active versions of the shared dependency. Restart, check
the card and account link, then verify that a battle reaches the site once.
Without OpenWG, battle capture still works and the detailed window is the fallback.

Maintainers: submit the complete tested ZIP to WGMods, with its installation
instructions and SHA-256; see [the submission checklist](RELEASING.md#wgmods-submission).

## The settings page

### Integrated garage card (#1047)

The garage card appears beneath the game's mission cards, above visible Unicum
widgets in the same column. The cards share a scrolling column when their total
height exceeds the space above the tank carousel. Unicum's saved preferences
stay unchanged: closing or disabling Battle-Conquest restores the widgets to
their original parent and normal layout. Independently moved or windowed Twitch
panels stay separate. With Unicum absent or hidden, Battle-Conquest keeps its
usual position. The card uses the available height before scrolling its content.
Thin, draggable scrollbars appear only when content overflows, including on the
shared column. The wheel also follows the usual direction between the cards.
If even its header cannot fit,
the existing detailed-window fallback applies until space becomes available.
It offers **Link my account** before linking, then your own objectives,
official progress and available mod estimates. Missing or incomplete values stay
explicitly unknown. A grouped dropdown selects the shared tracked objective.
It opens above the garage cards, outside their scrolling areas, and adapts to
the screen space above or below the selector. Only a list too tall for that
space needs scrolling; the wheel moves down to reveal lower choices. **Details**
opens and persistently enables the existing comparison window.

For known cumulative objectives, the bar, percentage and amount left use only
your confirmed official total. The percentage rounds down. Pending changes and
mod estimates have separate labels. Closed objectives appear last within each
category. The card shows the age of the data in seconds, then minutes, then
hours and minutes. **Details** keeps the full clock.

Choose **Compact** beside **Reload** to hide the bars, percentages and amounts
left while keeping the scores, targets, pending changes and actions. Choose it
again to restore the full card. This preference is local to the site, region
and WoT account and defaults to the full card.

Click the **globe** on the garage card to open **https://battle-conquest.eu/**
in your system browser, even before linking. The **Site** button in the detailed
window opens the same page. To link your account, use **Link my account** and
confirm in your browser.

Install the complete ZIP: it includes the pinned MIT-licensed
`net.openwg.gameface_1.2.2.wotmod` under `mods/<game version>/net.openwg/` and its
licence. Keep this shared dependency path, including with other mods installed,
and restart the client after installing the new resources. A standalone mod file
without the dependency falls back to the detailed window. Submit the complete
installation archive when distributing this version through a mod portal.

The settings page has independent **Show garage card** and **Show detailed
window** switches. The first run of this update enables only the card. Each
window's cross persists its own hidden state per site, region and WoT account.
The garage notification can restore either window without optional mod menus.
An unavailable Gameface card opens the detailed window for the session without
changing those preferences. An installed integration gets 30 seconds to load
after the garage is ready, including after returning from battle or reenabling
the card. A missing Gameface dependency still triggers the fallback immediately.
When the card recovers, only automatically opened details close; explicitly
enabled details stay open. Closing details also persists dismissal of the
automatic fallback across logins and full game restarts. **Details** or the
garage notification still restores the window explicitly; turning the card
off and on retries its automatic fallback. Existing display preferences keep
their switches; missing dismissal information defaults to allowing fallback.
Display switches never pause sending battles.

The site and mod automatically choose a sole active individual quest or a sole
running challenge you participate in only when the saved choice is empty or no
longer available. Waiting, expired and followed-only challenges are not automatic
candidates. A valid saved choice, including the latest finished result, stays
selected across refreshes and restarts even with a sole active objective. The
dropdown remains available for choosing another objective and its statistics. This
requires the matching server update for battle-conquest-mod#39 before the new mod;
no schema migration is needed.

Local verification: `python2.7 tools/selftest.py`, then build and release check
as below. `tools/test_garage_card.mjs` tests the real card scripts in Playwright
(Node 20+, `BC_PLAYWRIGHT_MODULE` and `PLAYWRIGHT_BROWSERS_PATH` when needed).
`tools/test_garage_progress.mjs` checks stable layout cost, status updates,
progress, compact mode and closed objectives.
`tools/test_garage_picker.mjs` checks popup clipping, wheel input and keyboard
navigation across resolutions and interface scales, with and without Unicum.
`tools/test_garage_scrollbars.mjs` covers visible tracks, dragging, shared-column
wheel input and preservation of independent chat scrolling.
`tools/test_garage_restoration.mjs` also checks both Unicum panels through
hide/show, Twitch dragging/windowed modes, placement failures and loader teardown.
Set `BC_UNICUM_SOURCE` to a separate unicum.gg-mod checkout to also exercise
its account/chat scripts with independent timers, input drafts and rapid dragging.
Both the split core and Twitch sources (Unicum 0.12 and later) and the older
shared hangar directory are supported.
This optional check reads local sources and never downloads or vendors that mod.
Real WoT rendering, Gameface input, Unicum coexistence and return from battle
still require in-game acceptance; browser and Python fakes do not replace it.

**Battle History** is available in the garage through the Battle-Conquest
settings page when a supported mod settings menu is already installed. This
menu is separate from the Battle-Conquest ZIP. If your setup already provides
a supported menu, no additional installation is needed.

| Line | What it says or does |
|---|---|
| Account | linked, not linked, or waiting for you to confirm in the browser; **Link**, **Unlink** or **Cancel** |
| Sending | the modes the site scores, or *paused* |
| **Sending → Battle history → Open** | opens a local garage window with up to 10 recent battles for the current account that the site has confirmed. Pending reports are excluded. |
| Your battles on the site | **Open** shows your battles in your browser, where you can also revoke access |
| Last sent | when the last batch left this session, and what the site made of it |
| Waiting to be sent | battles of the account logged in still in the queue |
| Mod updates | installed version and the latest approved version on WGMods |

The page's own box (enabled) pauses sending: battles played meanwhile are not
kept. **Unlink** forgets the current account's key; other accounts and queued reports are preserved. Revoke it on the site too.

You can link your account from the garage notification and send battle results
without a settings menu. Click **Link my account** and confirm in your browser.
You can revoke access on [your mod page](https://battle-conquest.eu/my-mod).
At startup the mod checks any saved key with the site. A revoked key is removed
and the garage offers **Link my account** again. If the site is temporarily
unreachable, the saved link is kept and checked again later.
The check runs at startup and every five minutes (30 minutes for older sites),
even while sending is paused.
It downloads current event mappings and advertises the events this client can
recognize. When linked and sending, the mod automatically signals a previously
unrecognized Other type after a battle. The separate authenticated signal
contains only the numeric type, matching WoT constant names, region and game
version. It is deduplicated in memory for the session. Pausing also stops these
signals. The site stores technical discoveries without player or arena IDs.
Once an admin publishes a mapping, subsequent matching reports carry the
event slug, rule ID and publication revision. Ambiguous matches remain generic Other.
It announces the installed version and reads the site's optional WGMods version.
When a newer approved version is available, the mod displays a notice in the
garage once per version per session. **Download and install manually from WGMods**
opens the Battle-Conquest listing in the player's browser. Download the ZIP
there, close the game and follow [the manual update steps](#updating-an-existing-installation).
Servers without optional update information remain compatible. Account linking
requires the identity metadata delivered by Battle-Conquest#1012.

## What is sent, and what is not

- Only the modes the site says it scores, read from the site when you link and
  checked again now and then.
- Per battle: its owner WG account ID and region, arena id, mode, end time, outcome, whether you survived, and
  your own counters (damage, kills, spotting, XP...). Nothing about the other
  players.
- The battles of the account logged in only, proven by a key the mod draws
  itself. The browser link contains only its SHA-256; authenticated API calls
  send the secret in an HTTPS header to that same site. The server stores its
  hash rather than the secret.

The contract is described in Battle-Conquest's
[`docs/mod-battles-api.md`](https://github.com/Battle-Conquest/Battle-Conquest/blob/main/docs/mod-battles-api.md),
and any client may implement it.

## Files

Everything the mod writes is in `mods/configs/battle_conquest/`:

| File | |
|---|---|
| `link.json` | schema 2: separate keys, modes and pause state per site, region and WG account |
| `battle-reports.json` | schema 2: owner-scoped pending battles and isolated reports with unverified ownership |
| `battle-reports-refused.json` | the last batch the site could not read, kept for whoever has to find out why |
| `garage-displays.json` | schema 1: card density and independent card/window visibility per site, region and WG account |

An optional local results diagnostic is available for the quest measurements
work in [#953](https://github.com/Battle-Conquest/Battle-Conquest/issues/953).
It is disabled by default. See the [in-game diagnostic procedure (French)](./DIAGNOSTIC.md)
for activation, files, limits and the comparisons to record. These observations
are never sent to the site and do not change the existing battle reports.

## Multiple game accounts (#964)

Result ownership is always read from the personal `accountDBID` fields, even
with diagnostics disabled. A result received after a login switch retains its
owner. Different accounts in the same arena have independent queue entries,
acknowledgements and a 500-report limit each. Only the logged-in account's
reports leave, using its own saved key. Linking B no longer replaces A.

A legacy key is migrated only after `/api/mod/me` returns its WG ID and region.
Legacy reports without verifiable owner evidence are retained in isolation,
not attributed from their old login stamp. Missing or conflicting ownership
also isolates a report. The settings page reports the count and `game.log`
explains the reason. An `account_mismatch` or revoked key suspends that link;
link the same account again to resume its pending reports. Pause, unlink and
revocation do not purge another account's backlog.

See [installation, migration and verification (French)](OWNER-ISOLATION.md).
`identity_enabled` only writes optional local diagnostic observations; leave
both diagnostic options false for normal play.

## With unicum.gg-mod installed

Both mods load side by side: they share no file, package or setting. If
unicum.gg-mod also sends battles to Battle-Conquest one day, each battle
arrives twice and the second copy is answered `duplicate` (the site keys a
battle by player and arena). Nothing is counted twice.

## Development

For the release commands, ZIP contents and publication steps, see the
[release guide (French)](./RELEASING.md).
For the separate private catalogue collection build, see
[TESTER-CATALOGUE.md](TESTER-CATALOGUE.md); it is never part of public releases.

Python 2.7 in `src/`, as the client runs it. Read [`AGENTS.md`](./AGENTS.md)
before changing anything, above all how hot reload stays safe.

```bash
python tools/install_dev.py --game "C:/Games/World_of_Tanks_EU"   # once per client
python2.7 tools/selftest.py                                       # before every commit
python tools/build_release.py --version x.y.z                     # dist/
python2.7 tools/release_check.py dist/eu.battle-conquest_x.y.z.wotmod
python tools/release_pr.py --dry-run                              # preview the next release PR
```

`install_dev.py` installs a small bootstrap that loads `src/` and reloads it
whenever a file changes, so the client keeps running across edits. Logs go to
`game.log` in the game directory, under loggers named `battle_conquest.*`.

To point a dev build at another server, put `SITE = 'https://...'` in a
gitignored `src/battle_conquest/local_settings.py`. A link made for one site is
never presented to another.

## License

[AGPL-3.0](./LICENSE), as the code it derives from.


## Additional quest measurements (#954)

The extended premium/Free XP scoring contract is documented in
[Premium scoring](#premium-scoring-1143) below; earlier observation sections
retain the scope originally delivered for their respective issues.

Reports now include optional `quest_details`: actual battle start, complete
vehicle ids when known, distinct base/total XP, direct shot counters and
conditional gross/net credits. Missing measurements stay absent. The seven
historical counters and current quest proof keep their meaning. Numeric raw
observations remain separate per vehicle; unverified premium and respawn totals
are not inferred. Support and its verified scenarios are announced on the first linked
`/api/mod/me` response, even before any battle and while sending is paused.

Deploy the [server contract](https://github.com/Battle-Conquest/Battle-Conquest/blob/feat/954-mod-measures/docs/mod-battles-api.md)
and migration `0055_add_mod_quest_details.php` first. Then use the normal build
and installation commands. Optional diagnostics remain local and opt-in.
The two observed SU-130PM battles from 22 October 2026 are regression fixtures;
all account/arena ids have been removed. Premium and other bonuses still need
live verification. The specific Frontline multivehicle and negative-net
observation is documented below. A reopened result may enrich
an accepted report but cannot replace known values or reopen a rejection.


Missing quest evidence (#956)
-----------------------------
When the linked site reports missing quest fields, the mod polls
`/api/mod/quest-repairs` every 60 seconds in the garage, authenticated with the
current account and link. Requests are paged, bounded to 20 arenas at a time,
and each arena is retried once per load/link through the existing results cache.
Recovered results follow normal capture and the server’s missing-only merge.
Account/link changes, paused sending and entering battle stop further repair
requests. A late response passes the same result-owner checks as any capture;
it can never be stamped with the new login.
No missing premium or unverified multi-vehicle total is guessed. Deploy the
site’s migration 0057 before this mod; a server without this endpoint simply returns an error and
normal capture continues. No automatic release is needed for this branch.

### Event/fun challenges

The quest detail capability now includes `other`. Positive bonus types outside
the historical families can supply their actual start, vehicles and observed
measurements to a player-created Other challenge. Existing training/tournament
exclusions remain; Other is not a wildcard for random or training. Missing data
stays missing, and no event credit formula is inferred. Deploy the matching
server contract before this package. In-game event evidence still requires live
acceptance; this does not extend the verified economy scenarios.

### Shared quest tracking in the garage (#958)

The mod follows the language selected for your account on the website (French
or English). The authenticated `/api/mod/me` and garage responses carry that
preference and its WG account ID. A garage refresh, every 15 seconds or with
Reload, updates cards, buttons, errors, settings and new notifications without
restarting or losing an open player draft. The server supplies individual quest
titles in the account language, using the site's available translations.
Usernames and user-written session titles stay as written. Offline responses
keep the last valid session language; another
account or link clears it. Older servers remain compatible with English as
the fallback. Deploy the matching server preference fields before this build;
no new migration or configuration is needed.

A native BigWorld GUI panel works without either optional menu API. Its dark
card has a draggable header and a separate `Collapse` / `Expand` button.
Click the objective title to open a grouped list. Select a row directly or
use the arrow keys and Enter. If scrolling hides part of the focused row,
press Enter to reveal it and Enter again to select it. Escape closes the list
without saving.
The first section shows your official progress and the amount left for each
known cumulative target. Pending changes appear alongside the bar and never
count toward it. Estimates have a separate label and colour. Tournament
objectives show the phase, score, rank and match details supplied by the site.
The palette uses opaque dark backgrounds, white body text and warm accents,
with at least 4.5:1 text contrast. Native DDS surfaces carry their actual colours, including a fully
transparent content texture, rather than relying on tinting a white texture.
The mode button selects automatic platoon tracking or a manual list.
Click `Manage`, type at least two characters of a
Battle-Conquest username, then choose a suggestion by clicking or with the arrow
keys and Enter. Up to five suggestions are shown; type more characters to narrow
the search. Select up to four other players, remove a selected name with `×`,
then click `Save`. Enter selects a suggestion, or saves when the search is empty.
Escape closes the search first, then cancels the draft; `Clear` removes the
selected players without saving. Failed searches preserve the selected names,
and outdated replies cannot replace the current suggestions. The website uses
the same name search; IDs remain internal to the saved configuration. Deploy
the server `/api/mod/quest-garage/players` route and `manual_players` metadata
before this package; no additional migration or configuration is needed.
Your account is always included in the five-player limit. The expanded window
has a fixed 580-pixel height, reduced to fit smaller screens. Its content and
player editor scroll with the mouse wheel, a click on the scrollbar track or
a drag of its thumb. Editor actions, Reload and connection status stay below the
viewport. Keyboard navigation keeps the active suggestion visible; clipped rows
cannot receive clicks. Refreshing scores preserves the reading position.

The team table compares up to four other players by criterion. When the
columns would not fit, click the criterion button to cycle through them.
Unknown and incomparable values, incomplete data, battle counts and the
no-reward status remain explicit. Full quest/session details stay on the site.
The panel starts at a pixel offset inside the visible GUI viewport. Its position
is clamped again when its content or the resolution changes; older saved clip
coordinates are migrated automatically. Native text retains its automatic size;
legacy text dimensions are converted into pixels for the window layout.
Native coordinate modes and anchors use `GUI.Simple` enum constants, as in
the client scripts; string names are not used. `game.log` records `garage geometry feedback-v14`
and drag start/stop positions. Session-owned hooks route mouse press, movement
and release before garage Scaleform input, consuming only panel interactions.
They delegate while hidden or in battle and are restored when the mod stops.
Every native GUI component is passive: no script or key, mouse, drag or drop
focus is registered with the native GUI event bridge. The current client
reported `TypeError: Unregistered type : BW::KeyEvent` followed by a native
crash with that second input path enabled. Only the game input hooks dispatch
panel actions; the log confirms `game-hooks-only`. Local tests model the failing
conversion boundary and verify that clicking, dragging and typing work without
entering it. The first live retest no longer crashed; stability over longer
use remains part of in-game acceptance.
The native garage font is isolated under `system/fonts/battle_conquest/` and
ships its own DejaVu-derived glyph atlas. Explicit Unicode ranges avoid the
Windows code-page interpretation of legacy byte ranges, keeping French accents,
ligatures and punctuation distinct. The game needs no font installation and
the mod does not replace any shared client font. Text is normalized to Unicode
NFC before measuring/rendering. The log records `garage font: bundled-unicode`.
The editor retains its draft until the site acknowledges the save, including
after a timeout or validation error. Typing while a save is in flight is kept.

Quest selection, mode and manual list synchronize with `/quest` on the site.
Concurrent edits produce a visible conflict: click `Reload` to accept the latest
configuration before editing again. A private session becomes readable after its
share link has been opened under the same BC account on the site; tracking never
enrolls anyone or grants rewards. The site also lets you select a session by ID.

The native window and its input handlers require the main hangar in the
foreground, including when Gameface is unavailable. A loaded hangar behind
another lobby screen, a modal or an unknown route keeps the window hidden.
Navigating away preserves the selected names, typed query and draft version
for the same account and link. An interrupted search resumes
when the panel is visible and expanded again. This display gate is independent
of the account gate used to request and send results during the return. The
sender checks its local queue every five seconds, including when results arrive
after the account-becomes-player event. Empty ticks send no HTTP requests; the
existing 15-minute refusal backoff is retained. A `sending ... battle(s)` log
line separates the start of a request from its acceptance or refusal. A transport
setup failure retains the report and releases the sender for a later retry after
the usual backoff, without requiring a client restart.

The panel refreshes every 15 seconds in the garage and after reports are sent.
Data age uses `hh:mm:ss` with cumulative hours (for example `25:01:02`),
including while offline. Missing timestamps remain explicitly unknown.
It hides during battle and restores its position/fold state on return. Offline
responses retain the last values, their age and an offline indication. Switching
accounts or links clears the old data and discards replies still in flight.
Folding the editor keeps its draft and returns keyboard input to the garage;
mouse clicks outside the panel remain available while editing.
Official values and comparable mod estimates are labelled separately. Other
players' estimates use the current attempt/session period and carry no rewards.
Unavailable values and incomparable historical XP are shown explicitly.

Requires the server changes and migration in Battle-Conquest#958, delivered as
part of #772 before this mod. The server feature switch remains off until the
combined release is validated. Native rendering, keyboard input and the current
client's platoon adapter still need the in-game acceptance test.

The native layout uses nested `GUI.Window` components: BigWorld only translates
child positions with a Window parent, and pixel coordinates start at its top
left. See the [engine GUI documentation](https://howarduong.github.io/github.io/doc/api_python/client_python_api/doc/WindowGUIComponent.html).
Regenerate the flat DDS surfaces after palette changes with
`python3 tools/build_garage_theme.py`; the selftests check their pixels/alpha
and contrast, and the release check verifies that every surface is packaged.
To regenerate the font, install `tools/font-requirements.txt` in a development
environment, then run `python3 tools/build_garage_font.py --source /path/to/DejaVuSans.ttf`.
Use the source SHA-256 pinned in that tool. The shipped XML/DDS and licence are
checked by the Python 2.7 tests and release checker; Pillow is only a build tool.

### Immediate post-battle feedback (#958)

The last-battle row shows delivery status. Expand it to see the mode,
measurements and their source. A rejection stays visible in the fixed
footer alongside any configuration error, even while editing players.
Capture schedules sending on the next frame to keep HTTP work outside the
native result hook. The five-second queue timer remains a fallback, and network-error backoff
is unchanged. Result discovery also has a five-second fallback; cache cooldown
and centre-disconnection refusals still wait twenty seconds between attempts.

After each batch answer, the garage requests `receipt_arena` from the authenticated
server API. The stored receipt replaces local figures, including when they differ.
Official quest totals always come from Battle-Conquest; receipt of a battle does
not prove quest eligibility, completion or rewards. A read already in flight at
delivery cannot consume the required fresh read. Only one battle is displayed,
old result screens cannot replace a newer one, and account/link changes clear it.

Only an observed battle avatar starts post-battle retrieval: a cluster switch
or reconnection keeps the last confirmed card. If no result has been announced,
the retrieval placeholder expires after sixty seconds. Announced requests keep
their existing retries; the display timeout never cancels capture or delivery,
so a late result can still replace the placeholder.

The server keeps active choices plus one latest finished quest/challenge in the
tracker. Closed challenges explicitly say that final results are still arriving,
or that results are final after settlement. The full history stays on the site.
Deploy the matching server update before installing this build. No new migration
or configuration is needed. Expected log marker: `garage geometry feedback-v14`.

### Recovery after an interruption

The mod records arena IDs at battle entry in `battle-recovery.json`, separately
from captured reports. Entries keep their original account and region; unknown
origins remain isolated. Recovery waits five seconds after an announcement or
return to the garage and shares one cache scheduler with quest evidence repair.
Each owner has at most 50 entries, five attempts per arena and seven days of
retention. Abandoned entries retain their attempt budget until expiry or
bounded eviction, so repeated announcements cannot restart recovery. Pausing suspends collection and recovery; a revoked link keeps data
until linking again (explicit local diagnostics can still retrieve results).

A report leaves the sending queue only with a valid individual server verdict.
Unreadable or partial responses keep unconfirmed reports for a later retry.
The recovery delay reduces collisions with the results screen and other mods;
notification behaviour and frame-time impact still require in-game testing.
Valid results of unwanted modes and successfully saved standalone diagnostics
do not consume repeated cache attempts; pauses and storage failures retain recovery work.

### Frontline multivehicle credits (#1050)

The received report from 2 November 2026 establishes 157,530 gross and 99,961
net credits across three vehicles, including a 5,624-credit loss on one vehicle.
The mod now supports this specific `frontline_multi_standard` scenario, without
diagnostics. It requires a complete, unambiguous vehicle list, an explicit 100%
credit factor on each vehicle, all observed credit bonuses equal to zero, and
matching original, credited and factual earnings. The observation contains no
`isPremium` flag; tests do not invent one. Explicit premium accounts remain excluded.

Gross credits sum the base earnings. Net subtracts actual credit debits for
repair and automatic ammunition, consumable and booster replenishment. Avatar
totals, other currencies and inventory replacement values never contribute.
Unknown costs omit net while retaining a provable gross amount. Unknown bonuses
or earnings omit the unsupported measurement; negative values remain signed.
Other premium, bonus and multivehicle contexts remain unverified. Historical XP,
BFFA counters and single-vehicle random calculations keep their meaning.

Deploy the matching server capability support before installing the updated mod;
no new migration or configuration is needed. Accepted reports can be enriched
through existing targeted repair or reopening a result, only while WoT still
provides it. Known values and rejected reports never change, and receipt deadlines
and settled rankings remain enforced. An expired result or unsupported economy
cannot be fixed by repeatedly reopening it: update the mod and contact the site
if required data remains unavailable. No server-side backfill is performed.

The identical fixture in both repositories preserves the received economic fields
without the arena ID. The client envelope reconstructed in tests uses synthetic
identity and team metadata; it is not a raw client capture. Synthetic variants
check defensive behaviour, not additional live economic correspondences.

### Tournament tracking (issue #63)

The garage selector groups Quests, Challenges, Battle FFA, Tournaments and Map.
It lists every actual tournament participation that is waiting or ongoing, without
a dashboard display limit. An event keeps one selection through qualification
and bracket rounds. The official summary shows your score, rank and battle
requirements, current opponent or map tile and role where applicable. Unknown
values stay unavailable; these figures are never computed by the client.
Map owners who have not entered a tournament are not listed as participants.

A valid saved selection remains selected. Both garage displays retain resolved
quests and closed challenges for 24 hours and settled tournament participations
for one hour. The countdown starts when a quest resolves, when play closes for
a challenge (including during result collection), or at official tournament
closure. A cancellation or withdrawal removes the corresponding choice.

When the saved objective expires, the mod temporarily displays the sole ongoing
objective, then falls back to the latest visible quest or challenge result, or
prompts you to choose. Your saved selection changes when you choose an objective.
The detailed window lists the same categories in its objective selector.

Deploy the compatible site's garage API before this mod. Older snapshots without
`tracking` remain supported. The server no longer uses the development access
flags for challenges and garage tracking; normal authentication and private
content permissions still apply. GitHub builds the packages after merge.
Run `tools/test_garage_tournaments.mjs` with the same Playwright environment as
`tools/test_garage_card.mjs`. In-game rendering and actual mode captures remain
separate acceptance checks.


## Premium scoring (#1143)

The mod now sends explicit base, premium-applied and initial-total units for
combat XP, Free XP and credits. Base values exclude first-victory, reserve,
mission and pet bonuses. Initial totals include the rewards actually received
at the battle result. Net credits subtract actual credit expenses and may be
negative. No hypothetical WoT Plus benefit, gold, bonds or inventory replacement
value is added. Existing standard-account and Frontline proofs remain supported.

This extension covers **single-vehicle random battles**, with explicit applied
premium factors 100 or 150 and supported modifiers. Other modes and ambiguous
inputs remain unknown. The three real observations from 21 November 2026 are
stored without account or arena identities in
`tools/checks/fixtures/mod_premium_1143.json`, identical to the server fixture.
They cover premium first victory, XP events, a combat XP +50% reserve, a credit
mission and signed losses. Credit +50% and Free XP +200% reserves follow the
user's explicitly accepted assumption and are tested synthetically; capability
metadata separates them under `assumed_scenarios`.

Rewards applied **after** the battle result, including premium x3, are excluded.
`additionalXPFactor10=30` is already present before activation, so its presence
alone never removes an otherwise valid observation. Normalization reads the
explicit initial components and checks their consistency; it never multiplies
the total by the available bonus. Synthetic late-result variants are covered,
but no actual post-x3 diagnostic was emitted during the live tests. An unknown
field layout stays unsupported rather than producing an estimated score.
Duplicate delivery and completion preserve already known server values.

Deploy the [matching server change](https://github.com/Battle-Conquest/Battle-Conquest/issues/1143)
**before** this mod. The HTTP report schema stays 1; the additive
`quest_details.economy_version=2` lets the server recompute the economic units.
No migration, configuration or diagnostic activation is required. New economic
grids require this capability; old clients and old grids keep their behavior.
Full units, rounding limits, tournament windows and deployment notes are in the
[server guide](https://github.com/Battle-Conquest/Battle-Conquest/blob/main/docs/mod-economy-scoring.md).
