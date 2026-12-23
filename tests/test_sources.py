"""Extraits réduits des vraies pages, relevés le 23 décembre 2026."""

import gzip
import json
from datetime import datetime

from radar.modeles import BON_PLAN, CATALOGUE, ENCHERE
from radar.sources import Page, toutes
from radar.sources.encheres import date_francaise

S = toutes()


def lire(nom, url, corps):
    return S[nom].lire(Page(url, corps if isinstance(corps, bytes) else corps.encode()))


def ld(objet):
    return f'<html><script type="application/ld+json">{json.dumps(objet)}</script></html>'


def test_lidl_plan_compresse_du_plus_recent_au_plus_ancien():
    plan = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.lidl.fr/p/a/p100</loc></url>'
            '<url><loc>https://www.lidl.fr/p/b/p200</loc></url></urlset>')
    r = lire("lidl", S["lidl"].depart({})[0], gzip.compress(plan.encode()))
    assert r.fiches == [("200", "https://www.lidl.fr/p/b/p200"), ("100", "https://www.lidl.fr/p/a/p100")]


def test_lidl_fiche():
    [o] = lire("lidl", "https://www.lidl.fr/p/cien-seche/p100412292", ld({
        "@type": "Product", "gtin13": ["4054599531502", "4054599531526"], "name": "Sèche-cheveux",
        "brand": {"@type": "Brand", "name": "CIEN"},
        "offers": [{"@type": "Offer", "price": 24.99, "priceCurrency": "EUR", "availability": "OnlineOnly"}]})).offres
    assert (o.ref, o.prix, o.en_stock, o.marque) == ("100412292", 2499, True, "CIEN")
    assert o.eans == ("4054599531502", "4054599531526")


def test_gifi():
    index = ('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
             '<sitemap><loc>https://www.gifi.fr/sitemap_0-product.xml</loc></sitemap>'
             '<sitemap><loc>https://www.gifi.fr/sitemap_2-image.xml</loc></sitemap></sitemapindex>')
    assert lire("gifi", "https://www.gifi.fr/sitemap_index.xml", index).liens == [
        "https://www.gifi.fr/sitemap_0-product.xml"]
    [o] = lire("gifi", "https://www.gifi.fr/maison/lot/000000000000014525.html", ld({
        "@type": "Product", "name": "Cuillères", "offers": {
            "price": 3.99, "priceCurrency": "EUR", "availability": "http://schema.org/OutOfStock"}})).offres
    assert (o.ref, o.prix, o.en_stock, o.eans) == ("000000000000014525", 399, False, ())


def test_stokomani():
    v = {"id": 7, "title": "Default Title", "price": "4.99", "compare_at_price": "6.99",
         "sku": "34981_8000500349816", "available": True}
    corps = json.dumps({"products": [{"title": "Nutella", "handle": "nutella", "variants": [v]}]})
    url = S["stokomani"].depart({})[0]
    r = lire("stokomani", url, corps)
    [o] = r.offres
    assert (o.prix, o.ancien_prix, o.eans, o.titre) == (499, 699, ("8000500349816",), "Nutella")
    assert r.liens[0].endswith("page=2")
    assert lire("stokomani", url, '{"products": []}').liens == []


def test_bmstores():
    r = lire("bmstores", "https://bmstores.fr/produits/1-x", """
      <a href="https://bmstores.fr/produits/2220-rangement">r</a><a href="https://bmstores.fr/produits/1-x?page=2">2</a>
      <article class="product-miniature" data-id-product="142468">
      <div class="product-title"><a href="https://bmstores.fr/produits/l/142468-lessive"><h6 itemprop="name">Lessive</h6></a></div>
      <span class="price">3,39 €</span><span class="regular-price">5,99 €</span></article>""")
    assert (r.offres[0].ref, r.offres[0].prix, r.offres[0].ancien_prix) == ("142468", 339, 599)
    assert r.liens == ["https://bmstores.fr/produits/2220-rangement"]


def test_bonial_donne_des_dates_sans_prix():
    [o] = lire("bonial", "https://www.bonial.fr/Enseignes/Lidl", ld({
        "@type": "OfferCatalog", "itemListElement": [{"@type": "SaleEvent", "startDate": "2026-12-21",
        "endDate": "2026-12-27", "name": "Lidl Catalogue", "performer": {"name": "Lidl"}}]})).offres
    assert (o.prix, o.genre, o.enseigne) == (None, CATALOGUE, "Lidl")


def test_promocatalogues():
    [o] = lire("promocatalogues", "https://www.promocatalogues.fr/offres-populaires", """
      <a href="/regardez/offres/x?offer=5#page=1" data-offer-id="5"><div class="store-image"><img alt="ALDI"/></div>
      <h3 class="product__name"> Saumon </h3><div class="product-date"> 1 jour </div>
      <div class="product__price-offer"> 9,99 € </div></a>""").offres
    assert (o.titre, o.prix, o.enseigne, o.genre) == ("Saumon", 999, "ALDI", CATALOGUE)
    assert o.url.startswith("https://www.promocatalogues.fr/regardez/") and o.fin


def _message(ref, corps):
    return (f'<div class="tgme_widget_message" data-post="PrixaFr/{ref}"><a class="tgme_widget_message_owner_name">X</a>'
            f'<div class="tgme_widget_message_text">{corps}</div></div>')


def test_telegram():
    page = (_message(1, '<b>Tablette</b><br/><b>1 259,99 €</b> chez <a href="http://Darty.com/">Darty.com</a> au lieu de '
                        '1 329,99 €<br/><a href="https://www.darty.com/t.html">Voir</a>')
            + _message(2, '⌛ Offre expirée<br/><br/>❌ Robot<br/>479 € chez Y, prix barré 890 €')
            + _message(3, "Bonjour à tous") + _message(4, "⌛ Deal du moment terminé<br/>299 €"))
    a, b = lire("telegram", "https://t.me/s/PrixaFr", page).offres
    assert (a.titre, a.prix, a.ancien_prix, a.url, a.genre) == (
        "Tablette", 125999, 132999, "https://www.darty.com/t.html", BON_PLAN)
    assert (b.titre, b.en_stock, b.ancien_prix) == ("Robot", False, 89000)


def test_stocklear_sans_nom_de_vendeur():
    [o] = lire("stocklear", "https://lots.stocklear.fr/", ld({"@type": "ItemList", "itemListElement": [{
        "url": "https://lots.stocklear.fr/enchere/25502", "item": {"@type": "Product", "name": "Lot", "sku": "25502",
        "brand": {"name": "Vendeur SA"}, "offers": {"price": 2300, "priceCurrency": "EUR",
        "seller": {"name": "Vendeur SA"}, "priceValidUntil": "2026-12-24T17:00:00+01:00"}}}]})).offres
    assert (o.prix, o.genre, o.fin) == (230000, ENCHERE, datetime(2026, 12, 24, 16))
    assert "Vendeur" not in repr(o)


def test_moniteur():
    [o] = lire("moniteur", "https://www.moniteurdesventes.com/fr/c/212/x", """
      <div id="lot-9"><a href="/fr/l/9-aerateur"><span>online</span> Jusqu’au 3 janvier | 18:26
      <h3>Aérateur 360 € neuf</h3><p>Mise à prix</p><p>2 €</p></a></div>""").offres
    assert (o.ref, o.prix, o.titre, o.genre) == ("9", 200, "Aérateur 360 € neuf", ENCHERE)
    assert o.url == "https://www.moniteurdesventes.com/fr/l/9-aerateur"


def test_moniteur_grand_rayon_mene_aux_sous_rayons():
    r = lire("moniteur", "https://www.moniteurdesventes.com/fr/c/251/maison",
             '<a href="/fr/c/212/electromenager">x</a><a href="/fr/c/212/electromenager?page=2">y</a>')
    assert r.liens == ["https://www.moniteurdesventes.com/fr/c/212/electromenager"]


def test_date_francaise_passe_a_l_annee_suivante():
    assert date_francaise("3 janvier | 18:26", datetime(2026, 12, 23)) == datetime(2027, 1, 3, 17, 26)
    assert date_francaise("31 février | 10:00", datetime(2026, 2, 1)) is None


def test_agorastore():
    [o] = lire("agorastore", "https://www.agorastore.fr/fr/ventes-occasions/x/y", """
      <article>Nancy (54000)<a title="Engin" href="/fr/materiel-occasion/engin/EWv">Engin</a>
      Enchère actuelle 1 175 € 5 enchères + 40 € de frais</article>""").offres
    assert (o.ref, o.prix, o.genre) == ("EWv", 117500, ENCHERE)
