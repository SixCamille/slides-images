---
name: mcp-best-practices
description: Concevoir, modifier, auditer, tester ou déployer un serveur MCP ou un plugin qui expose des outils MCP. Utiliser pour vérifier les schémas, annotations, résultats, notifications et rafraîchissements côté client.
---

# Bonnes pratiques MCP

Appliquer cette checklist à toute création ou modification d'outil MCP. Consulter la documentation officielle du SDK et du client ciblé quand leur comportement peut avoir évolué.

## Contrat des outils

- Donner à chaque outil un nom stable, une description orientée vers le résultat et un schéma aussi étroit que possible.
- Déclarer explicitement les annotations adaptées. Une lecture utilise `readOnlyHint: true`. Une suppression ou une action irréversible utilise `destructiveHint: true`. Renseigner `idempotentHint` et `openWorldHint` selon le comportement réel.
- Ne pas traiter les annotations comme un contrôle d'accès. Valider les entrées, authentifier les appels et appliquer les autorisations côté serveur.
- Retourner un résultat structuré stable. Quand un contenu texte, image ou fichier est utile au modèle, le fournir aussi dans `content` avec le type MIME exact.
- Employer des erreurs MCP explicites pour les entrées invalides et les ressources inconnues. Ne pas exposer de secrets ni de détails internes inutiles.

## Changements et découverte

- Après une modification, inspecter `tools/list` et vérifier le nom, la description, le schéma et les annotations réellement servis.
- Si le serveur garde des connexions actives et prend en charge les changements dynamiques, annoncer `tools.listChanged` et envoyer `notifications/tools/list_changed`. Ne pas supposer que cette notification met à jour un catalogue approuvé par le client.
- Pour ChatGPT ou Codex, déployer ou redémarrer le serveur, puis utiliser Refresh ou Rescan dans la connexion quand le client conserve un instantané. Démarrer ensuite une nouvelle conversation pour vérifier la nouvelle liste. Si `Use dynamic tools` est disponible, vérifier sa politique d'activation des nouveaux outils.
- Une modification incompatible de schéma nécessite toujours un rafraîchissement et une nouvelle validation côté client.

## Vérification avant livraison

- Tester au minimum `initialize`, `tools/list` et chaque outil modifié, avec un cas valide et un cas d'erreur pertinent.
- Vérifier le classement lecture ou écriture affiché par le client, pas seulement la présence de l'outil.
- Tester l'authentification, les limites de taille, les types MIME et l'absence de secrets dans les réponses et journaux.
- Pour un serveur qui distribue des ressources, prompts ou skills, vérifier aussi leur manifeste, leurs empreintes et leur lecture.
- Après déploiement, vérifier le commit actif, l'état du service et le MCP public. Ne conclure qu'après un appel réel au serveur déployé.

Références : [spécification MCP](https://modelcontextprotocol.io/specification/), [serveur MCP pour les plugins OpenAI](https://developers.openai.com/plugins/build/mcp-server), [connexion et rafraîchissement ChatGPT](https://developers.openai.com/plugins/deploy/connect-chatgpt).
