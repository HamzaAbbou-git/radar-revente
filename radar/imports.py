"""Import de prix d'achat et de revente depuis un fichier CSV. Formats : docs/imports-csv.md."""

import csv
import io
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

from .calcul import ESTIME, VENDU
from .modeles import GENRES, NEUF, Offre, centimes, ean_valide

_OUI, _NON = {"oui", "1", "vrai", "true"}, {"non", "0", "faux", "false"}


def _simple(texte: str) -> str:
    sans = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sans.lower()).strip("_")


def _lignes(chemin: str | Path, obligatoires: set[str]) -> list[tuple[int, dict[str, str]]]:
    octets = Path(chemin).read_bytes()
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252")  # export Excel français
    entete = texte.split("\n", 1)[0]
    lecteur = csv.reader(io.StringIO(texte), delimiter=";" if entete.count(";") >= entete.count(",") else ",")
    colonnes = [_simple(c) for c in next(lecteur, [])]
    if manque := obligatoires - set(colonnes):
        raise ValueError(f"colonnes manquantes : {', '.join(sorted(manque))}")
    return [(lecteur.line_num, {c: v.strip() for c, v in zip(colonnes, valeurs)})
            for valeurs in lecteur if any(v.strip() for v in valeurs)]


def _prix(texte: str) -> int:
    montant = centimes(texte)
    if not montant:
        raise ValueError(f"prix illisible : « {texte} »")
    return montant


def _ean(texte: str) -> str:
    code = ean_valide(re.sub(r"[\s']", "", texte))
    if code is None:
        aide = " (Excel l'a abîmé : mets la colonne au format Texte)" if re.search(r"[eE]\+", texte) else ""
        raise ValueError(f"EAN invalide : « {texte} »{aide}")
    return code


def _date(texte: str) -> date:
    if not texte:
        return date.today()
    for forme in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            jour = datetime.strptime(texte, forme).date()
        except ValueError:
            continue
        if jour > date.today():
            raise ValueError(f"date dans le futur : « {texte} »")
        return jour
    raise ValueError(f"date illisible : « {texte} » (attendu 2026-12-23 ou 23/12/2026)")


def _trier(lignes, convertir) -> tuple[list, list[str]]:
    bons, erreurs = [], []
    for numero, ligne in lignes:
        try:
            bons.append(convertir(ligne))
        except ValueError as e:
            erreurs.append(f"ligne {numero} : {e}")
    return bons, erreurs


def lire_achats(chemin: str | Path) -> tuple[list[Offre], list[str]]:
    def convertir(x: dict[str, str]) -> Offre:
        if not x.get("titre"):
            raise ValueError("titre vide")
        url = x.get("url", "")
        if url and not re.match(r"https?://\S+$", url):
            raise ValueError(f"adresse invalide : « {url} »")
        genre = _simple(x.get("genre", "")) or NEUF
        if genre not in GENRES:
            raise ValueError(f"genre inconnu : « {genre} » (attendu : {', '.join(GENRES)})")
        stock = _simple(x.get("en_stock", ""))
        if stock and stock not in _OUI | _NON:
            raise ValueError(f"en_stock illisible : « {stock} » (attendu : oui ou non)")
        ean = _ean(x["ean"]) if x.get("ean") else None
        prix = _prix(x["prix"])
        ancien = _prix(x["ancien_prix"]) if x.get("ancien_prix") else None
        return Offre(
            source=_simple(x.get("source", "")) or "csv", ref=x.get("ref") or ean or url or x["titre"],
            titre=x["titre"], url=url, prix=prix, genre=genre, eans=(ean,) if ean else (),
            ancien_prix=ancien, en_stock=None if not stock else stock in _OUI,
            marque=x.get("marque") or None, categorie=x.get("categorie") or None,
            enseigne=x.get("enseigne") or None)
    return _trier(_lignes(chemin, {"titre", "prix"}), convertir)


def valider_revente(x: dict[str, str], canaux: set[str]) -> dict:
    """Transforme une saisie (CSV ou site) en relevé. ValueError explique ce qui ne va pas."""
    cle = _ean(x["ean"]) if x.get("ean") else x.get("cle", "")
    if not re.fullmatch(r"\d{13}|[a-z0-9_-]+:.+", cle):
        raise ValueError("il faut un ean, ou une cle comme gifi:000000000000014525")
    canal = _simple(x.get("canal", ""))
    if canal not in canaux:
        raise ValueError(f"canal inconnu : « {x.get('canal', '')} » (connus : {', '.join(sorted(canaux))})")
    statut = _simple(x.get("statut", ""))
    if statut not in (VENDU, ESTIME):
        raise ValueError("statut attendu : vendu (vente conclue) ou estime")
    jours = x.get("jours_vente", "")
    if jours and not re.fullmatch(r"[0-9]{1,4}", jours):
        raise ValueError(f"jours_vente illisible : « {jours} »")
    return {"cle": cle, "canal": canal, "prix": _prix(x.get("prix_revente", "")), "statut": statut,
            "observe_le": _date(x.get("date", "")), "jours_vente": int(jours) if jours else None,
            "note": x.get("note", "")}


def lire_reventes(chemin: str | Path, canaux: set[str]) -> tuple[list[dict], list[str]]:
    """Une ligne sans prix_revente est ignorée : elle vient d'une liste « à vérifier » non remplie."""
    lignes = _lignes(chemin, {"canal", "prix_revente", "statut"})
    return _trier([(n, x) for n, x in lignes if x.get("prix_revente")],
                  lambda x: valider_revente(x, canaux))


COLONNES_A_VERIFIER = ["ean", "cle", "titre", "prix_achat", "source", "url",
                       "canal", "prix_revente", "statut", "date", "jours_vente"]


def ecrire_a_verifier(chemin: str | Path, produits: list[dict]) -> None:
    """Fichier à compléter puis à redonner à « radar importer-reventes »."""
    with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
        sortie = csv.writer(f, delimiter=";")
        sortie.writerow(COLONNES_A_VERIFIER)
        for p in produits:
            # Un texte qui commence par = + - @ serait lu comme une formule par un tableur.
            titre = "'" + p["titre"] if p["titre"][:1] in "=+-@" else p["titre"]
            sortie.writerow([p["eans"][0] if p["eans"] else "", f"{p['source']}:{p['ref']}", titre,
                             f"{p['prix'] / 100:.2f}".replace(".", ","), p["source"], p["url"],
                             "", "", "", "", ""])


