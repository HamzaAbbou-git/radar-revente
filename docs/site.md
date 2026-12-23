# Site web

Le site montre le top 10, les produits à vérifier (avec la saisie du prix de revente), les enchères et l'état des sources. Il peut aussi lancer une collecte. Tout est derrière un mot de passe.

Adresse prévue : <https://radar.ledfr.com>

## Mot de passe

`.venv/bin/radar site-code` crée un lien à usage unique, valable 7 jours. Il sert à choisir le mot de passe la première fois, ou à le changer. Changer le mot de passe déconnecte tous les appareils. Après 5 essais faux, il faut attendre 15 minutes.

Le mot de passe n'est jamais gardé en clair : `donnees/acces.json` contient seulement son empreinte. Ce fichier ne va pas dans le dépôt.

## Adresse publique

Le programme n'écoute que sur `127.0.0.1:8765`. Le serveur web Caddy, commun à tous les projets de la machine, ajoute le https. Il faut une fois :

1. Dans le DNS de `ledfr.com`, un enregistrement `A` nommé `radar` vers l'adresse du serveur.
2. Dans `/etc/caddy/Caddyfile` (compte administrateur) :
   ```caddy
   radar.ledfr.com {
   	encode gzip
   	reverse_proxy 127.0.0.1:8765
   }
   ```
3. Dans `~/radar-revente/.env` : `RADAR_DOMAINE=radar.ledfr.com`

## Site lancé en permanence

Une ligne dans `crontab -l` de `claude-radar` vérifie chaque minute que le site tourne et le relance si besoin, aussi après un redémarrage :

```cron
* * * * * cd $HOME/radar-revente && flock -n donnees/site.lock .venv/bin/radar site >> donnees/site.log 2>&1
```

- Après une mise à jour (`git pull`, puis `.venv/bin/pip install -e .`) : `pkill -u claude-radar -f 'radar site'`. Il repart en moins d'une minute.
- Pour l'arrêter vraiment : retire d'abord la ligne avec `crontab -e`, puis lance la même commande `pkill`.

Une collecte lancée depuis le site écrit son journal dans `donnees/radar.log`.
