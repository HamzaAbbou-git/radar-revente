# Site web

Le site montre le top 10, les produits à vérifier (avec la saisie du prix de revente), les enchères et l'état des sources. Il peut aussi lancer une collecte.

Il n'a pas de mot de passe : il n'est donc visible que depuis le serveur, jamais depuis Internet. On l'ouvre par un tunnel SSH.

## L'ouvrir

1. Sur le serveur, connecté en `claude-radar` :
   ```bash
   cd ~/radar-revente
   .venv/bin/radar site
   ```
2. Sur ton ordinateur, dans un autre terminal, en remplaçant `ADRESSE_DU_SERVEUR` :
   ```bash
   ssh -N -L 8765:localhost:8765 claude-radar@ADRESSE_DU_SERVEUR
   ```
   Rien ne s'affiche, c'est normal. Laisse ce terminal ouvert.
3. Ouvre <http://localhost:8765> dans ton navigateur.

`Ctrl+C` arrête le site. Si le port est pris : `radar site --port 8766`, et remplace 8765 par 8766 dans les étapes 2 et 3.

Une collecte lancée depuis le site écrit son journal dans `donnees/radar.log`.
