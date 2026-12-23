import asyncio
import threading
from dataclasses import replace
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from radar.base import Base
from radar.modeles import Offre
from radar.moteur import AGENT, collecter, choisir_fiches
from radar.reglages import Reglages
from radar.sources import Lecture, Source

REGLAGES = Reglages(secondes_entre_pages=0.01, pages_max=20)


@pytest.fixture
def site():
    """Petit site local ; `pages` associe un chemin à (code, corps)."""
    class Reponse(BaseHTTPRequestHandler):
        def do_GET(self):
            serveur.recues.append((self.path, dict(self.headers)))
            code, corps = serveur.pages.get(self.path, (404, b""))
            self.send_response(code)
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a):
            pass

    serveur = ThreadingHTTPServer(("127.0.0.1", 0), Reponse)
    serveur.recues, serveur.pages = [], {"/robots.txt": (200, b"User-agent: *\nDisallow: /prive")}
    serveur.url = f"http://127.0.0.1:{serveur.server_port}"
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield serveur
    serveur.shutdown()
    serveur.server_close()


class Essai(Source):
    nom, libelle = "essai", "Essai"

    def __init__(self, url, depart=("/liste",)):
        self.url, self.chemins = url, depart

    def depart(self, options):
        return [self.url + c for c in self.chemins]

    def lire(self, page):
        texte = page.texte
        if texte.startswith("liste"):
            return Lecture(fiches=[(r, f"{self.url}/f/{r}") for r in texte.split()[1:]])
        if texte.startswith("prix"):
            ref = page.url.rsplit("/", 1)[1]
            return Lecture(offres=[Offre("essai", ref, "Produit", page.url, int(texte.split()[1]))])
        if texte.startswith("casse"):
            raise KeyError("x")
        return Lecture()


def lancer(site, base=None, **k):
    base = base or Base("sqlite://")
    return base, asyncio.run(collecter([Essai(site.url, **k)], base, REGLAGES))[0]


def chemins(site):
    return [c for c, _ in site.recues]


def test_liste_puis_fiches_et_robot_annonce(site):
    site.pages |= {"/liste": (200, b"liste 1 2"), "/f/1": (200, b"prix 100"), "/f/2": (200, b"prix 200")}
    base, bilan = lancer(site)
    assert (bilan.statut, bilan.pages, bilan.offres) == ("ok", 3, 2)
    assert chemins(site)[0] == "/robots.txt"
    for _, entetes in site.recues:
        assert entetes["User-Agent"] == AGENT
        assert not any(e.lower().startswith("sec-") for e in entetes)


@pytest.mark.parametrize("code", [401, 403])
def test_refus_arrete_et_met_en_pause(site, code):
    site.pages |= {"/liste": (200, b"liste 1 2 3"), "/f/1": (code, b"non"), "/f/2": (200, b"prix 1")}
    base, bilan = lancer(site)
    assert bilan.statut == "refus"
    assert chemins(site) == ["/robots.txt", "/liste", "/f/1"]  # ni nouvel essai, ni page suivante
    _, bilan = lancer(site, base)
    assert bilan.statut == "refus" and len(site.recues) == 3  # plus aucune requête


def test_429_arrete_sans_bloquer_le_lendemain(site):
    site.pages |= {"/liste": (200, b"liste 1 2"), "/f/1": (429, b"")}
    base, bilan = lancer(site)
    assert bilan.statut == "pause" and "/f/2" not in chemins(site)
    site.pages["/f/1"] = (200, b"prix 5")
    assert lancer(site, base)[1].offres == 1


def test_page_de_verification_en_200_est_un_refus(site):
    site.pages |= {"/liste": (200, b"<script src='https://geo.captcha-delivery.com/c.js'>")}
    assert lancer(site)[1].statut == "refus"


def test_robots_txt_respecte(site):
    site.pages |= {"/prive/x": (200, b"prix 1")}
    _, bilan = lancer(site, depart=("/prive/x",))
    assert bilan.statut == "refus" and chemins(site) == ["/robots.txt"]


def test_robots_txt_refuse_ou_en_panne(site):
    site.pages["/robots.txt"] = (403, b"")
    assert lancer(site)[1].statut == "refus"
    site.pages["/robots.txt"] = (500, b"")
    assert lancer(site)[1].statut == "pause"
    assert set(chemins(site)) == {"/robots.txt"}


def test_fiche_disparue_devient_epuisee(site):
    site.pages |= {"/liste": (200, b"liste 1 2"), "/f/1": (200, b"prix 100"), "/f/2": (200, b"prix 1")}
    base, _ = lancer(site)
    del site.pages["/f/1"]
    lancer(site, base)
    assert {p["ref"]: p["en_stock"] for p in base.lignes_produits()} == {"1": False, "2": None}


def test_page_cassee_n_arrete_pas_les_autres(site):
    site.pages |= {"/liste": (200, b"liste 1 2"), "/f/1": (200, b"casse"), "/f/2": (200, b"prix 1")}
    _, bilan = lancer(site)
    assert (bilan.statut, bilan.erreurs, bilan.offres) == ("ok", 1, 1)


def test_aucune_offre_est_signale(site):
    site.pages |= {"/liste": (200, b"vide")}
    assert lancer(site)[1].statut == "erreur"


def test_limite_de_pages(site):
    site.pages |= {"/liste": (200, b"liste 1 2 3 4")} | {f"/f/{i}": (200, b"prix 1") for i in range(5)}
    base = Base("sqlite://")
    bilan = asyncio.run(collecter([Essai(site.url)], base, replace(REGLAGES, pages_max=3)))[0]
    assert bilan.pages == 3


def test_ordre_des_fiches():
    vues = {"a": datetime(2026, 1, 2), "b": datetime(2026, 1, 1), "s": datetime(2026, 1, 3)}
    fiches = [(r, r) for r in ("a", "b", "neuf", "s")]
    assert [r for r, _ in choisir_fiches(fiches, {"s"}, vues, 3)] == ["s", "neuf", "b"]
