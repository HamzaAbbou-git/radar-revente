"""Site web local : les mêmes calculs que les commandes, avec la saisie des prix de revente."""

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.exceptions import SecurityError

from ..base import Base, maintenant
from ..calcul import meilleure_marge, resumer_reventes
from ..imports import valider_revente
from ..modeles import ENCHERE, euros
from ..reglages import Reglages
from ..sources import toutes
from ..top import cles, preparer
from .acces import LONGUEUR_MIN, Acces, Limite

PAR_PAGE = 30
PARIS = ZoneInfo("Europe/Paris")


class Collecteur:
    """Lance une collecte à la fois, dans un programme séparé."""

    def __init__(self, reglages: str) -> None:
        self.reglages, self.processus, self.nom = reglages, None, ""

    @property
    def en_cours(self) -> bool:
        return self.processus is not None and self.processus.poll() is None

    def lancer(self, source: str, pages: int) -> bool:
        if self.en_cours:
            return False
        dossier = Path(self.reglages).resolve().parent
        (dossier / "donnees").mkdir(exist_ok=True)
        with open(dossier / "donnees" / "radar.log", "ab") as journal:
            self.processus = subprocess.Popen(
                [sys.executable, "-m", "radar.cli", "--reglages", str(Path(self.reglages).resolve()),
                 "collecter", *([source] if source else []), "--pages", str(pages)],
                cwd=dossier, stdin=subprocess.DEVNULL, stdout=journal, stderr=journal)
        self.nom = source or "toutes les sources"
        return True


def fichier_acces(chemin_reglages: str) -> Path:
    return Path(chemin_reglages).resolve().parent / "donnees" / "acces.json"


def creer_site(base: Base, reglages: Reglages, chemin_reglages: str = "reglages.toml") -> Flask:
    app = Flask(__name__)
    acces = app.extensions["acces"] = Acces(fichier_acces(chemin_reglages))
    limite = Limite()
    app.secret_key = acces.cle
    app.config.update(
        SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_NAME="radar", PERMANENT_SESSION_LIFETIME=timedelta(days=90))
    # RADAR_DOMAINE (dans .env) est l'adresse publique, par exemple radar.exemple.fr.
    app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1", *filter(None, [os.environ.get("RADAR_DOMAINE")])]
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    collecteur = app.extensions["collecteur"] = Collecteur(chemin_reglages)
    sources = toutes()

    @app.before_request
    def refuser_une_autre_adresse() -> None:
        if isinstance(request.routing_exception, SecurityError):
            raise request.routing_exception

    @app.before_request
    def refuser_les_autres_sites() -> None:
        """Une page ouverte ailleurs ne doit pas pouvoir envoyer de formulaire ici."""
        if request.method == "POST":
            origine = request.headers.get("Origin")
            if not origine or urlsplit(origine).netloc != request.host:
                abort(403)

    @app.before_request
    def demander_le_mot_de_passe():
        if request.endpoint in ("static", "connexion", "se_connecter", "bienvenue", "choisir_mot_de_passe"):
            return None
        if session.get("version") and session["version"] == acces.version:
            return None
        return redirect(url_for("connexion"), 303)

    def ouvrir_session() -> None:
        session.clear()
        session.permanent = True
        session["version"] = acces.version

    @app.get("/connexion")
    def connexion():
        return render_template("connexion.html", pret=bool(acces.version))

    @app.post("/connexion")
    def se_connecter():
        if not limite.essayer(request.remote_addr):
            flash("Trop d'essais. Réessaie dans 15 minutes.", "erreur")
            return render_template("connexion.html", pret=True), 429
        if not acces.verifier(request.form.get("mot_de_passe", "")):
            flash("Mot de passe incorrect.", "erreur")
            return render_template("connexion.html", pret=bool(acces.version)), 401
        limite.oublier(request.remote_addr)
        ouvrir_session()
        return redirect("/", 303)

    @app.post("/deconnexion")
    def deconnexion():
        session.clear()
        return redirect(url_for("connexion"), 303)

    @app.get("/bienvenue")
    def bienvenue():
        code = request.args.get("code", "")
        return render_template("bienvenue.html", code=code, valable=acces.code_valable(code), minimum=LONGUEUR_MIN)

    @app.post("/bienvenue")
    def choisir_mot_de_passe():
        code, mot = request.form.get("code", ""), request.form.get("mot_de_passe", "")
        if len(mot) < LONGUEUR_MIN:
            flash(f"Il faut au moins {LONGUEUR_MIN} caractères.", "erreur")
        elif mot != request.form.get("encore", ""):
            flash("Les deux mots de passe sont différents.", "erreur")
        elif acces.choisir(code, mot):
            ouvrir_session()
            return redirect("/", 303)
        return render_template("bienvenue.html", code=code, valable=acces.code_valable(code),
                               minimum=LONGUEUR_MIN), 400

    @app.after_request
    def proteger(reponse):
        reponse.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'")
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["Referrer-Policy"] = "same-origin"
        reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.endpoint != "static":
            reponse.headers["Cache-Control"] = "no-store"
        return reponse

    app.jinja_env.filters["euros"] = euros
    app.jinja_env.filters["pct"] = lambda x: f"{x:.0%}".replace("%", " %")
    app.jinja_env.filters["moment"] = lambda d: (
        d.replace(tzinfo=UTC).astimezone(PARIS).strftime("%d/%m à %H:%M") if d else "")
    app.jinja_env.filters["source"] = lambda n: sources[n].libelle if n in sources else n
    app.jinja_env.tests["web"] = lambda u: bool(u) and u.startswith(("https://", "http://"))

    @app.context_processor
    def commun() -> dict:
        return {"canaux": list(reglages.canaux), "collecteur": collecteur,
                "connecte": bool(session.get("version")) and session["version"] == acces.version}

    def retour(defaut: str) -> str:
        cible = request.form.get("retour", "")
        return cible if cible.startswith("/") and cible[1:2] not in ("/", "\\") else defaut

    def page_demandee() -> int:
        return max(1, request.args.get("page", 1, type=int))

    @app.get("/")
    def accueil():
        return render_template("top.html", r=preparer(base, reglages))

    @app.get("/a-verifier")
    def a_verifier():
        mots = request.args.get("q", "").strip()
        source, page = request.args.get("source", ""), page_demandee()
        tous = preparer(base, reglages).a_verifier
        liste = [v for v in tous if (not source or v.produit["source"] == source)
                 and all(m in f"{v.produit['titre']} {v.produit['marque'] or ''} {' '.join(v.produit['eans'])}".lower()
                         for m in mots.lower().split())]
        return render_template(
            "a_verifier.html", lignes=liste[(page - 1) * PAR_PAGE:page * PAR_PAGE], total=len(liste), page=page,
            suite=len(liste) > page * PAR_PAGE, q=mots, source=source,
            choix=sorted({v.produit["source"] for v in tous}))

    @app.get("/produit/<int:pid>")
    def produit(pid: int):
        p = base.produit(pid) or abort(404)
        releves = base.reventes_de(cles(p))
        marge = None
        if p["prix"] is not None and p["genre"] != ENCHERE:
            marge = meilleure_marge(p["prix"], reglages.livraison_achat.get(p["source"], 0),
                                    resumer_reventes([r for r in releves if (maintenant().date() - r["observe_le"]).days
                                                      <= reglages.revente_valable_jours], maintenant().date()), reglages)
        return render_template("produit.html", p=p, releves=releves, marge=marge)

    @app.post("/produit/<int:pid>/revente")
    def ajouter_revente(pid: int):
        p = base.produit(pid) or abort(404)
        saisie = {c: request.form.get(c, "").strip()
                  for c in ("canal", "prix_revente", "statut", "date", "jours_vente")}
        try:
            ligne = valider_revente({**saisie, "cle": cles(p)[0]}, set(reglages.canaux))
        except ValueError as e:
            flash(f"Prix non enregistré : {e}", "erreur")
        else:
            nouveau = base.ajouter_reventes([ligne])
            flash(f"Prix de revente enregistré pour « {p['titre'][:80]} »." if nouveau
                  else "Ce relevé était déjà enregistré.", "ok")
        return redirect(retour(url_for("produit", pid=pid)), 303)

    @app.post("/produit/<int:pid>/revente/<int:rid>/supprimer")
    def supprimer_revente(pid: int, rid: int):
        p = base.produit(pid) or abort(404)
        if rid not in {r["id"] for r in base.reventes_de(cles(p))}:
            abort(404)
        base.supprimer_revente(rid)
        flash("Relevé supprimé.", "ok")
        return redirect(url_for("produit", pid=pid), 303)

    @app.get("/encheres")
    def encheres():
        quand, page = maintenant(), page_demandee()
        lots = [p for p in base.lignes_produits() if p["genre"] == ENCHERE and p["en_stock"] is not False
                and (p["fin"] is None or p["fin"] >= quand)
                and (quand - p["vu_dernier"]).days < reglages.fraicheur_jours]
        lots.sort(key=lambda p: (p["fin"] is None, p["fin"] or datetime.max))
        return render_template("encheres.html", lots=lots[(page - 1) * PAR_PAGE:page * PAR_PAGE],
                               total=len(lots), page=page, suite=len(lots) > page * PAR_PAGE)

    @app.get("/sources")
    def page_sources():
        etats = [(nom, s.libelle, base.etat(nom), base.compte(nom)) for nom, s in sources.items()]
        return render_template("sources.html", etats=etats, pages_max=reglages.pages_max)

    @app.post("/sources/collecter")
    def collecter():
        source, pages = request.form.get("source", ""), request.form.get("pages", 10, type=int)
        if (source and source not in sources) or not 1 <= pages <= reglages.pages_max:
            abort(400)
        if collecteur.lancer(source, pages):
            flash("Collecte lancée. Recharge la page pour suivre l'avancement.", "ok")
        else:
            flash("Une collecte est déjà en cours.", "erreur")
        return redirect(url_for("page_sources"), 303)

    @app.post("/sources/<nom>/reactiver")
    def reactiver(nom: str):
        if nom not in sources:
            abort(404)
        base.noter_etat(nom, "ok", "réactivée à la main")
        flash(f"{sources[nom].libelle} sera relue à la prochaine collecte.", "ok")
        return redirect(url_for("page_sources"), 303)

    return app
