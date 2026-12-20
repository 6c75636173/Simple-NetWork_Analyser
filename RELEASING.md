# Publier une release

Les releases sont construites automatiquement par GitHub Actions (`.github/workflows/release.yml`) quand tu pousses un tag.

## Une fois, avant la première publication

1. Remplace `GITHUB_REPO = "TON-PSEUDO/NetScope"` dans `app.py` par ton dépôt.
2. Remplace `TON-NOM` dans `LICENSE`.
3. Relis le code, lance les tests, construis et **teste l'exe** (`build_exe.bat`).
4. Vérifie ce qui sera publié : `git status` ne doit lister aucun fichier `data/*.json` personnel (seul `data/oui.json` est versionné).

## À chaque version

1. Change `VERSION` dans `app.py` (ex. `"1.1.0"`) et ajoute une section dans `CHANGELOG.md`.
2. Commit, puis crée et pousse le tag (le même numéro, précédé de `v`) :

```bash
git add -A
git commit -m "Version 1.1.0"
git push
git tag v1.1.0
git push origin v1.1.0
```

3. L'action vérifie que le tag correspond à `VERSION`, lance les tests, construit l'exe et publie la release avec
   `NetScope-v1.1.0-windows.exe`, le `.zip` et `SHA256SUMS.txt`.
4. Les utilisateurs voient la nouvelle version avec « Rechercher une mise à jour ».

Si l'action échoue, corrige, supprime le tag (`git tag -d v1.1.0 && git push origin :refs/tags/v1.1.0`) et recommence.

## Bonnes pratiques

- Dans les réglages du dépôt, active le blocage des pushs directs sur `main` et exige que la CI passe.
- Pour plus de sécurité, remplace les versions des actions (`@v4`, `@v5`, `@v2`) par l'empreinte de commit complète.
