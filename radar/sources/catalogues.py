"""Prospectus : Bonial (dates des catalogues) et Promocatalogues (promotions avec prix)."""

import re
from datetime import datetime, time, timedelta
from urllib.parse import quote, urljoin

from ..base import maintenant
from ..modeles import CATALOGUE, Offre, centimes
from . import Lecture, Page, Source


class Bonial(Source):
    """Bonial interdit aux robots son lecteur de catalogues : on ne lit que la liste et les dates."""

    nom, libelle = "bonial", "Bonial"

    def depart(self, options):
        return [f"https://www.bonial.fr/Enseignes/{quote(e)}" for e in options.get("enseignes", ["Lidl"])]

    def lire(self, page: Page) -> Lecture:
        offres = {}
        for liste in page.json_ld("OfferCatalog"):
            for c in liste.get("itemListElement", []):
                try:
                    fin = datetime.combine(datetime.fromisoformat(c["endDate"]).date(), time(22, 59))
                except (KeyError, ValueError):
                    continue
                enseigne = (c.get("performer") or {}).get("name") or c.get("name", "")
                ref = f"{enseigne}-{c.get('startDate')}-{c['endDate']}"
                offres[ref] = Offre(
                    source=self.nom, ref=ref, url=c.get("url") or page.url, prix=None, genre=CATALOGUE,
                    titre=f"Catalogue {enseigne} du {c.get('startDate')} au {c['endDate']}",
                    enseigne=enseigne, fin=fin)
        return Lecture(offres=list(offres.values()))


class Promocatalogues(Source):
    nom, libelle = "promocatalogues", "Promocatalogues"

    def depart(self, options):
        pages = ("offres-populaires", "nouveaux-offres", "offres-les-mieux-notees")
        return [f"https://www.promocatalogues.fr/{p}" for p in options.get("pages", pages)]

    def lire(self, page: Page) -> Lecture:
        offres = []
        for a in page.html.css("a[data-offer-id]"):
            titre = " ".join(a.css(".product__name::text").getall()).strip()
            prix = centimes(a.css(".product__price-offer::text").get())
            if not titre or prix is None:
                continue
            reste = re.match(r"\s*(\d+) jour", a.css(".product-date::text").get(""))
            fin = maintenant() + timedelta(days=int(reste[1])) if reste else None
            offres.append(Offre(
                source=self.nom, ref=a.attrib["data-offer-id"], titre=titre, prix=prix, genre=CATALOGUE,
                url=urljoin(page.url, a.attrib["href"]),
                enseigne=a.css(".store-image img::attr(alt)").get(), fin=fin))
        return Lecture(offres=offres)
