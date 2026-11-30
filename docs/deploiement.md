# Déploiement sur le VPS OVH

Vérifier la distribution, la version de Python, l’espace libre et la configuration HTTPS en place. Prévoir un sous-domaine dédié. Faire le premier déploiement par SSH depuis un commit GitHub identifié, avec une clé de déploiement GitHub en lecture seule. L’exemple utilise Nginx sur Debian 12.

1. Cloner le dépôt privé sous `/opt/slide-gallery`, vérifier le commit et y installer l’environnement virtuel avec les dépendances du README.
2. Créer un compte système `slide-gallery` sans shell et un répertoire `/var/lib/slide-gallery` accessible uniquement à ce compte. Le processus doit pouvoir lire le code, l’environnement virtuel et le skill.
3. Créer `/etc/slide-gallery.env` en mode `0600` pour root. Partir de `.env.example`, mettre l’origine HTTPS dans `GALLERY_URL`, `/var/lib/slide-gallery` dans `GALLERY_DATA` et définir deux secrets distincts. Ne jamais transmettre l’URL MCP via un canal public.
4. Installer cette unité sous `/etc/systemd/system/slide-gallery.service`.

```ini
[Unit]
Description=Galerie de visuels pour les slides
After=network.target

[Service]
User=slide-gallery
Group=slide-gallery
WorkingDirectory=/opt/slide-gallery
EnvironmentFile=/etc/slide-gallery.env
ExecStart=/opt/slide-gallery/.venv/bin/uvicorn app:create_app --factory --host 127.0.0.1 --port 8102 --no-access-log
Restart=on-failure
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
```

5. Dans le bloc HTTPS du sous-domaine, désactiver la journalisation des requêtes et erreurs contenant les chemins MCP au niveau du proxy. Ne pas réécrire `Host`. Si un autre frontal précède Nginx, y appliquer le même réglage avant d’utiliser le jeton.

```nginx
access_log off;
error_log /dev/null crit;
client_max_body_size 18m;

location / {
    proxy_pass http://127.0.0.1:8102;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;
}
```

6. Exécuter `nginx -t`, recharger Nginx, puis lancer `systemctl daemon-reload` et `systemctl enable --now slide-gallery`. Vérifier la page protégée, un import, l’URL d’un original, puis la recherche, l’import, la lecture et la mise à jour MCP depuis l’extérieur. La limite de 18 Mio laisse passer l’encodage Base64 d’un original de 12 Mio. Tester une URL MCP avec un jeton factice et examiner les journaux pour vérifier que cette valeur n’y figure pas.
7. Pour mettre à jour, prendre une sauvegarde, récupérer le commit voulu, installer ses dépendances et redémarrer le service. En cas de régression applicative, revenir au dernier commit validé et redémarrer. Pour changer le jeton MCP, modifier le fichier d’environnement, redémarrer, puis remplacer l’URL dans les clients.

## Sauvegarde et restauration

Arrêter le service pendant la copie afin de sauvegarder ensemble SQLite et les fichiers. Placer l’archive avec des permissions privées, en conserver une copie hors VPS et relancer le service même si la copie échoue.

```sh
sudo sh -eu -c '
  umask 077
  systemctl stop slide-gallery
  trap "systemctl start slide-gallery" EXIT
  tar -C /var/lib -czf "/var/backups/slide-gallery-$(date +%Y%m%d-%H%M%S).tar.gz" slide-gallery
'
```

Pour tester la restauration, extraire l’archive dans un répertoire temporaire privé. Démarrer une instance locale sans trafic externe avec `GALLERY_DATA` pointant vers le répertoire extrait, puis vérifier une recherche, une miniature et le téléchargement d’un original. Pour une restauration réelle, arrêter le service, conserver l’ancien répertoire à part, restaurer la copie vérifiée à son emplacement, réattribuer les droits au compte système et relancer le service.
