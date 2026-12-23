# Sources

## Lues par le robot

| Source | Lu | Code-barres | Limites |
|---|---|---|---|
| Lidl | Prix, stock en ligne | Souvent | Environ 10 800 fiches, lues par tranches |
| Stokomani | Prix, prix barré, stock en ligne | Oui | |
| GiFi | Prix, stock en ligne | Non | Plusieurs milliers de fiches, lues par tranches |
| B&M | Prix, prix barré | Non | Première page de chaque rayon : robots.txt interdit les suivantes |
| Bonial | Dates des catalogues | Non | Pas de prix ; son lecteur est interdit aux robots |
| Promocatalogues | Promotions avec prix | Non | Première page de chaque liste, pour la même raison que B&M |
| Telegram | Bons plans de canaux publics | Non | Canal PrixaFr au départ ; d'autres s'ajoutent dans `reglages.toml` |
| Stocklear | Lots : mise à prix | Non | Hors TVA ; hors top 10 |
| Moniteur des ventes | Enchères : mise à prix | Non | Première page de chaque rayon ; hors top 10 |
| Agorastore | Enchères : prix de départ ou en cours | Non | Première page de chaque rayon ; hors TVA et frais ; hors top 10 |

Aucune ne donne le stock en magasin.

Pour les grands catalogues, chaque passage lit d'abord les produits dont tu as donné un prix de revente, puis les jamais lus, puis les plus anciens.

## Quand une source refuse

- **Refus** (accès interdit, page de vérification) : le robot s'arrête aussitôt et ne relit plus la source. `radar reactiver <source>` la relance si la situation a changé.
- **Pause** (le site demande de ralentir, ou est en panne) : nouvel essai au passage suivant.
- **Erreur** : la page a sans doute changé, il faut corriger le module.

`radar etat` montre l'état de chaque source.

## Sans module

Ces sites ont refusé le robot ou interdisent les robots. Leur voie officielle ou manuelle est dans la [feuille de route](feuille-de-route.md).
