---
name: slide-image
description: Rechercher, générer, retoucher ou publier une illustration de diapositive dans le style habituel de Camille, en papier découpé minimaliste sur fond transparent. Utiliser quand MCP Images Slides est sélectionné et que la demande porte sur un objet, une illustration, une image existante ou ce style habituel.
---

# Slide Image

## Galerie

Quand la demande ne précise aucune action, y compris si elle contient seulement un nom d’objet ou une description de visuel, rechercher d’abord l’image demandée ou un équivalent pertinent avec `search_images`. Si la recherche retourne au moins un résultat pertinent, utiliser le meilleur visuel existant et ne pas générer. Si elle ne retourne aucun résultat pertinent, créer l’illustration puis la publier dans la bibliothèque selon le parcours ci-dessous. Ne pas demander de validation intermédiaire.

Une action explicitement demandée reste prioritaire. Pour une recherche seule, utiliser `search_images` sans déclencher de génération. Utiliser `list_images` pour parcourir les ajouts récents, `get_image` pour examiner une entrée et son contenu, et `update_image` pour corriger ses métadonnées. Appeler `delete_image` uniquement quand Camille demande explicitement de supprimer un visuel.

Toute demande explicite de création ou de retouche, ainsi que l’absence de résultat pertinent dans le parcours par défaut, déclenche la création puis la publication. Appeler d’abord `get_image_rules`, puis utiliser le générateur natif d’images du client en appliquant toutes les règles ci-dessous. Ne jamais remplacer cette génération par du SVG, du dessin Python, du JavaScript, du Canvas ou une image trouvée sur Internet.

Après génération, appeler `upload_image` avec le véritable fichier produit, un titre descriptif, le type `illustration`, une description, des tags pertinents, le style, le sujet et la source. Utiliser `import_image` en Base64 seulement si le client ne prend pas en charge les paramètres fichier mais que les données binaires sont accessibles. Vérifier la réussite de la publication et retourner l’URL hébergée. Ne pas demander de validation intermédiaire, sauf demande explicite de Camille.

Si Camille demande explicitement de créer sans publier, s’arrêter après la génération. Si la génération ou le transfert du véritable fichier est impossible, signaler le blocage sans produire ni importer de visuel de substitution.

## Direction artistique

- Transformer l'idée en un objet, un personnage ou une action lisible d'un coup d'œil. Regrouper les éléments d'une scène autour d'un seul point focal. Garder une marge transparente autour du sujet et adapter l'orientation à la place disponible sur la diapo.
- Construire le sujet avec de grandes formes de papier ou de carton mat, découpées et superposées. Rendre visibles le grain fin, les bords découpés et les petites ombres de contact entre les couches. Si un effet clay est demandé, l'exprimer par un léger arrondi des bords. Garder la matière papier dominante.
- Adapter la palette au sujet et à la diapo. Employer des pastels pour un rendu doux, un camaïeu pour une silhouette simple ou plusieurs couleurs franches quand elles aident à distinguer des éléments. Réserver les visages et le style kawaii aux demandes qui s'y prêtent.
- Générer directement avec l'outil d'image et activer explicitement `transparent_background: true`. Demander un PNG avec canal alpha, un sujet isolé, sans décor, sol, halo, cadre, damier imprimé ni texte ajouté. Garder les ombres au contact des couches de papier.
- Vérifier la lisibilité en petit et la propreté du détourage, y compris les ouvertures internes du sujet. Vérifier le canal alpha si le fichier est accessible. En retouche, conserver la composition et les choix déjà demandés, puis modifier le point indiqué. Pour "plus paper", accentuer les découpes et les couches tout en réduisant le volume sculpté.

Exemples de composition tirés des créations de Camille. Pour une loupe, quelques anneaux superposés et un manche suffisent à reconnaître l'objet. Pour un dauphin, une silhouette en diagonale et trois tons de bleu donnent du mouvement. Pour une scène de grappin, laisser de l'air autour de la figurine soulevée et regrouper les autres en dessous. Reprendre ces principes de composition pour le nouveau sujet.
