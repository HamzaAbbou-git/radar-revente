from dataclasses import replace

import pytest

from radar.base import Base
from radar.modeles import ENCHERE, Offre
from radar.reglages import Canal, Reglages
from radar.web import creer_site

EAN = "8000500349816"
ORIGINE = {"Origin": "http://localhost"}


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
def client(app):
    return app.test_client()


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
    assert client.get("/", headers={"Host": "mechant.fr"}).status_code == 400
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


def test_site_vide(tmp_path):
    client = creer_site(Base("sqlite://"), replace(Reglages(), canaux={})).test_client()
    for page in ("/", "/a-verifier", "/encheres", "/sources"):
        assert client.get(page).status_code == 200
