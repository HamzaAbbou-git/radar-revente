from dataclasses import replace

import pytest

from radar.base import Base
from radar.modeles import ENCHERE, Offre
from radar.reglages import Canal, Reglages
from radar.web import creer_site

EAN = "8000500349816"
ORIGINE = {"Origin": "https://localhost"}


@pytest.fixture
def base(tmp_path):
    b = Base(f"sqlite:///{tmp_path}/r.db")
    b.enregistrer([
        Offre("lidl", "1", "<script>Lego</script>", "https://x.fr/1", 2000, eans=(EAN,), ancien_prix=4000, en_stock=True),
        Offre("gifi", "2", "Coussin", "javascript:alert(1)", 500),
        Offre("stocklear", "3", "Lot de jouets", "https://x.fr/3", 90000, genre=ENCHERE)])
    return b


@pytest.fixture
def app(base, tmp_path):
    return creer_site(base, Reglages(canaux={"vinted": Canal("vinted")}), str(tmp_path / "reglages.toml"))


@pytest.fixture
def visiteur(app):
    return app.test_client()


def choisir(client, code, mot="un-bon-secret", encore=None):
    return client.post("/bienvenue", data={"code": code, "mot_de_passe": mot, "encore": encore or mot},
                       headers=ORIGINE, base_url="https://localhost")


@pytest.fixture
def client(app):
    c = Connecte(app.test_client())
    assert choisir(c, app.extensions["acces"].nouveau_code()).location == "/"
    return c


class Connecte:
    """Client de test qui reste en https, pour garder le cookie protégé."""

    def __init__(self, client):
        self.client = client

    def get(self, url, **k):
        return self.client.get(url, **{"base_url": "https://localhost"} | k)

    def post(self, url, **k):
        return self.client.post(url, **{"base_url": "https://localhost"} | k)


def saisir(client, pid=1, entetes=ORIGINE, **champs):
    donnees = {"prix_revente": "45,50", "canal": "vinted", "statut": "vendu", "jours_vente": "3"} | champs
    return client.post(f"/produit/{pid}/revente", data=donnees, headers=entetes)


def test_de_la_saisie_au_top(client):
    assert "Aucune affaire" in client.get("/").text
    r = saisir(client, retour="/a-verifier?q=lego")
    assert (r.status_code, r.location) == (303, "/a-verifier?q=lego")
    page = client.get("/").text
    assert "+25,50 €" in page and "&lt;script&gt;Lego" in page and "<script>" not in page
    assert "enregistré" in page


def test_le_formulaire_propose_les_canaux(client):
    for page in ("/a-verifier", "/produit/1"):
        assert '<option value="vinted">Vinted</option>' in client.get(page).text


def test_saisie_fausse_expliquee(client, base):
    saisir(client, prix_revente="abc")
    assert "prix illisible" in client.get("/a-verifier").text
    assert base.reventes_de([EAN]) == []


def test_produit_sans_ean_puis_suppression(client, base):
    saisir(client, pid=2)
    [r] = base.reventes_de(["gifi:2"])
    page = client.get("/produit/2").text
    assert "45,50 €" in page and "javascript:" not in page
    assert client.post(f"/produit/1/revente/{r['id']}/supprimer", headers=ORIGINE).status_code == 404
    client.post(f"/produit/2/revente/{r['id']}/supprimer", headers=ORIGINE)
    assert base.reventes_de(["gifi:2"]) == []


def test_formulaire_venu_d_ailleurs_refuse(client, base):
    assert saisir(client, entetes={"Origin": "https://mechant.fr"}).status_code == 403
    assert saisir(client, entetes={}).status_code == 403
    assert client.get("/", base_url="https://mechant.fr").status_code == 400
    for cible in ("//mechant.fr", "https://mechant.fr", "/\\mechant.fr"):
        assert saisir(client, retour=cible).location == "/produit/1"


def test_recherche_et_filtre(client):
    page = client.get("/a-verifier?q=" + EAN).text
    assert "Lego" in page and "Coussin" not in page and "-50 %" in page
    assert "Lego" not in client.get("/a-verifier?source=gifi").text
    assert client.get("/a-verifier?page=-4").status_code == client.get("/a-verifier?page=x").status_code == 200


def test_encheres_a_part(client):
    assert "Lot de jouets" in client.get("/encheres").text
    assert "Lot de jouets" not in client.get("/a-verifier").text
    assert client.get("/produit/3").status_code == 200 and client.get("/produit/99").status_code == 404


def test_sources_et_collecte(client, base, app, monkeypatch):
    base.noter_etat("gifi", "refus", "accès refusé (code 403)")
    assert "Réactiver" in client.get("/sources").text
    client.post("/sources/gifi/reactiver", headers=ORIGINE)
    assert base.etat("gifi")["statut"] == "ok"
    lancees = []
    monkeypatch.setattr(app.extensions["collecteur"], "lancer", lambda s, n: lancees.append((s, n)) or True)
    assert client.post("/sources/collecter", data={"source": "lidl", "pages": "5"}, headers=ORIGINE).status_code == 303
    for faux in ({"source": "vinted"}, {"pages": "0"}, {"pages": "9999"}):
        assert client.post("/sources/collecter", data=faux, headers=ORIGINE).status_code == 400
    assert lancees == [("lidl", 5)]


def test_rien_sans_mot_de_passe(visiteur, base):
    for page in ("/", "/a-verifier", "/encheres", "/sources", "/produit/1", "/inconnue"):
        r = visiteur.get(page)
        assert (r.status_code, r.location) == (303, "/connexion") and "Lego" not in r.text
    assert saisir(visiteur).location == "/connexion"
    assert visiteur.post("/sources/collecter", data={"pages": "1"}, headers=ORIGINE).location == "/connexion"
    assert base.reventes_de([EAN]) == []


def test_lien_de_bienvenue_a_usage_unique(app, visiteur):
    acces = app.extensions["acces"]
    code = acces.nouveau_code()
    assert choisir(visiteur, "faux").status_code == 400
    assert choisir(visiteur, code, "court").status_code == 400
    assert choisir(visiteur, code, encore="autre-chose-ici").status_code == 400
    r = choisir(visiteur, code)
    cookie = r.headers["Set-Cookie"]
    assert r.status_code == 303 and all(x in cookie for x in ("Secure", "HttpOnly", "SameSite=Lax"))
    assert choisir(app.test_client(), code, "mot-du-voleur").status_code == 400
    assert acces.verifier("un-bon-secret") and not acces.verifier("mot-du-voleur")
    assert acces.fichier.stat().st_mode & 0o077 == 0 and "un-bon-secret" not in acces.fichier.read_text()


def test_nouveau_mot_de_passe_ferme_les_anciennes_connexions(app, client):
    assert client.get("/").status_code == 200
    choisir(app.test_client(), app.extensions["acces"].nouveau_code(), "un-autre-secret")
    assert client.get("/").location == "/connexion"


def test_connexion_et_limite_d_essais(app, client):
    def essai(mot, ip="1.2.3.4"):
        return app.test_client().post("/connexion", data={"mot_de_passe": mot}, headers=ORIGINE,
                                      base_url="https://localhost", environ_base={"REMOTE_ADDR": ip}).status_code
    assert essai("un-bon-secret") == 303
    assert [essai("faux") for _ in range(6)] == [401] * 5 + [429]
    assert essai("un-bon-secret") == 429 and essai("un-bon-secret", "5.6.7.8") == 303


def test_domaine_public(base, tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DOMAINE", "radar.exemple.fr")
    c = creer_site(base, Reglages(), str(tmp_path / "reglages.toml")).test_client()
    assert c.get("/connexion", base_url="https://radar.exemple.fr").status_code == 200
    assert c.get("/connexion", base_url="https://autre.fr").status_code == 400


def test_site_vide(tmp_path):
    app = creer_site(Base("sqlite://"), replace(Reglages(), canaux={}), str(tmp_path / "reglages.toml"))
    client = Connecte(app.test_client())
    choisir(client, app.extensions["acces"].nouveau_code())
    for page in ("/", "/a-verifier", "/encheres", "/sources"):
        assert client.get(page).status_code == 200
