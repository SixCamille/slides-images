# Visuels pour les slides

Galerie privée d’illustrations et de captures d’écran. Le connecteur MCP dédié fournit `get_image_rules`, `list_images`, `search_images`, `upload_image`, `import_image`, `get_image`, `update_image` et `delete_image`, et distribue [slide-image](SKILLS/slide-image/SKILL.md) via SEP-2640.

Le dossier `SKILLS/slide-image` reste la source unique du skill métier et vit avec le serveur MCP. Son manifeste SEP-2640 énumère et signe tous ses fichiers, y compris les métadonnées d’interface `agents/openai.yaml` et les ressources de `assets/`. Chaque fichier est exposé sous une URI sœur `skill://slide-image/...` et reste lisible avec `resources/read`. `get_image_rules` fournit en plus les instructions complètes aux clients qui n’activent pas l’extension SEP-2640, sans maintenir une seconde copie du skill.

## Démarrage local

Python 3.11+, Git et un environnement virtuel.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Renseigner le jeton généré et un mot de passe distinct dans `.env`, puis lancer.

```sh
set -a
. ./.env
set +a
uvicorn app:create_app --factory --host 127.0.0.1 --no-access-log
```

Ouvrir `http://127.0.0.1:8000` et saisir l’identifiant et le mot de passe de la galerie. Le MCP est à l’adresse `http://127.0.0.1:8000/mcp/<jeton>`. Les originaux renvoyés par la recherche demandent les identifiants de la galerie.

L’import accepte PNG, JPEG et WebP fixes jusqu’à 12 Mio par fichier. Pour un lot, le titre vient de chaque nom de fichier et les autres métadonnées sont communes. Un fichier identique conserve son URL et ses métadonnées. Pour utiliser un original dans un éditeur de slides, télécharger le fichier depuis sa fiche.

L’outil MCP `get_image_rules` retourne le contenu complet et à jour du skill avant une génération. `upload_image` reçoit directement le véritable fichier généré ou joint dans ChatGPT grâce au paramètre fichier `openai/fileParams`; son schéma expose l’objet fichier attendu (`download_url`, `file_id`, `mime_type` et `file_name`). `import_image` reste disponible comme solution de repli Base64. `list_images` parcourt la galerie, `get_image` renvoie les métadonnées et le contenu du fichier, `update_image` modifie uniquement les métadonnées et `delete_image` supprime définitivement une entrée avec ses fichiers. Remplacer le fichier revient à envoyer un nouveau visuel, avec un nouvel identifiant.

## Développement MCP

Les bonnes pratiques MCP sont maintenues dans le dépôt autonome [mcp-best-practices](https://github.com/SixCamille/mcp-best-practices). Avant de modifier le serveur ou ses outils, sélectionner ce skill dans l’interface de Codex ou ChatGPT, ou l’invoquer avec `$mcp-best-practices`. Ce dépôt n’en embarque aucune copie.

```sh
python -m unittest discover -s tests
```

Voir [le déploiement OVH](docs/deploiement.md).
