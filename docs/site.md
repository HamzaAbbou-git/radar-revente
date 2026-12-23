# Site web

Le site montre le top 10, les produits à vérifier (avec la saisie du prix de revente), les enchères et l'état des sources. Il peut aussi lancer une collecte.

Il n'a pas de mot de passe : il n'est donc visible que depuis le serveur, jamais depuis Internet. On l'ouvre par un tunnel SSH.

## L'ouvrir

1. Sur le serveur, le site tourne déjà en permanence (voir plus bas). Sinon, lance `.venv/bin/radar site` dans `~/radar-revente`.
2. Sur ton ordinateur, dans un autre terminal, avec l'utilisateur et l'adresse que tu utilises d'habitude pour te connecter :
   ```bash
   ssh -N -L 8765:localhost:8765 UTILISATEUR@ADRESSE_DU_SERVEUR
   ```
   Rien ne s'affiche, c'est normal. Laisse ce terminal ouvert.
3. Ouvre <http://localhost:8765> dans ton navigateur.

Si le port est pris : `radar site --port 8766`, et remplace 8765 par 8766 dans les étapes 2 et 3.

Une collecte lancée depuis le site écrit son journal dans `donnees/radar.log`.

## Site lancé en permanence

Une ligne dans `crontab -l` de `claude-radar` vérifie chaque minute que le site tourne et le relance si besoin, aussi après un redémarrage du serveur :

```cron
* * * * * cd $HOME/radar-revente && flock -n donnees/site.lock .venv/bin/radar site >> donnees/site.log 2>&1
```

- Après une mise à jour (`git pull`, puis `.venv/bin/pip install -e .`) : `pkill -u claude-radar -f 'radar site'`. Il repart en moins d'une minute.
- Pour l'arrêter vraiment : retire d'abord la ligne avec `crontab -e`, puis lance la même commande `pkill`.
