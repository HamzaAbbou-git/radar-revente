# Ajouter une source

1. Vérifie que le site est lisible sans compte, et que son robots.txt le permet. S'il refuse, cherche sa voie officielle.
2. Dans `radar/sources/`, crée une classe `Source` avec :
   - `nom` (court, en minuscules) et `libelle` ;
   - `depart(options)` : les premières adresses ;
   - `lire(page)` : rend une `Lecture` avec `offres`, `liens` (listes à lire ensuite) et `fiches` (référence et adresse de chaque produit).
3. Ajoute la classe dans `toutes()` de `radar/sources/__init__.py`.
4. Ajoute un test dans `tests/test_sources.py` avec un petit extrait de la page.
5. Essaie : `radar collecter <nom> --pages 5`.

Le moteur s'occupe du rythme, de robots.txt, des refus et de l'enregistrement. Beaucoup de magasins publient leurs produits en JSON-LD : `offre_schema()` sait déjà le lire.
