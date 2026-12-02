# Visuels pour les slides

Galerie personnelle pour indexer les illustrations et les captures utilisées en cours. Le MCP dédié expose sept outils pour lister, chercher, ajouter, importer, lire, modifier et supprimer les visuels, et distribue le skill `slide-image` via SEP-2640.

- Python 3.11+, SQLite et fichiers sur disque. Interface HTML/CSS/JS native. Garder les dépendances limitées, ne pas maintenir de compatibilité ancienne sans demande explicite et privilégier le code lisible et partagé entre l’API web et le MCP.
- `gallery.py` contient le stockage et la recherche. `app.py` assemble le MCP et les routes web. `SKILLS/slide-image/SKILL.md` est la source unique des consignes de génération. Le skill transversal `mcp-best-practices` reste externe à ce dépôt.
- Installer avec `python -m pip install -r requirements.txt`. Vérifier avec `python -m unittest discover -s tests`. Pour lancer localement, suivre le README.
- Le code va dans Git. Les jetons, la base, les originaux et les sauvegardes restent hors du dépôt. Vérifier un import, une recherche et le manifeste SEP-2640 avant de livrer une modification du parcours.
- Pour tout travail sur le serveur MCP ou ses outils, sélectionner ou invoquer `$mcp-best-practices` depuis l’interface de skills de Codex ou ChatGPT. Ne pas en créer de copie dans ce dépôt. Tester chaque outil modifié avec un cas valide et une erreur pertinente, vérifier les annotations réellement exposées par `tools/list`, puis contrôler le MCP public après déploiement.
- Suivre `git.md` pour Git et `docs/deploiement.md` pour OVH. Éviter les tirets cadratins dans les textes du projet.
