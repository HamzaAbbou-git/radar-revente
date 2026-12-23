import shutil
from datetime import date
from pathlib import Path

import pytest

from radar.cli import main
from radar.imports import lire_achats, lire_reventes

RACINE = Path(__file__).parent.parent


@pytest.fixture
def ecrire(tmp_path):
    def f(texte, encodage="utf-8"):
        chemin = tmp_path / "f.csv"
        chemin.write_bytes(texte.encode(encodage))
        return chemin
    return f


def test_achats_excel_francais(ecrire):
    offres, erreurs = lire_achats(ecrire(
        "Titre;Prix;EAN;En stock\nCafetière;1 019,90 €;8000500349816;oui\nX;abc;;\nY;5;8,00E+12;\n", "cp1252"))
    [o] = offres
    assert (o.titre, o.prix, o.eans, o.en_stock, o.source) == ("Cafetière", 101990, ("8000500349816",), True, "csv")
    assert erreurs[0].startswith("ligne 3 : prix illisible") and "Excel" in erreurs[1]


def test_reventes(ecrire):
    lignes, erreurs = lire_reventes(ecrire(
        "ean,cle,canal,prix_revente,statut,date,jours_vente\n"
        '8000500349816,,Vinted,"12,50",vendu,20/12/2026,3\n'
        ",gifi:0001,vinted,8,estimé,2026-12-01,\n"
        "8000500349816,,,,,,\n"
        "8000500349816,,cdiscount,8,vendu,,\n"
        ",,vinted,8,vendu,,\n"
        "8000500349816,,vinted,8,peut-être,,\n"
        "8000500349816,,vinted,8,vendu,01/01/2999,\n"), {"vinted"})
    assert [(x["cle"], x["prix"], x["statut"], x["jours_vente"]) for x in lignes] == [
        ("8000500349816", 1250, "vendu", 3), ("gifi:0001", 800, "estime", None)]
    assert lignes[0]["observe_le"] == date(2026, 12, 20)
    assert len(erreurs) == 4


def test_colonnes_manquantes(ecrire):
    with pytest.raises(ValueError, match="colonnes manquantes"):
        lire_achats(ecrire("nom;tarif\na;1\n"))


def test_parcours_complet(tmp_path, ecrire, capsys):
    """Achat importé, liste à vérifier, revente complétée, puis top 10."""
    shutil.copy(RACINE / "reglages.toml", tmp_path)

    def radar(*args):
        code = main(["--reglages", str(tmp_path / "reglages.toml"), *args])
        return code, capsys.readouterr().out
    assert radar("importer-achats", str(ecrire("titre;prix;ean;url\nLego;20;8000500349816;https://x.fr/a\n")))[0] == 0
    assert "Aucune affaire" in radar("top")[1]
    liste = tmp_path / "liste.csv"
    radar("a-verifier", "--csv", str(liste))
    texte = liste.read_text(encoding="utf-8-sig")
    assert ";;;;" in texte
    liste.write_text(texte.replace(";;;;", ";vinted;45;vendu;;4"), encoding="utf-8")
    assert radar("importer-reventes", str(liste))[0] == 0
    code, sortie = radar("top")
    assert code == 0 and "Lego" in sortie and "24,50 €" in sortie
    assert radar("etat")[0] == 0 and radar("collecter", "vinted")[0] == 2
