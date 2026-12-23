# Installation sur le serveur

Rien ici ne demande sudo.

## 1. Installer

```bash
cd ~/radar-revente
python3 -m venv .venv
.venv/bin/pip install -e .
```

## 2. Relier Telegram (facultatif, mis de côté pour l'instant)

Sans Telegram, `.venv/bin/radar top` affiche le top 10 à l'écran.

1. Dans Telegram, ouvre **@BotFather**, envoie `/newbot` et suis les questions. Il te donne un jeton.
2. Sur le serveur : `cp .env.exemple .env && chmod 600 .env && nano .env`
3. Colle le jeton après `TELEGRAM_JETON=`. Ne l'envoie à personne, et ne le colle pas dans une conversation.
4. Dans Telegram, envoie « bonjour » à ton robot.
5. `.venv/bin/radar telegram-chat` affiche la ligne `TELEGRAM_CHAT_ID=…` à recopier dans `.env`.
6. `.venv/bin/radar telegram-test` doit t'envoyer un message.

## 3. Lancer chaque matin

À activer seulement quand tu es d'accord, avec `crontab -e` :

```cron
0 5 * * * cd $HOME/radar-revente && .venv/bin/radar collecter >> donnees/radar.log 2>&1
0 8 * * * cd $HOME/radar-revente && .venv/bin/radar top --envoyer >> donnees/radar.log 2>&1
```

La deuxième ligne sert seulement si Telegram est relié.

Le serveur est à l'heure de Paris. Avec les réglages de départ, chaque source prend au plus 20 minutes environ, l'une après l'autre.

## Passer à PostgreSQL plus tard

Installer un pilote (`.venv/bin/pip install psycopg`), puis mettre l'adresse de la base dans `RADAR_BASE` du fichier `.env`, par exemple `postgresql+psycopg://…`. Les données SQLite ne sont pas copiées automatiquement.
