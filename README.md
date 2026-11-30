# Visuels pour les slides

Galerie privée d’illustrations et de captures d’écran. Le connecteur MCP dédié fournit `search_images`, `import_image`, `get_image` et `update_image`, et distribue [slide-image](SKILLS/slide-image/SKILL.md) via SEP-2640. Sur un client sans cette extension, installer le même dossier de skill localement et connecter le MCP.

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

L’outil MCP `import_image` reçoit le fichier sous forme de chaîne Base64 brute ou de data URI. `get_image` lit une entrée à partir de son identifiant SHA-256. `update_image` modifie uniquement ses métadonnées : remplacer le fichier revient à importer un nouveau visuel, avec un nouvel identifiant.

```sh
python -m unittest discover -s tests
```

Voir [le déploiement OVH](docs/deploiement.md).
