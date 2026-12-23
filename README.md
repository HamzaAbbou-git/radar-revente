# RadarRevente

Robot personnel qui repère des produits vendus sous leur prix de revente en France, et dit lesquels acheter, où les revendre et à quel prix.

## Démarrer

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/radar collecter lidl --pages 20   # lire quelques produits
.venv/bin/radar a-verifier --csv liste.csv  # produits sans prix de revente
# compléter canal, prix_revente et statut dans liste.csv, puis :
.venv/bin/radar importer-reventes liste.csv
.venv/bin/radar top
```

**Site web :** `.venv/bin/radar site`, puis voir [comment l'ouvrir](docs/site.md).

`radar --help` liste toutes les commandes. Tout se règle dans `reglages.toml`.

## Fiches

- [Installation sur le serveur et Telegram](docs/installation.md)
- [Site web](docs/site.md)
- [Sources lues et sources écartées](docs/sources.md)
- [Fichiers CSV](docs/imports-csv.md)
- [Marge et Flip Score](docs/calcul.md)
- [Ajouter une source](docs/ajouter-une-source.md)
- [Feuille de route](docs/feuille-de-route.md)
