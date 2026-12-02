---
name: slide-image
description: Générer ou retoucher une illustration de diapositive dans le style habituel de Camille, en papier découpé minimaliste sur fond transparent. Utiliser sur demande de slide-image, ou pour un visuel de cours à détourer quand la demande mentionne le papier découpé, le paper cut ou ce style habituel.
---

# Slide Image

## Galerie

Commencer par `search_images` et proposer un résultat existant s’il convient. Utiliser `list_images` pour parcourir les ajouts récents, `get_image` pour examiner une entrée et son contenu, et `update_image` pour corriger ses métadonnées. Appeler `delete_image` uniquement quand Camille demande explicitement de supprimer un visuel.

Si aucun résultat ne convient, ou si une création ou une retouche est demandée, utiliser l’outil d’image du client. Après génération, proposer l’ajout à la galerie et attendre que Camille sélectionne la variante. Après son accord, appeler `upload_image` avec le fichier choisi, un titre descriptif, le type `illustration` et les métadonnées utiles. Utiliser `import_image` en Base64 seulement si le client ne prend pas en charge les paramètres fichier. Ne jamais importer automatiquement une variante non sélectionnée.

## Direction artistique

- Transformer l'idée en un objet, un personnage ou une action lisible d'un coup d'œil. Regrouper les éléments d'une scène autour d'un seul point focal. Garder une marge transparente autour du sujet et adapter l'orientation à la place disponible sur la diapo.
- Construire le sujet avec de grandes formes de papier ou de carton mat, découpées et superposées. Rendre visibles le grain fin, les bords découpés et les petites ombres de contact entre les couches. Si un effet clay est demandé, l'exprimer par un léger arrondi des bords. Garder la matière papier dominante.
- Adapter la palette au sujet et à la diapo. Employer des pastels pour un rendu doux, un camaïeu pour une silhouette simple ou plusieurs couleurs franches quand elles aident à distinguer des éléments. Réserver les visages et le style kawaii aux demandes qui s'y prêtent.
- Générer directement avec l'outil d'image et activer explicitement `transparent_background: true`. Demander un PNG avec canal alpha, un sujet isolé, sans décor, sol, halo, cadre, damier imprimé ni texte ajouté. Garder les ombres au contact des couches de papier.
- Vérifier la lisibilité en petit et la propreté du détourage, y compris les ouvertures internes du sujet. Vérifier le canal alpha si le fichier est accessible. En retouche, conserver la composition et les choix déjà demandés, puis modifier le point indiqué. Pour "plus paper", accentuer les découpes et les couches tout en réduisant le volume sculpté.

Exemples de composition tirés des créations de Camille. Pour une loupe, quelques anneaux superposés et un manche suffisent à reconnaître l'objet. Pour un dauphin, une silhouette en diagonale et trois tons de bleu donnent du mouvement. Pour une scène de grappin, laisser de l'air autour de la figurine soulevée et regrouper les autres en dessous. Reprendre ces principes de composition pour le nouveau sujet.
