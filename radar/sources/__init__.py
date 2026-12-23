"""Une source = un module qui dit quelles pages lire et comment en tirer des offres.

Pour ajouter une source, voir docs/ajouter-une-source.md.
"""

import gzip
import json
from collections.abc import Iterator
from dataclasses import dataclass, field

from parsel import Selector

from ..modeles import Offre


@dataclass(frozen=True)
class Page:
    url: str
    contenu: bytes

    @property
    def octets(self) -> bytes:
        return gzip.decompress(self.contenu) if self.contenu[:2] == b"\x1f\x8b" else self.contenu

    @property
    def texte(self) -> str:
        return self.octets.decode("utf-8", errors="replace")

    @property
    def html(self) -> Selector:
        return Selector(text=self.texte or "<html/>")

    def adresses_plan(self) -> list[tuple[str, str]]:
        """(adresse, date de modification) de chaque entrée d'un plan de site XML."""
        doc = Selector(text=self.texte, type="xml")
        doc.remove_namespaces()
        return [(n.xpath("normalize-space(loc)").get(""), n.xpath("normalize-space(lastmod)").get(""))
                for n in doc.xpath("/urlset/url | /sitemapindex/sitemap")]

    def json_ld(self, genre: str) -> Iterator[dict]:
        """Blocs de données structurées schema.org du type demandé."""
        for bloc in self.html.css('script[type="application/ld+json"]::text').getall():
            try:
                donnees = json.loads(bloc, strict=False)
            except ValueError:
                continue
            for element in donnees if isinstance(donnees, list) else [donnees]:
                if not isinstance(element, dict):
                    continue
                for noeud in element.get("@graph", [element]):
                    types = noeud.get("@type", [])
                    if genre in (types if isinstance(types, list) else [types]):
                        yield noeud


@dataclass
class Lecture:
    offres: list[Offre] = field(default_factory=list)
    liens: list[str] = field(default_factory=list)               # pages de liste à lire ensuite
    fiches: list[tuple[str, str]] = field(default_factory=list)  # (ref, adresse) de fiches produit


class Source:
    nom: str
    libelle: str

    def depart(self, options: dict) -> list[str]:
        """Premières pages à lire. `options` vient de [sources.<nom>] dans reglages.toml."""
        raise NotImplementedError

    def lire(self, page: Page) -> Lecture:
        raise NotImplementedError


def toutes() -> dict[str, Source]:
    from . import catalogues, encheres, magasins, telegram_canaux

    classes = (
        magasins.Lidl, magasins.Stokomani, magasins.Gifi, magasins.BmStores,
        catalogues.Bonial, catalogues.Promocatalogues, telegram_canaux.TelegramCanaux,
        encheres.Stocklear, encheres.MoniteurDesVentes, encheres.Agorastore,
    )
    return {c.nom: c() for c in classes}
