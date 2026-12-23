from datetime import date, datetime, timedelta

import pytest

from radar.base import Base
from radar.calcul import calculer_marge, resumer_reventes
from radar.modeles import CATALOGUE, ENCHERE, Offre, centimes, ean_valide, euros
from radar.reglages import Canal, Reglages
from radar.telegram import ErreurTelegram, composer, envoyer
from radar.top import details, preparer

EAN, EAN2 = "8000500349816", "4054599531502"
QUAND = datetime(2026, 12, 23, 6)
REG = Reglages(canaux={"vinted": Canal("vinted"), "amazon": Canal("amazon", 15, 99, 500, 50)})


def releve(prix, statut="vendu", canal="vinted", cle=EAN, jours=2, il_y_a=1):
    return {"cle": cle, "canal": canal, "prix": prix, "statut": statut, "jours_vente": jours,
            "observe_le": QUAND.date() - timedelta(days=il_y_a), "note": ""}


def offre(ref="1", prix=2000, eans=(EAN,), **k):
    return Offre(k.pop("source", "lidl"), ref, k.pop("titre", "Produit"), "https://x.fr/1", prix, eans=eans, **k)


@pytest.fixture
def base():
    return Base("sqlite://")


@pytest.mark.parametrize("texte, attendu", [
    ("1 175,50 €", 117550), ("1.234,50", 123450), (24.99, 2499), ("4.99", 499), ("1\u202f000 €", 100000),
    ("", None), ("abc", None), (None, None), (-3, None), ("nan", None)])
def test_centimes(texte, attendu):
    assert centimes(texte) == attendu


def test_euros():
    assert (euros(123456), euros(-5)) == ("1 234,56 €", "-0,05 €")


@pytest.mark.parametrize("code, attendu", [
    (EAN, EAN), ("0" + EAN, EAN), ("036000291452", "0036000291452"), ("96385074", "0000096385074"),
    ("8000500349817", None), ("2000000000008", None), ("8,00E+12", None), ("", None), (None, None)])
def test_ean(code, attendu):
    assert ean_valide(code) == attendu


def test_marge_amazon():
    [r] = resumer_reventes([releve(5000, canal="amazon")], QUAND.date())
    m = calculer_marge(2000, 300, r, REG.canaux["amazon"])
    assert (m.cout, m.net) == (2300, 5000 - 750 - 99 - 500 - 50 - 2300)


def test_vente_conclue_prime_et_prix_prudent():
    [r] = resumer_reventes([releve(9000, "estime"), releve(4000), releve(5000)], QUAND.date())
    assert (r.statut, r.prix, r.nombre) == ("vendu", 4000, 2)


def test_petite_marge_rapide_bat_grosse_marge_lente():
    def note(prix, jours):
        [r] = resumer_reventes([releve(prix, jours=jours)] * 3, QUAND.date())
        return calculer_marge(3000, 0, r, Canal("vinted")).score
    assert note(6000, 2) > note(9000, 90)


def test_inconnu_n_a_jamais_de_marge(base):
    base.enregistrer([offre(ancien_prix=9000)], QUAND)
    r = preparer(base, REG, QUAND)
    assert not r.affaires and r.a_verifier[0].raison.startswith("prix barré")


def test_top_exclut_encheres_epuises_perimes_et_termines(base):
    base.ajouter_reventes([releve(9000)] + [releve(9000, cle=f"lidl:{i}") for i in "abcd"])
    base.enregistrer([offre("a", eans=(), genre=ENCHERE), offre("b", eans=(), en_stock=False),
                      offre("c", eans=(), genre=CATALOGUE, fin=QUAND - timedelta(hours=1))], QUAND)
    base.enregistrer([offre("d", eans=())], QUAND - timedelta(days=4))
    assert not preparer(base, REG, QUAND).affaires


def test_meme_ean_une_seule_ligne_au_meilleur_prix(base):
    base.ajouter_reventes([releve(9000)])
    base.enregistrer([offre("1", 3000), offre("2", 2500, source="stokomani")], QUAND)
    [a] = preparer(base, REG, QUAND).affaires
    assert a.produit["source"] == "stokomani" and a.marge.net == 6500


def test_estime_est_affiche_comme_tel(base):
    base.ajouter_reventes([releve(9000, "estime", jours=None)])
    base.enregistrer([offre()], QUAND)
    texte = "\n".join(details(preparer(base, REG, QUAND).affaires[0]))
    assert "ESTIMÉ" in texte and "délai inconnu" in texte and "livraison d'achat non comptée" in texte


def test_historique_seulement_si_le_prix_change(base):
    for i, prix in enumerate((5000, 5000, 2000)):
        base.enregistrer([offre(prix=prix)], QUAND + timedelta(hours=i))
    base.enregistrer([offre(prix=2000, eans=())], QUAND + timedelta(hours=4))
    [p] = base.lignes_produits()
    assert p["prix_vus"] == [5000, 2000] and p["eans"] == [EAN]
    assert preparer(base, REG, QUAND + timedelta(hours=5)).a_verifier[0].baisse == pytest.approx(0.6)


def test_reimport_ne_compte_pas_deux_fois_et_suivi(base):
    lignes = [releve(9000), releve(9000, cle="lidl:zz")]
    assert (base.ajouter_reventes(lignes), base.ajouter_reventes(lignes)) == (2, 0)
    base.enregistrer([offre(), offre("2", eans=(EAN2,))], QUAND)
    assert base.refs_suivies("lidl") == {"1", "zz"}


def test_message_telegram_echappe_et_decoupe(base):
    base.ajouter_reventes([releve(9000, cle=f"lidl:{i}") for i in range(10)])
    base.enregistrer([offre(str(i), eans=(), titre="<b>&" + "x" * 400) for i in range(10)], QUAND)
    messages = composer(preparer(base, REG, QUAND), ["GiFi"])
    assert "&lt;b&gt;&amp;" in messages[0] and "GiFi" in messages[-1]
    assert all(len(m) <= 4096 for m in messages)
    assert "Aucune affaire" in composer(preparer(Base("sqlite://"), REG, QUAND), [])[0]


def test_jeton_jamais_affiche(monkeypatch):
    import io
    import urllib.error
    import urllib.request
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setenv("TELEGRAM_JETON", "pas bon")
    with pytest.raises(ErreurTelegram):
        envoyer(["x"])
    monkeypatch.setenv("TELEGRAM_JETON", "123:SECRET")

    def refuse(demande, timeout):
        raise urllib.error.HTTPError(demande.full_url, 401, "", {}, io.BytesIO(b'{"description":"Unauthorized"}'))
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(ErreurTelegram) as e:
        envoyer(["x"])
    assert "SECRET" not in str(e.value) and "Unauthorized" in str(e.value)
