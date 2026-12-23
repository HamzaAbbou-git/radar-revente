"""Enchères et lots : Stocklear, Moniteur des ventes, Agorastore.

Le prix lu est une mise à prix ou l'enchère en cours, hors frais. Ces offres n'entrent
jamais dans le top 10. Le nom du vendeur n'est pas enregistré.
"""

import re
from datetime import UTC, datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from ..modeles import ENCHERE, Offre, centimes
from . import Lecture, Page, Source

_PARIS = ZoneInfo("Europe/Paris")
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
         "septembre", "octobre", "novembre", "décembre")


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_PARIS)
    return moment.astimezone(UTC).replace(tzinfo=None)


def date_francaise(texte: str, aujourdhui: datetime | None = None) -> datetime | None:
    """« 3 janvier | 18:26 » -> date UTC ; l'année est la prochaine où cette date tombe."""
    m = re.search(r"(\d{1,2})\s+(\w+)\s*\|\s*(\d{1,2}):(\d{2})", texte)
    if not m or m[2].lower() not in _MOIS:
        return None
    ici = aujourdhui or datetime.now(_PARIS)
    mois = _MOIS.index(m[2].lower()) + 1
    annee = ici.year + (mois < ici.month - 1)
    try:
        return _utc(datetime(annee, mois, int(m[1]), int(m[3]), int(m[4])))
    except ValueError:
        return None


class Stocklear(Source):
    nom, libelle = "stocklear", "Stocklear"

    def depart(self, options):
        return ["https://lots.stocklear.fr/"]

    def lire(self, page: Page) -> Lecture:
        offres = []
        for liste in page.json_ld("ItemList"):
            for element in liste.get("itemListElement", []):
                lot = element.get("item") or {}
                vente = lot.get("offers") or {}
                prix = centimes(vente.get("price"))
                if not lot.get("sku") or prix is None:
                    continue
                fin = vente.get("priceValidUntil")
                offres.append(Offre(
                    source=self.nom, ref=str(lot["sku"]), titre=lot["name"], url=element["url"],
                    prix=prix, genre=ENCHERE, categorie=lot.get("category"),
                    fin=_utc(datetime.fromisoformat(fin)) if fin else None))
        return Lecture(offres=offres)


class MoniteurDesVentes(Source):
    nom, libelle = "moniteur", "Moniteur des ventes"
    # Les grands rayons n'affichent aucun lot : ils mènent aux sous-rayons.
    _rayons = ("250/vehicules", "251/maison", "252/loisirs", "253/mode", "225/son-and-image",
               "226/informatique", "227/telephonie", "230/outils")

    def depart(self, options):
        return [f"https://www.moniteurdesventes.com/fr/c/{r}" for r in options.get("rayons", self._rayons)]

    def lire(self, page: Page) -> Lecture:
        doc, offres = page.html, []
        for bloc in doc.css('div[id^="lot-"]'):
            url, titre = bloc.css('a[href*="/l/"]::attr(href)').get(), bloc.css("h3 *::text, h3::text").getall()
            texte = " ".join(bloc.xpath(".//text()[not(ancestor::h3)]").getall())
            prix = re.search(r"(\d[\d\s\u00a0\u202f]*(?:,\d{2})?)\s*€", texte)
            if not (url and titre and prix):
                continue
            offres.append(Offre(
                source=self.nom, ref=bloc.attrib["id"].removeprefix("lot-"),
                titre=" ".join("".join(titre).split())[:300], url=urljoin(page.url, url),
                prix=centimes(prix[1]), genre=ENCHERE, fin=date_francaise(texte)))
        rayons = [] if offres else sorted({
            urljoin(page.url, u) for u in doc.css('a[href*="/fr/c/"]::attr(href)').getall()
            if re.fullmatch(r"/fr/c/\d+/[a-z0-9-]+", u)})
        return Lecture(offres=offres, liens=rayons)


class Agorastore(Source):
    nom, libelle = "agorastore", "Agorastore"
    _rayons = ("cuisine-electromenager/UR5bBNck7LxDEHLskokNb", "mobilier/bn1EQZvIq4A2w7JwXoHRQ",
               "multimedia/brylhVfjX-QmyOVxPu9-n", "sports-et-loisirs/pxbGEBrpfWda5Pvox1FSl",
               "autres-materiels/VY21x5uaYasbh36xeLv1g")

    def depart(self, options):
        return [f"https://www.agorastore.fr/fr/ventes-occasions/{r}"
                for r in options.get("rayons", self._rayons)]

    def lire(self, page: Page) -> Lecture:
        offres = []
        for lien in page.html.css('article a[title][href*="/materiel-occasion/"]'):
            carte = " ".join(lien.xpath("ancestor::article[1]//text()").getall())
            prix = re.search(r"(?:Prix de départ|Enchère actuelle)\s*(\d[\d\s\u00a0\u202f]*(?:,\d{2})?)\s*€", carte)
            if not prix:
                continue
            url = urljoin(page.url, lien.attrib["href"])
            offres.append(Offre(source=self.nom, ref=url.rsplit("/", 1)[1], titre=lien.attrib["title"].strip(),
                                url=url, prix=centimes(prix[1]), genre=ENCHERE))
        return Lecture(offres=offres)
