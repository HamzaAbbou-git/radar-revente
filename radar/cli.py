"""Commandes de RadarRevente. `radar --help` les liste."""

import argparse
import asyncio
import logging
import sys

from .base import Base, maintenant
from .imports import ecrire_a_verifier, lire_achats, lire_reventes
from .modeles import ENCHERE, euros
from .reglages import Reglages, charger
from .sources import toutes
from .telegram import ErreurTelegram, composer, envoyer, trouver_chats
from .top import details, preparer


def _pannes(base: Base) -> list[str]:
    return [s.libelle for nom, s in toutes().items()
            if (e := base.etat(nom)) and e["statut"] != "ok"]


def collecter_(args, base: Base, reglages: Reglages) -> int:
    from dataclasses import replace

    from .moteur import collecter
    connues = toutes()
    if inconnues := [s for s in args.sources if s not in connues]:
        print(f"Source inconnue : {', '.join(inconnues)}. Sources : {', '.join(connues)}")
        return 2
    if args.pages:
        reglages = replace(reglages, pages_max=args.pages)
    bilans = asyncio.run(collecter([connues[s] for s in args.sources or connues], base, reglages))
    for b in bilans:
        print(f"{b.source:16} {b.statut:7} {b.pages:4} pages {b.offres:6} offres  {b.message}")
    return 0 if any(b.statut == "ok" for b in bilans) else 1


def top_(args, base: Base, reglages: Reglages) -> int:
    resultat = preparer(base, reglages)
    if args.envoyer:
        try:
            envoyer(composer(resultat, _pannes(base)))
        except ErreurTelegram as e:
            print(e, file=sys.stderr)
            return 1
        print("Message envoyé sur Telegram.")
        return 0
    for rang, a in enumerate(resultat.affaires, 1):
        print(f"{rang:2}. {a.marge.score:3}/100  {a.produit['titre']}")
        print("\n".join(f"      {ligne}" for ligne in [*details(a), a.produit["url"]]))
    if not resultat.affaires:
        print("Aucune affaire chiffrée : il manque des prix de revente (radar a-verifier).")
    print(f"\n{resultat.examines} produits achetables examinés, "
          f"dont {resultat.sans_revente} sans prix de revente connu.")
    return 0


def a_verifier_(args, base: Base, reglages: Reglages) -> int:
    liste = preparer(base, reglages).a_verifier[:args.nombre]
    if args.csv:
        ecrire_a_verifier(args.csv, [v.produit for v in liste])
        print(f"{len(liste)} produits écrits dans {args.csv}")
        return 0
    for v in liste:
        p = v.produit
        baisse = f"-{v.baisse:.0%}, {v.raison}" if v.baisse else ""
        print(f"{euros(p['prix']):>11}  {p['eans'][0] if p['eans'] else '(sans EAN)   '}  "
              f"{p['source']:12} {p['titre'][:60]}  {baisse}")
    return 0


def encheres_(args, base: Base, reglages: Reglages) -> int:
    quand = maintenant()
    lots = [p for p in base.lignes_produits() if p["genre"] == ENCHERE and p["en_stock"] is not False
            and (p["fin"] is None or p["fin"] >= quand) and (quand - p["vu_dernier"]).days < reglages.fraicheur_jours]
    lots.sort(key=lambda p: (p["fin"] is None, p["fin"] or quand))
    print("Prix de départ ou enchère en cours, hors frais et souvent hors TVA. Dates en UTC.")
    for p in lots[:args.nombre]:
        fin = f"{p['fin']:%d/%m %H:%M}" if p["fin"] else "fin inconnue"
        print(f"{fin:12} {euros(p['prix']):>13}  {p['source']:11} {p['titre'][:70]}\n{'':27}{p['url']}")
    return 0


def importer_(args, base: Base, reglages: Reglages) -> int:
    try:
        if args.commande == "importer-achats":
            lignes, erreurs = lire_achats(args.fichier)
            nombre = base.enregistrer(lignes)
        else:
            lignes, erreurs = lire_reventes(args.fichier, set(reglages.canaux))
            nombre = base.ajouter_reventes(lignes)
    except (OSError, ValueError) as e:
        print(f"Import impossible : {e}", file=sys.stderr)
        return 1
    print(f"{nombre} lignes importées, {len(lignes) - nombre} déjà connues, {len(erreurs)} refusées.")
    print("\n".join(erreurs), end="\n" if erreurs else "")
    return 1 if erreurs else 0


def etat_(args, base: Base, reglages: Reglages) -> int:
    for nom, source in toutes().items():
        e = base.etat(nom) or {"statut": "jamais lue", "dernier_passage": None, "message": ""}
        quand = f"{e['dernier_passage']:%d/%m %H:%M} UTC" if e["dernier_passage"] else "-"
        print(f"{nom:16} {e['statut']:11} {quand:16} {base.compte(nom):6} produits  {e['message']}")
    return 0


def reactiver_(args, base: Base, reglages: Reglages) -> int:
    if args.source not in toutes():
        print(f"Source inconnue. Sources : {', '.join(toutes())}")
        return 2
    base.noter_etat(args.source, "ok", "réactivée à la main")
    print(f"{args.source} sera relue au prochain passage.")
    return 0


def telegram_test_(args, base: Base, reglages: Reglages) -> int:
    try:
        envoyer(["RadarRevente est bien relié à Telegram."])
    except ErreurTelegram as e:
        print(e, file=sys.stderr)
        return 1
    print("Message de test envoyé.")
    return 0


def telegram_chat_(args, base: Base, reglages: Reglages) -> int:
    try:
        chats = trouver_chats()
    except ErreurTelegram as e:
        print(e, file=sys.stderr)
        return 1
    print("\n".join(f"TELEGRAM_CHAT_ID={c}" for c in chats)
          or "Aucune conversation : envoie d'abord un message à ton robot dans Telegram, puis relance.")
    return 0


def site_(args, base: Base, reglages: Reglages) -> int:
    from waitress import serve

    from .web import creer_site
    print(f"Site ouvert sur http://localhost:{args.port} (Ctrl+C pour arrêter). Accès : docs/site.md", flush=True)
    try:
        # 127.0.0.1 : d'Internet, on passe par le serveur web, qui ajoute le https et l'adresse du visiteur.
        serve(creer_site(base, reglages, args.reglages), host="127.0.0.1", port=args.port, threads=4,
              trusted_proxy="127.0.0.1", trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"},
              clear_untrusted_proxy_headers=True)
    except OSError as e:
        print(f"Impossible d'ouvrir le port {args.port} ({e.strerror}). Essaie --port 8766.", file=sys.stderr)
        return 1
    return 0


def site_code_(args, base: Base, reglages: Reglages) -> int:
    import os

    from .web import fichier_acces
    from .web.acces import Acces
    domaine = os.environ.get("RADAR_DOMAINE")
    adresse = f"https://{domaine}" if domaine else "http://localhost:8765"
    print("Lien à usage unique, valable 7 jours, pour choisir le mot de passe :")
    print(f"{adresse}/bienvenue?code={Acces(fichier_acces(args.reglages)).nouveau_code()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="radar", description="Repère des produits à revendre.")
    analyseur.add_argument("--reglages", default="reglages.toml")
    analyseur.add_argument("-v", "--verbeux", action="store_true")
    sous = analyseur.add_subparsers(dest="commande", required=True)

    def commande(nom, fonction, aide):
        c = sous.add_parser(nom, help=aide)
        c.set_defaults(fonction=fonction)
        return c

    c = commande("collecter", collecter_, "lire les sources (toutes, ou celles nommées)")
    c.add_argument("sources", nargs="*")
    c.add_argument("--pages", type=int, help="limite de pages par source pour ce passage")
    c = commande("top", top_, "afficher le top 10")
    c.add_argument("--envoyer", action="store_true", help="l'envoyer sur Telegram")
    c = commande("a-verifier", a_verifier_, "produits sans prix de revente connu")
    c.add_argument("--nombre", type=int, default=50)
    c.add_argument("--csv", help="écrire un fichier à compléter")
    c = commande("encheres", encheres_, "enchères et lots, par date de fin")
    c.add_argument("--nombre", type=int, default=30)
    for nom, aide in (("importer-achats", "ajouter des prix d'achat depuis un CSV"),
                      ("importer-reventes", "ajouter des prix de revente depuis un CSV")):
        commande(nom, importer_, aide).add_argument("fichier")
    c = commande("site", site_, "ouvrir le site web")
    c.add_argument("--port", type=int, default=8765)
    commande("site-code", site_code_, "créer un lien pour choisir le mot de passe du site")
    commande("etat", etat_, "état de chaque source")
    commande("reactiver", reactiver_, "relire une source qui avait refusé").add_argument("source")
    commande("telegram-chat", telegram_chat_, "trouver le numéro à mettre dans TELEGRAM_CHAT_ID")
    commande("telegram-test", telegram_test_, "envoyer un message de test")

    args = analyseur.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    logging.getLogger("radar").setLevel(logging.DEBUG if args.verbeux else logging.INFO)
    try:
        reglages = charger(args.reglages)
    except (OSError, ValueError) as e:
        print(f"Réglages illisibles : {e}", file=sys.stderr)
        return 2
    return args.fonction(args, Base(reglages.base), reglages)


if __name__ == "__main__":
    sys.exit(main())
