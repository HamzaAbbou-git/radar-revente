"""Message du matin et envoi par le robot Telegram de Hamza."""

import json
import os
import re
import urllib.error
import urllib.request
from html import escape

from .modeles import euros
from .top import Resultat, details

LIMITE = 4000  # Telegram refuse au-delà de 4096 caractères


class ErreurTelegram(Exception):
    pass


def _lien(produit: dict) -> str:
    titre = escape(produit["titre"][:120])
    return f'<a href="{escape(produit["url"])}">{titre}</a>' if produit["url"] else titre


def composer(resultat: Resultat, pannes: list[str], verifier: int = 5) -> list[str]:
    """Découpe le message du matin en morceaux acceptés par Telegram."""
    blocs = []
    if resultat.affaires:
        blocs.append(f"<b>Top {len(resultat.affaires)} du jour</b>")
        for rang, a in enumerate(resultat.affaires, 1):
            blocs.append("\n".join([f"<b>{rang}. {a.marge.score}/100</b> {_lien(a.produit)}",
                                    *map(escape, details(a))]))
    else:
        blocs.append(f"<b>Aucune affaire chiffrée aujourd'hui.</b>\n{resultat.sans_revente} produits "
                     "vus n'ont pas de prix de revente connu.")
    baisses = [v for v in resultat.a_verifier if v.baisse >= 0.2][:verifier]
    if baisses:
        blocs.append("<b>Fortes baisses, prix de revente inconnu</b>\n" + "\n".join(
            f"• {_lien(v.produit)} : {euros(v.produit['prix'])} (-{v.baisse:.0%}, {escape(v.raison)})"
            for v in baisses))
    if pannes:
        blocs.append("Sources non lues : " + escape(", ".join(pannes)))
    messages = [blocs[0]]
    for bloc in blocs[1:]:
        if len(messages[-1]) + len(bloc) + 2 <= LIMITE:
            messages[-1] += "\n\n" + bloc
        else:
            messages.append(bloc)
    return messages


def _appeler(methode: str, contenu: dict) -> dict:
    jeton = os.environ.get("TELEGRAM_JETON", "")
    if not re.fullmatch(r"\d+:[\w-]+", jeton):
        raise ErreurTelegram("TELEGRAM_JETON absent ou mal écrit dans .env")
    demande = urllib.request.Request(
        f"https://api.telegram.org/bot{jeton}/{methode}", data=json.dumps(contenu).encode(),
        headers={"Content-Type": "application/json"})
    # Les erreurs sont réécrites : le jeton est dans l'adresse et ne doit jamais s'afficher.
    try:
        with urllib.request.urlopen(demande, timeout=20) as reponse:
            return json.loads(reponse.read())
    except urllib.error.HTTPError as e:
        try:
            raison = json.loads(e.read()).get("description", "")
        except ValueError:
            raison = ""
        raise ErreurTelegram(f"Telegram a refusé la demande (code {e.code}) {raison}") from None
    except OSError:
        raise ErreurTelegram("Telegram injoignable") from None


def envoyer(messages: list[str]) -> None:
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not chat:
        raise ErreurTelegram("TELEGRAM_CHAT_ID absent de .env")
    for texte in messages:
        _appeler("sendMessage", {"chat_id": chat, "text": texte, "parse_mode": "HTML",
                                 "link_preview_options": {"is_disabled": True}})


def trouver_chats() -> set[int]:
    """Identifiants des conversations qui ont écrit au robot récemment."""
    return {m["chat"]["id"] for u in _appeler("getUpdates", {}).get("result", [])
            if (m := u.get("message"))}
