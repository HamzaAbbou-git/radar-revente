# Fichiers CSV

Séparateur `;` ou `,`. Les fichiers d'Excel en français sont acceptés. Une ligne fausse est refusée avec son numéro ; les autres sont importées.

**Attention à Excel :** mets la colonne `ean` au format Texte, sinon il transforme le code en `8,00E+12`.

## Prix de revente : `radar importer-reventes fichier.csv`

| Colonne | Obligatoire | Exemple |
|---|---|---|
| `ean` | Oui, ou `cle` | `8000500349816` |
| `cle` | Si pas d'EAN | `gifi:000000000000014525` |
| `canal` | Oui | `vinted`, `leboncoin`, `ebay`, `amazon` |
| `prix_revente` | Oui | `24,90` |
| `statut` | Oui | `vendu` (vente conclue) ou `estime` |
| `date` | Non, sinon aujourd'hui | `23/12/2026` |
| `jours_vente` | Non | `4` |
| `note` | Non | |

Un prix d'annonce en ligne n'est pas une vente : mets `estime`.

Le plus simple : `radar a-verifier --csv liste.csv` prépare le fichier avec les produits déjà remplis. Complète les lignes qui t'intéressent, les autres sont ignorées.

## Prix d'achat : `radar importer-achats fichier.csv`

Obligatoires : `titre`, `prix`. Facultatives : `ean`, `url`, `source`, `ref`, `ancien_prix`, `en_stock` (oui ou non), `marque`, `categorie`, `enseigne`, `genre` (`neuf`, `bon_plan`, `catalogue`, `enchere`).

Un prix importé reste valable 3 jours, comme les autres (`fraicheur_jours`).
