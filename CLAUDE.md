# RadarRevente

Robot Python (Crawlee) à usage personnel. Hamza n'est pas développeur : réponds en français, avec des mots simples.

## Commandes

- Tests : `.venv/bin/python -m pytest -q`
- Essai réel et court : `RADAR_BASE=sqlite:////tmp/essai.db .venv/bin/radar collecter lidl --pages 5`

## Organisation

- `radar/modeles.py` : `Offre`, le format commun ; prix en centimes entiers
- `radar/moteur.py` : collecte ; `radar/sources/` : un site = une classe
- `radar/base.py` : SQLite via SQLAlchemy Core, dates en UTC
- `radar/calcul.py`, `radar/top.py` : marge, note, classement
- `radar/imports.py`, `radar/telegram.py`, `radar/cli.py`
- `radar/web/` : site (Flask) avec mot de passe ; il écoute sur 127.0.0.1, Caddy ajoute le https

## Règles

- Le robot donne son vrai nom, respecte robots.txt, lit une page à la fois et s'arrête au premier refus.
- Ne jamais inventer un prix de revente : `vendu`, `estime`, ou inconnu et donc sans note.
- Une mise à prix d'enchère n'est pas un prix d'achat.
- Aucune donnée sur les vendeurs. Aucun secret dans le dépôt : ils vont dans `.env`.
- Toutes les catégories : ne pas imposer de niche.
- Pas de sudo ; rester dans ce dossier. Une tâche planifiée demande l'accord de Hamza.
- Travailler sur une branche et livrer par pull request, sans fusionner.

Prochaine mission : `docs/feuille-de-route.md`.
