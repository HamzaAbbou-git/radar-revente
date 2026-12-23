"""Format commun à toutes les sources, et petites conversions."""

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

NEUF = "neuf"            # fiche d'un magasin en ligne
BON_PLAN = "bon_plan"    # message d'un canal public
CATALOGUE = "catalogue"  # promotion de prospectus, en magasin
ENCHERE = "enchere"      # mise à prix : ce n'est PAS un prix d'achat
GENRES = (NEUF, BON_PLAN, CATALOGUE, ENCHERE)


@dataclass(frozen=True)
class Offre:
    """Un produit vu à un prix, à un endroit. `ref` est unique dans sa source."""

    source: str
    ref: str
    titre: str
    url: str
    prix: int | None  # centimes ; None quand la source n'affiche pas de prix
    genre: str = NEUF
    eans: tuple[str, ...] = ()
    ancien_prix: int | None = None  # prix barré annoncé par la source
    en_stock: bool | None = None    # None = inconnu
    marque: str | None = None
    categorie: str | None = None
    enseigne: str | None = None     # magasin, jamais un vendeur particulier
    fin: datetime | None = None     # fin de la promotion ou de l'enchère


def centimes(valeur: object) -> int | None:
    """Convertit « 1 175,50 € », 24.99 ou "4.99" en centimes. None si illisible."""
    if valeur is None or isinstance(valeur, bool):
        return None
    texte = re.sub(r"[\s\u00a0\u202f€]|EUR", "", str(valeur))
    if "," in texte:
        texte = texte.replace(".", "").replace(",", ".")
    try:
        nombre = Decimal(texte)
    except InvalidOperation:
        return None
    if not nombre.is_finite() or nombre < 0:
        return None
    return int((nombre * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def euros(montant: int) -> str:
    """1234 -> « 12,34 € »."""
    signe = "-" if montant < 0 else ""
    entier, reste = divmod(abs(montant), 100)
    return f"{signe}{entier:,}".replace(",", " ") + f",{reste:02d} €"


def ean_valide(valeur: object) -> str | None:
    """Rend l'EAN sur 13 chiffres, ou None s'il est faux ou interne à un magasin."""
    code = str(valeur or "").strip()
    if not re.fullmatch(r"\d{8}|\d{12,14}", code):
        return None
    if len(code) == 14:
        if code[0] != "0":
            return None  # code d'un carton, pas d'un produit
        code = code[1:]
    chiffres = [int(c) for c in code.zfill(13)]
    controle = (10 - sum(c * (3 if i % 2 else 1) for i, c in enumerate(chiffres[:12])) % 10) % 10
    if controle != chiffres[12]:
        return None
    # Codes attribués par le magasin lui-même : ils ne permettent pas de comparer.
    if len(code) == 8:
        return None if code[0] in "02" else code.zfill(13)
    treize = code.zfill(13)
    return None if treize[0] == "2" or treize[:2] in ("02", "04") else treize


def cle_ref(source: str, ref: str) -> str:
    """Clé d'un produit sans EAN, par exemple « gifi:000000000000014525 »."""
    return f"{source}:{ref}"
