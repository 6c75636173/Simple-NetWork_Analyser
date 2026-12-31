# Publier une version

Tout est automatique : GitHub lance les tests, construit l'exe sous Windows, vérifie qu'il démarre, puis publie la version si son numéro est nouveau ([`publier.yml`](.github/workflows/publier.yml)).

## À chaque version

1. Changer `VERSION` dans `app.py`.
2. Ajouter une section en haut de `CHANGELOG.md`, avec **le même numéro**.
3. Envoyer sur `main`.

La version apparaît quelques minutes plus tard dans les [Releases](https://github.com/6c75636173/Simple-NetWork_Analyser/releases), avec `NetScope-vX.Y.Z-windows.exe` et `SHA256SUMS.txt`. Les utilisateurs la voient avec « Rechercher une mise à jour ».

Sans nouveau numéro, rien n'est publié : seuls les tests tournent.

## En cas d'échec

Le détail est dans l'onglet **Actions** du dépôt. Corriger, puis envoyer à nouveau sur `main` : il n'y a rien à supprimer.

## Avant d'envoyer

`git status` ne doit lister aucun fichier `data/*.json` personnel. Seul `data/oui.json` est versionné.

Pour essayer l'exe sur son PC avant de publier : `build_exe.bat`.
