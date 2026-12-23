# Marge et Flip Score

## Prix de revente

- **Vendu** : ventes conclues que tu as importées. Elles remplacent toujours les estimations du même canal.
- **Estimé** : affiché « ESTIMÉ », avec une note plus basse.
- **Inconnu** : ni marge, ni note, ni place dans le top 10. Le produit va dans `radar a-verifier`.

Le prix utilisé est prudent : le plus bas des relevés, ou le quart inférieur à partir de 4 relevés. Les relevés de plus de 180 jours sont ignorés.

## Marge nette

`prix de revente − commission − frais fixes − envoi − emballage − prix d'achat − livraison d'achat`

Les frais de `reglages.toml` sont ceux d'un vendeur **particulier**, relevés sur des sites tiers le 23 décembre 2026 : vérifie-les sur ton compte. Pour eBay, la gratuité daterait du 1er septembre 2026 ([JustGeek](https://www.justgeek.fr/ebay-supprime-frais-vente-particuliers-157677/)). Un compte professionnel paie d'autres frais, et l'achat-revente régulier est une activité à déclarer.

La marge est avant impôts et cotisations, sauf si tu remplis `cotisations_pct`.

## Note sur 100

| Critère | Points | Maximum atteint à |
|---|---|---|
| Gain | 35 | 30 € net (20) et 100 % du coût (15) |
| Vitesse | 30 | Vente immédiate ; divisé par deux tous les 14 jours ; 8 si inconnu |
| Fiabilité | 25 | 3 ventes conclues, la dernière de moins de 60 jours ; 5 si estimé |
| Capital | 10 | Coût proche de 0 € ; 0 point à partir de 300 € |

Ces seuils sont un point de départ, à ajuster avec tes vraies ventes.
