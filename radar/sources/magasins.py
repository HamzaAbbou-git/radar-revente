"""Magasins en ligne : Lidl, Stokomani, GiFi et B&M."""

import json
import re

from ..modeles import Offre, centimes, ean_valide
from . import Lecture, Page, Source


def _liste(valeur) -> list:
    return valeur if isinstance(valeur, list) else [] if valeur is None else [valeur]


def _nom(valeur) -> str | None:
    return (valeur.get("name") if isinstance(valeur, dict) else valeur) or None


def _disponible(valeur) -> bool | None:
    mot = str(valeur or "").rsplit("/", 1)[-1]
    if mot in ("InStock", "OnlineOnly", "LimitedAvailability"):
        return True
    if mot in ("OutOfStock", "SoldOut", "Discontinued", "InStoreOnly", "PreOrder"):
        return False
    return None


def offre_schema(source: str, ref: str, page: Page) -> list[Offre]:
    """Lit la fiche produit schema.org d'une page, si elle en a une."""
    for p in page.json_ld("Product"):
        ventes = [v for v in _liste(p.get("offers")) if isinstance(v, dict)
                  and v.get("priceCurrency", "EUR") == "EUR"]
        prix = [(c, v) for v in ventes if (c := centimes(v.get("price"))) is not None]
        if not prix or not p.get("name"):
            continue
        montant, vente = min(prix, key=lambda x: x[0])
        codes = [c for champ in ("gtin13", "gtin", "gtin14", "gtin8", "gtin12") for c in _liste(p.get(champ))]
        return [Offre(
            source=source, ref=ref, titre=str(p["name"]).strip(), url=page.url, prix=montant,
            eans=tuple(dict.fromkeys(e for c in codes if (e := ean_valide(c)))),
            en_stock=_disponible(vente.get("availability")),
            marque=_nom(p.get("brand")), categorie=_nom(p.get("category")),
        )]
    return []


class Lidl(Source):
    nom, libelle = "lidl", "Lidl"
    _fiche = re.compile(r"/p/[^/]+/p(\d+)")

    def depart(self, options):
        return ["https://www.lidl.fr/p/export/FR/fr/product_sitemap.xml.gz"]

    def lire(self, page):
        if "sitemap" in page.url:
            fiches = [(m[1], url) for url, _ in page.adresses_plan() if (m := self._fiche.search(url))]
            # Les numéros les plus grands sont les produits les plus récents.
            return Lecture(fiches=sorted(fiches, key=lambda f: int(f[0]), reverse=True))
        m = self._fiche.search(page.url)
        return Lecture(offres=offre_schema(self.nom, m[1], page) if m else [])


class Gifi(Source):
    nom, libelle = "gifi", "GiFi"
    _fiche = re.compile(r"/(\d{18})\.html")

    def depart(self, options):
        return ["https://www.gifi.fr/sitemap_index.xml"]

    def lire(self, page):
        if page.url.endswith("sitemap_index.xml"):
            return Lecture(liens=[u for u, _ in page.adresses_plan() if u.endswith("-product.xml")])
        if page.url.endswith(".xml"):
            plan = sorted(page.adresses_plan(), key=lambda x: x[1], reverse=True)
            return Lecture(fiches=[(m[1], u) for u, _ in plan if (m := self._fiche.search(u))])
        m = self._fiche.search(page.url)
        return Lecture(offres=offre_schema(self.nom, m[1], page) if m else [])


class Stokomani(Source):
    nom, libelle = "stokomani", "Stokomani"
    _liste = "https://www.stokomani.fr/collections/all/products.json?limit=250&page="

    def depart(self, options):
        return [self._liste + "1"]

    def lire(self, page):
        articles = json.loads(page.texte)["products"]
        offres = [o for a in articles for v in a["variants"] if (o := self._offre(a, v))]
        suite = [self._liste + str(int(page.url.rsplit("=", 1)[1]) + 1)] if articles else []
        return Lecture(offres=offres, liens=suite)

    def _offre(self, article, variante):
        prix = centimes(variante.get("price"))
        if prix is None:
            return None
        titre = article["title"].strip()
        if variante.get("title") not in (None, "", "Default Title"):
            titre += f" - {variante['title']}"
        # Le code-barres est à la fin de la référence interne : « 34981_8000500349816 ».
        ean = ean_valide((variante.get("sku") or "").rsplit("_", 1)[-1])
        ancien = centimes(variante.get("compare_at_price"))
        return Offre(
            source=self.nom, ref=str(variante["id"]), titre=titre, prix=prix,
            url=f"https://www.stokomani.fr/products/{article['handle']}?variant={variante['id']}",
            eans=(ean,) if ean else (), ancien_prix=ancien if ancien and ancien > prix else None,
            en_stock=variante.get("available"), categorie=article.get("product_type") or None,
        )


class BmStores(Source):
    nom, libelle = "bmstores", "B&M"
    _rayon = re.compile(r"https://bmstores\.fr/produits/\d+-[a-z0-9-]+")
    _rayons = ("2033-bonsplans", "3552-arrivages-decembre", "2211-maison-deco", "2343-univers-enfant",
               "2317-loisirs-fetes-cadeaux", "2305-petit-electromenager", "2596-brico-auto",
               "2443-hygiene-beaute-mode", "2553-jardin-plein-air", "1416-animalerie",
               "2406-alimentation-boisson")

    def depart(self, options):
        return [f"https://bmstores.fr/produits/{r}" for r in options.get("rayons", self._rayons)]

    def lire(self, page):
        doc, offres = page.html, []
        for a in doc.css("article.product-miniature"):
            titre = a.css('[itemprop="name"]::text').get("").strip()
            url = a.css(".product-title a::attr(href)").get()
            prix = centimes(a.css(".price::text").get())
            if not (titre and url and prix is not None):
                continue
            ancien = centimes(a.css(".regular-price::text").get())
            offres.append(Offre(
                source=self.nom, ref=a.attrib["data-id-product"], titre=titre, url=url, prix=prix,
                ancien_prix=ancien if ancien and ancien > prix else None,
                marque=(a.css(".product-brand a::text").get() or "").strip() or None,
            ))
        # robots.txt interdit les pages 2 et suivantes : on lit la première page de chaque sous-rayon.
        rayons = {u for u in doc.css("a::attr(href)").getall() if self._rayon.fullmatch(u)}
        return Lecture(offres=offres, liens=sorted(rayons))
