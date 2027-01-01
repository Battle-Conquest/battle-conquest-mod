# Battle-Conquest Mod

World of Tanks mod for [Battle-Conquest](https://battle-conquest.eu). It sends
your battle results to the site for supported modes, including Random Battles
and Onslaught, even if you skip the results screen. The garage card shows
progress for quests, challenges, Battle FFA, tournaments and the map.

Maintained by [Rayman223](https://github.com/Rayman223). The battle capture
code is derived from [unicum.gg-mod](https://github.com/unicum-gg/unicum.gg-mod).
See [NOTICE](NOTICE) for attribution.

## Install

1. Link your Wargaming account on [Battle-Conquest](https://battle-conquest.eu).
2. Download the full `battle-conquest-mod_<version>.zip` from
   [WGMods](https://wgmods.net/8053/) for the Wargaming-approved version, or from the
   [latest stable GitHub release](https://github.com/Battle-Conquest/battle-conquest-mod/releases/latest).
3. Close World of Tanks. If the ZIP's `mods/<game version>/` folder matches your
   installed game version, extract the ZIP into the game folder. If the ZIP
   targets an older version, copy its packages into your current version folder
   using the layout below. A game update may still require a compatible mod build.
4. Start the game, select **Link my account** in the garage notification and
   confirm in your browser. The mod sends results from the garage while your
   account is linked.

The full ZIP includes both packages and the OpenWG licence.

```text
mods/<game version>/
├── eu.battle-conquest_<mod version>.wotmod
└── net.openwg/
    └── net.openwg.gameface_1.2.2.wotmod
```

OpenWG Gameface enables the integrated card. Without it, the mod can display
the detailed garage window and still send results.

### Updating an existing installation

Updates are installed manually. With the game closed, remove the previous
Battle-Conquest package, disable any development bootstrap and repeat the ZIP
installation. Keep one copy of each package in the paths above. If another mod
uses a different Gameface version, check its requirements before replacing it.
Keep `mods/configs/battle_conquest/` to preserve your account link, pending
reports and display preferences. Restart the game after updating.

## In the garage

- Choose an objective to see official progress and separately labelled mod
  estimates. Use **Compact** for a smaller card or **Details** for the
  comparison window.
- Open the site with the globe button on the card or **Site** in the detailed
  window. Your battle history and the option to revoke access are on the
  [mod page](https://battle-conquest.eu/my-mod).
- With a supported mod settings menu installed, you can pause sending, check
  the queue, unlink the account and toggle each display. The garage
  notification can link the account and restore hidden displays.

Battle reports contain the battle ID, mode, time, outcome and your own account
and performance data. The mod keeps pending reports and preferences separate
for each account and sends only the signed-in account's reports.
See the [API contract](https://github.com/Battle-Conquest/Battle-Conquest/blob/main/docs/mod-battles-api.md)
and [account data guide](OWNER-ISOLATION.md).

## Development

The client runs Python 2.7 and the build tools require Python 3.10+.
Install the development bootstrap to reload `src/` on edits.

```bash
python3 tools/install_dev.py --game "C:/Games/World_of_Tanks_EU"
python2.7 -B tools/selftest.py
python3 -B -m unittest discover -s tools -p 'test_*.py'
```

For browser checks, use Node.js 20+ with Playwright and its Chromium browser.
Run `node tools/test_garage_card.mjs` or the relevant `tools/test_garage_*.mjs`
script. Set `BC_PLAYWRIGHT_MODULE` and `PLAYWRIGHT_BROWSERS_PATH` for a custom
installation. Check rendering and input in World of Tanks.

See [Contributing](CONTRIBUTING.md), the [release guide](RELEASING.md), the
[changelog](CHANGELOG.md), [local diagnostics](DIAGNOSTIC.md) and the
[private catalogue tester](TESTER-CATALOGUE.md).

## License

[AGPL-3.0](LICENSE). See [NOTICE](NOTICE) for attribution and dependency licences.
