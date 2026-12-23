"""Canaux Telegram publics, lus par leur page web. Aucun auteur ni abonné n'est enregistré."""

import re
from urllib.parse import urlparse

from ..modeles import BON_PLAN, Offre, centimes
from . import Lecture, Page, Source

_PRIX = re.compile(r"(\d[\d\s\u00a0\u202f.]*(?:,\d{1,2})?)\s*€")
_ANCIEN = re.compile(r"(?:au lieu de|prix barré)\s*" + _PRIX.pattern, re.I)
_INTERNES = ("t.me", "telegram.org", "telegram.me")


class TelegramCanaux(Source):
    nom, libelle = "telegram", "Telegram (canaux publics)"

    def depart(self, options):
        return [f"https://t.me/s/{c}" for c in options.get("canaux", ["PrixaFr"])]

    def lire(self, page: Page) -> Lecture:
        return Lecture(offres=[o for m in page.html.css(".tgme_widget_message[data-post]")
                               if (o := self._offre(m))])

    def _offre(self, message) -> Offre | None:
        bloc = message.css(".tgme_widget_message_text")
        if not bloc:
            return None
        morceaux = bloc[0].xpath(".//text() | .//br")
        texte = "".join("\n" if m.get().startswith("<br") else m.get() for m in morceaux)
        lignes = [ligne.strip() for ligne in texte.splitlines() if ligne.strip()]
        expiree = any("expirée" in ligne.lower() for ligne in lignes[:2])
        if expiree:
            lignes = [ligne.lstrip("❌ ").strip() for ligne in lignes if "offre expirée" not in ligne.lower()]
        elif lignes and lignes[0].startswith("⌛"):
            return None  # annonce de fin d'une sélection, pas une offre
        avec_prix = next((i for i, ligne in enumerate(lignes) if _PRIX.search(ligne)), None)
        if avec_prix is None:
            return None
        prix = centimes(_PRIX.search(lignes[avec_prix])[1])
        ancien = _ANCIEN.search(texte)
        ancien = centimes(ancien[1]) if ancien else None
        ref = message.attrib["data-post"]
        # Le dernier lien vers un magasin est celui de l'offre.
        liens = [u for u in bloc[0].css("a::attr(href)").getall()
                 if u.startswith("http") and urlparse(u).hostname not in _INTERNES]
        url = liens[-1] if liens else f"https://t.me/{ref}"
        return Offre(
            source=self.nom, ref=ref, titre=lignes[0][:200], url=url, prix=prix, genre=BON_PLAN,
            ancien_prix=ancien if ancien and prix is not None and ancien > prix else None,
            en_stock=False if expiree else None,
            enseigne=urlparse(url).hostname.removeprefix("www.") if liens else None)
