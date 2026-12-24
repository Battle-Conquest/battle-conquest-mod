# Releases du mod

Les changements intégrés sur `main` alimentent une seule PR automatique,
`release/next`. **Sa fusion reste manuelle** et déclenche la construction,
les contrôles puis la publication GitHub d'une prérelease. La promotion en
stable et le marquage `Latest` sont manuels.

Les sources de cette procédure sont `.github/workflows/release-pr.yml`,
`.github/workflows/release.yml`, `tools/client_watch.py` et `tools/release_{pr,publish,state}.py`.
GitHub Actions gère la proposition et la publication ; aucun skill local
n'est nécessaire. L'ancienne procédure avec `tools/release.py` reste un secours
explicite, pas la voie normale.

- Une prérelease active est actualisée **avec le même numéro et le même statut**,
  en remplaçant ses fichiers et en déplaçant uniquement son tag sur le commit
  fusionné. Une prérelease active porte un numéro supérieur à la dernière stable.
- Sans prérelease active, GitHub Actions propose une nouvelle prérelease avec
  un incrément **patch** sur la version stable la plus élevée, même si les
  changements comprennent des fonctionnalités.
- Pour choisir le numéro, renseigner `prerelease_version` en lançant
  manuellement **Mod release proposal** sur `main`. Choisir un numéro supérieur
  à la dernière stable. La PR `release/next` conserve ce choix à chaque
  actualisation.
- Les releases stables et leurs tags ne sont jamais remplacés. Plusieurs
  préreleases actives, une version ambiguë ou un brouillon manuel occupant le
  numéro prévu bloquent la proposition, sans choisir une autre version.

## Changements qui déclenchent une proposition

À cible WoT inchangée, le workflow compare le commit du tag de référence à
`HEAD`. Le tag est celui de la prérelease active ou de la stable sélectionnée.
Un ajout, une modification, une suppression ou un renommage déclenche une
proposition s'il reste un écart sur un fichier livré dans le ZIP.

- Code et ressources sous `src/battle_conquest/` et `res/`, dont les
  traductions, le JavaScript et le CSS. Le paquet exclut les caches et
  `local_settings.py` de `src/battle_conquest/`.
- Entrée publiée `dev/mod_battle_conquest.py.in`.
- Dépendance `vendor/openwg/net.openwg.gameface_*.wotmod` et licence
  `vendor/openwg/LICENSE-gameface`.

Le changelog, le plan seul, la documentation, les tests, le bootstrap de
développement, la variante privée `tester/` et les outils d'automatisation
peuvent évoluer sans déclencher de build. Si aucun écart livré ne subsiste
et que la cible WoT reste la même, le workflow s'arrête avant l'actualisation
de la PR. Si un écart livré subsiste, le plan fige le SHA courant de `main`.

## Changement de version WoT EU

Toutes les six heures, à la minute 17 (UTC), **Mod release proposal** lance
`tools/release_pr.py --check-wot`. Il compare le dossier `mods/<version>/`
du paquet Battle-Conquest dans le ZIP de la stable GitHub **Latest** aux
versions du [miroir EU](https://raw.githubusercontent.com/izeberg/wot-src/EU/sources/paths.xml)
et de [WGMods](https://wgmods.net/). Une seule source lisible suffit.
Si les deux divergent, si aucune ne répond ou si le ZIP est invalide,
le contrôle échoue sans modifier la PR. Le prochain passage réessaie.

Une version WoT supérieure à celle de Latest suffit à proposer une prérelease,
même sans nouveau commit. Si le build actif, `main` ou la PR visent déjà
ce dossier ou un plus récent, la surveillance ne fait rien. La PR unique
`release/next` conserve le numéro de prérelease selon les règles ci-dessus.
Les pushes sur `main` conservent aussi la cible proposée, sans interroger les
sources WoT. La fusion manuelle reste nécessaire pour publier.

Le champ `game_version` du plan fixe `GAME_VERSION` dans `tools/build_release.py`
pour le ZIP, les métadonnées du mod et le reçu. Les plans antérieurs à ce
champ conservent la cible de transition `2.4.2.1`. Ne pas modifier le plan déjà
fusionné pour changer de dossier car son empreinte sert à vérifier la publication.

La première commande lance le contrôle sur GitHub. La seconde le simule en
lecture seule sur une copie locale de `main` avec ses tags.

```bash
gh workflow run release-pr.yml --repo Battle-Conquest/battle-conquest-mod --ref main -f check_wot=true
python3 -B tools/release_pr.py --check-wot --dry-run
```

### Déplacement manuel en attendant la validation

Après une mise à jour du jeu, le joueur déplace le `.wotmod` du mod et le dossier
partagé `net.openwg/` dans le dossier `mods/<version courante>/`, jeu fermé,
en conservant les chemins relatifs. Il laisse `mods/configs/battle_conquest/`
en place et ne conserve qu'un paquet Battle-Conquest. Ce déplacement ne garantit
pas la compatibilité avec une éventuelle modification des API du jeu.

## Activer l'automatisation

La politique de l'organisation doit d'abord autoriser la création de PR par
Actions : un administrateur l'active dans **Organization settings → Actions →
General → Workflow permissions → Allow GitHub Actions to create and approve
pull requests**. Tant que cette politique l'interdit, l'API du dépôt répond
`409 Conflict` et aucun réglage local au dépôt ne peut la contourner. La
modification par API de cette politique nécessite notamment le scope
`admin:org` avec un jeton classique ; sinon, utiliser l'interface GitHub.

Dans **Settings → Actions → General → Workflow permissions**, activer
**Allow GitHub Actions to create and approve pull requests**. Les workflows
demandent explicitement `contents: write`, `pull-requests: write` pour la
proposition et `actions: write` pour relancer la proposition après publication.
Aucun PAT ni secret supplémentaire n'est nécessaire.
La permission peut également être configurée avec :

```bash
gh api repos/Battle-Conquest/battle-conquest-mod/actions/permissions/workflow \
  --method PUT -F can_approve_pull_request_reviews=true
```

Après fusion du changement installant les workflows, **Mod release proposal**
réagit aux pushes sur `main`. Pour reprendre une proposition manuellement :

```bash
gh workflow run release-pr.yml --repo Battle-Conquest/battle-conquest-mod --ref main
```

Pour choisir, par exemple, `1.4.0` comme prochaine prérelease :

```bash
gh workflow run release-pr.yml --repo Battle-Conquest/battle-conquest-mod --ref main \
  -f prerelease_version=1.4.0
```

La création ou l'actualisation d'une PR par `GITHUB_TOKEN` peut demander une
approbation manuelle des workflows selon la politique GitHub. La publication
exécute de toute façon ses propres tests avant toute modification des fichiers
distribués. Voir les [règles GitHub de déclenchement](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).
Les deux workflows sont désactivés sur les forks.

## Relire, tester et fusionner

La PR contient `.github/release-plan.json` et `CHANGELOG.md`. Le plan fige la
version, le statut de test, les sources et la release de départ. Le bot ne
fusionne aucune PR. Les changements suivants de `main` actualisent la même PR
si les critères de proposition restent remplis.
Sa description conserve les notes et cases utilisateur hors de la section
marquée ; les notes du changelog sont régénérées depuis `main`, donc les retouches
propres à la branche de release doivent être faites juste avant la fusion.

Avant de promouvoir une version en stable, effectuer la recette sur le ZIP
publié en prérelease. Vérifier la liaison, le panneau du garage, une bataille
prise en charge et sa réception unique sur le site.

Une prérelease représente un test en cours. Chaque actualisation impose de
**télécharger de nouveau le ZIP**, même si son numéro est identique ; les alertes
du mod fondées sur les numéros ne distinguent pas ces reconstructions. Refaire
la recette pertinente sur ce ZIP. Actualiser la note GitHub avec le commit et le
SHA-256 du ZIP indiqués par le reçu `release-build.json` courant et les points à
recetter. Les détails des builds successifs servent à la recette.

### Promouvoir une prérelease

Après acceptation du ZIP courant, réécrire la section de la version dans
`CHANGELOG.md` en anglais. Présenter une seule fois les fonctionnalités,
corrections, conditions d'utilisation et instructions d'installation qui
s'appliquent à la version livrée. Retirer de cette section les états successifs
de la prérelease, les rappels de nouveau téléchargement entre builds et les
détails de recette.

Copier cette section dans un fichier de notes et remplacer le texte GitHub dans
la même opération que le passage en stable, en conservant le tag et les
fichiers du build validé.

```bash
gh release edit vX.Y.Z --repo Battle-Conquest/battle-conquest-mod \
  --notes-file release-notes.md --prerelease=false --latest
```

Une promotion intervenue pendant la revue bloque une ancienne proposition qui
aurait remplacé cette prérelease : la stable validée reste protégée. Relancer
la proposition pour recalculer la suite.

## Construction et reprise après échec

**Mod release** démarre après la fusion manuelle de `release/next`. Il extrait
le commit fusionné et exige un plan de prérelease, y compris lors d'une reprise
manuelle. Il vérifie que le commit appartient à `main` et que les sources
correspondent à la proposition, puis lance les tests Python 3, les selftests
Python 2.7, la construction et le contrôle du `.wotmod` compilé. Python 2.7.18
s'exécute dans un conteneur sans réseau, avec les sources en lecture seule.

Les deux fichiers distribués sont :

```text
eu.battle-conquest_X.Y.Z.wotmod
battle-conquest-mod_X.Y.Z.zip
```

Le ZIP est l'installation complète et le fichier à soumettre à WGMods.
Le `.wotmod` autonome ne contient pas OpenWG : sans cette dépendance, la carte
intégrée est indisponible et la fenêtre détaillée sert de secours. La construction
et les deux voies de publication vérifient le ZIP : paquet du mod identique au
fichier autonome, OpenWG Gameface 1.2.2 épinglé par SHA-256, module Python,
bibliothèques JavaScript, imports de la carte et licence. Un contrôle en échec
bloque la publication avant toute modification des tags ou des releases.

Un reçu `release-build.json` consigne le plan, le commit, le dossier WoT et les
SHA-256 des fichiers. Il est joint après les autres fichiers. Une première
publication reste en brouillon jusqu'à la fin des envois. Une prérelease déjà
publiée peut être momentanément incomplète pendant le remplacement de ses fichiers.

Après publication, une nouvelle proposition est demandée sur `main` pour
reprendre les changements éventuellement arrivés pendant les envois. Une
reprise d'un plan déjà terminé redemande également cette proposition sans
reconstruire ni remplacer les fichiers. Le reçu ne vaut validation que si son
commit correspond encore au tag ; un déplacement ultérieur du tag bloque
l'automatisation au lieu de masquer une incohérence entre sources et fichiers.

Une publication incomplète bloque la prochaine proposition. Ne pas incrémenter
le numéro pour masquer cet échec : relancer **Mod release** pour le **même commit
de fusion**, depuis la branche `main` :

```bash
gh workflow run release.yml --repo Battle-Conquest/battle-conquest-mod --ref main \
  -f commit=<SHA_COMPLET_DU_COMMIT_DE_FUSION>
```

La reprise complète la même version et ne publie pas une seconde fois un plan
déjà terminé. Un tag déplacé hors de cette opération, une release promue ou une
PR fusionnée avec des sources devenues différentes font échouer la publication
avant remplacement des fichiers. Résoudre cet état explicitement ; ne pas forcer
un tag stable ni supprimer le plan fusionné pour débloquer le bot.

Si la publication est bloquée avant d'avoir démarré, préparer un nouveau plan
à relire et à fusionner manuellement. C'est aussi la procédure pour un ancien
plan de release stable dont la publication est encore en attente.

```bash
gh workflow run release-pr.yml --repo Battle-Conquest/battle-conquest-mod --ref main \
  -f replace_pending=true
```

Cette option vérifie que la publication n'a encore créé ni brouillon ni tag et
qu'elle n'a pas déplacé le tag d'une prérelease. Si les envois ont déjà
commencé, reprendre le plan de prérelease d'origine. Pour un ancien plan
stable déjà commencé, résoudre manuellement le brouillon ou le tag créé avant
de préparer une prérelease.
La reprise d'un plan obsolète conserve le numéro choisi via
`prerelease_version`. Un numéro patch choisi automatiquement est recalculé
si la version stable de départ a changé.
Si l'écart de paquet est vide, la reprise vérifie dans le ZIP de la release
de référence que le dossier WoT du plan est encore à livrer. Si ce dossier
est déjà livré, le plan reste en attente et bloque les propositions
déclenchées par les pushes et la surveillance planifiée.

Dès qu'un changement livrable arrive sur `main`, relancer la commande
ci-dessus avec `replace_pending=true`. Si un dossier WoT EU plus récent devient
disponible, lancer le contrôle manuel avec les deux options activées.

```bash
gh workflow run release-pr.yml --repo Battle-Conquest/battle-conquest-mod --ref main \
  -f replace_pending=true -f check_wot=true
```

Pendant qu'un plan est en attente de publication, une nouvelle demande explicite
de prérelease doit être relancée après résolution du plan en cours.

## Vérifications locales et procédure manuelle

Python 3.10+, Python 2.7 et `gh` authentifié sont nécessaires hors Actions.

Prévisualiser depuis un worktree propre des sources `origin/main` à proposer,
après récupération des tags. Le `--dry-run` lit l'état GitHub ; il ne lance
ni construction ni publication. Sur ce serveur, l'interpréteur Python 2.7 est
disponible à `~/.local/bin/python2.7`.

```bash
git fetch origin main --tags
python3 -B tools/release_pr.py --dry-run
python3 -B -m unittest discover -s tools -p 'test_*.py'
python2.7 -B tools/selftest.py
python3 tools/build_release.py --version X.Y.Z --python27 /chemin/vers/python2.7
python2.7 -B tools/release_check.py dist/eu.battle-conquest_X.Y.Z.wotmod
game_version=$(cd tools && python3 -B -c 'from build_release import GAME_VERSION; print(GAME_VERSION)')
python3 -B tools/bundle_check.py dist/battle-conquest-mod_X.Y.Z.zip dist/eu.battle-conquest_X.Y.Z.wotmod --game-version "$game_version"
```

La prévisualisation ne modifie aucun fichier ni GitHub. Le script historique
`tools/release.py` reste disponible comme procédure interactive exceptionnelle
avec brouillon ; il conserve son ancien calcul (`feat` → mineure, sinon patch).
Ne pas l'utiliser pendant une livraison automatisée. La soumission à WGMods
reste manuelle ; suivre [CONTRIBUTING.md](CONTRIBUTING.md#versions-and-releases).
Une publication GitHub ne vaut pas approbation par Wargaming.

Après un push ou une mise à jour de PR, ne pas consulter ni attendre la CI :
le mainteneur la vérifie manuellement. Les tests locaux et leurs limites doivent
être indiqués dans la PR. Cette règle n'empêche pas les workflows de lancer
leurs propres contrôles à la publication.

## WGMods submission

La soumission reste manuelle et utilise **le ZIP complet testé**, pas le seul
`.wotmod`. Le dossier indiqué ci-dessous doit correspondre à `GAME_VERSION` et
au client de recette ; après un changement WoT, refaire la recette du ZIP destiné
à la soumission avec les chemins adaptés.

```text
battle-conquest-mod_X.Y.Z.zip
├── mods/<game_version>/eu.battle-conquest_X.Y.Z.wotmod
├── mods/<game_version>/net.openwg/net.openwg.gameface_1.2.2.wotmod
└── LICENSE-openwg-gameface.txt
```

1. Exécuter `bundle_check.py` avec la commande ci-dessus et conserver son SHA-256.
   Installer ce ZIP sur un client propre, sans OpenWG préalable : vérifier la
   carte, ses actions, la liaison et la réception unique d'une bataille.
2. Tester une mise à jour avec OpenWG 1.2.2 déjà installé au chemin partagé :
   une seule copie de chaque paquet, liaison et configuration conservées dans
   `mods/configs/battle_conquest/`. Pour une autre version OpenWG, vérifier les
   exigences des autres mods avant remplacement ; ne pas activer deux versions.
3. Vérifier le secours sans dépendance et la restauration des panneaux compte
   et Twitch d'Unicum après masquage, réaffichage et retrait du mod, aux trois
   résolutions de l'[issue #56](https://github.com/Battle-Conquest/battle-conquest-mod/issues/56).
4. Joindre le ZIP dont l'empreinte correspond au fichier testé. La description,
   le changelog et le [guide d'installation](README.md#install) accessibles depuis
   la soumission doivent annoncer OpenWG **inclus dans le ZIP**, préciser ces
   chemins, le redémarrage et la conservation de la configuration lors d'une mise à jour.
   Pour la nouvelle soumission liée à #106, vérifier que le changelog mentionne
   la suppression de l'installation et du rechargement à chaud depuis le garage,
   ainsi que le téléchargement sur WGMods et l'installation manuelle.
5. Attendre la décision de Wargaming avant de modifier la version approuvée
   affichée sur le site. Ne pas remplacer une release stable pour cette correction.
