"""Moteur de collecte : une source à la fois, une page à la fois, lentement.

Le robot donne son vrai nom, respecte robots.txt et s'arrête au premier refus.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from time import monotonic
from urllib.parse import urlsplit

from crawlee import ConcurrencySettings, Request
from crawlee._utils.robots import RobotsTxtFile
from crawlee.crawlers import BasicCrawlingContext, HttpCrawler, HttpCrawlingContext
from crawlee.http_clients import HttpxHttpClient
from crawlee.storage_clients import MemoryStorageClient
from crawlee.storages import RequestQueue

from .base import Base
from .reglages import Reglages
from .sources import Lecture, Page, Source

NOM_ROBOT = "RadarReventeBot"
AGENT = f"{NOM_ROBOT}/0.1 (robot personnel de veille de prix)"
REFUS = {401, 403, 407, 451}
TROP_VITE = {429, 503}
VERIFICATION = (b"captcha-delivery.com", b"challenges.cloudflare.com", b"/cdn-cgi/challenge-platform/h/",
                b"_Incapsula_Resource", b"px-captcha")

journal = logging.getLogger("radar")


class Arret(Exception):
    """La source ne doit plus être lue pendant ce passage."""

    def __init__(self, statut: str, message: str) -> None:
        super().__init__(message)
        self.statut = statut


@dataclass
class Bilan:
    source: str
    statut: str = "ok"
    message: str = ""
    pages: int = 0
    offres: int = 0
    erreurs: int = 0


def _hote(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def choisir_fiches(fiches: list[tuple[str, str]], suivies: set[str], vues: dict, limite: int
                   ) -> list[tuple[str, str]]:
    """D'abord les produits suivis, puis les jamais lus, puis les plus anciennement lus."""
    def rang(fiche):
        ref = fiche[0]
        if ref in suivies:
            return (0, 0.0)
        return (2, vues[ref].timestamp()) if ref in vues else (1, 0.0)
    return sorted(dict(fiches).items(), key=rang)[:max(limite, 0)]


class Collecte:
    def __init__(self, source: Source, base: Base, reglages: Reglages) -> None:
        self.source, self.base, self.reglages = source, base, reglages
        self.bilan = Bilan(source.nom)
        self.client = HttpxHttpClient(header_generator=None, headers={"User-Agent": AGENT})
        self.pause = reglages.secondes_entre_pages
        self.dernier = 0.0
        self.regles: dict[str, RobotsTxtFile] = {}
        self.fiches: list[tuple[str, str]] = []
        self.arret: Arret | None = None
        self.suite_erreurs = 0

    async def _attendre(self) -> None:
        await asyncio.sleep(max(0.0, self.dernier + self.pause - monotonic()))
        self.dernier = monotonic()

    async def _autorise(self, url: str) -> bool:
        morceaux = urlsplit(url)
        origine = f"{morceaux.scheme}://{morceaux.netloc}"
        if origine not in self.regles:
            await self._attendre()
            try:
                reponse = await self.client.send_request(f"{origine}/robots.txt", timeout=timedelta(seconds=20))
            except Exception as e:
                raise Arret("erreur", f"robots.txt illisible sur {origine} ({type(e).__name__})") from e
            if reponse.status_code in REFUS:
                raise Arret("refus", f"robots.txt refusé (code {reponse.status_code})")
            if reponse.status_code in TROP_VITE or reponse.status_code >= 500:
                raise Arret("pause", f"robots.txt indisponible (code {reponse.status_code})")
            texte = (await reponse.read()).decode("utf-8-sig", errors="replace") if reponse.status_code < 400 else ""
            regles = await RobotsTxtFile.from_content(origine, texte)
            self.pause = max(self.pause, float(regles.get_crawl_delay(NOM_ROBOT) or 0))
            self.regles[origine] = regles
        return self.regles[origine].is_allowed(url, NOM_ROBOT)

    async def _demandes(self, adresses: list[tuple[str | None, str]]) -> list[Request]:
        demandes = []
        for ref, url in adresses:
            if await self._autorise(url):
                demandes.append(Request.from_url(url, user_data={"ref": ref} if ref else {}))
            else:
                journal.warning("%s : robots.txt interdit %s", self.source.nom, url)
        return demandes

    def _stopper(self, robot: HttpCrawler, arret: Arret) -> None:
        self.arret = arret
        robot.stop()

    def _erreur(self, robot: HttpCrawler, url: str, raison: str) -> None:
        journal.warning("%s : %s (%s)", self.source.nom, raison, url)
        self.bilan.erreurs += 1
        self.suite_erreurs += 1
        if self.suite_erreurs >= 5:
            self._stopper(robot, Arret("erreur", f"5 erreurs de suite, la dernière : {raison}"))

    async def _traiter(self, robot: HttpCrawler, contexte: HttpCrawlingContext) -> None:
        if self.arret:
            return
        demande, code = contexte.request, contexte.http_response.status_code
        ref = demande.user_data.get("ref")
        self.bilan.pages += 1
        if code in REFUS:
            return self._stopper(robot, Arret("refus", f"accès refusé (code {code})"))
        if code in TROP_VITE:
            return self._stopper(robot, Arret("pause", f"le site demande de ralentir (code {code})"))
        if code in (404, 410) and ref:
            self.base.marquer_absent(self.source.nom, str(ref))
            return None
        if code >= 400:
            return self._erreur(robot, demande.url, f"code {code}")
        url = demande.loaded_url or demande.url
        if _hote(url) != _hote(demande.url):
            return self._erreur(robot, demande.url, f"redirection vers {_hote(url)}")
        contenu = await contexte.http_response.read()
        try:
            lecture = self.source.lire(Page(url, contenu))
        except Exception as e:
            journal.debug("lecture impossible", exc_info=True)
            lecture, raison = Lecture(), f"page illisible ({type(e).__name__})"
        else:
            raison = ""
        if not (lecture.offres or lecture.liens or lecture.fiches):
            if any(marque in contenu for marque in VERIFICATION):
                return self._stopper(robot, Arret("refus", "le site affiche une page de vérification"))
            if raison:
                return self._erreur(robot, url, raison)
        self.suite_erreurs = 0
        self.bilan.offres += self.base.enregistrer(lecture.offres)
        self.fiches += lecture.fiches
        if lecture.liens:
            await contexte.add_requests(await self._demandes([(None, u) for u in lecture.liens]))
        return None

    async def _parcourir(self, demandes: list[Request], limite: int) -> None:
        if not demandes or limite <= 0 or self.arret:
            return
        stockage = MemoryStorageClient()
        robot = HttpCrawler(
            http_client=self.client,
            storage_client=stockage,
            request_manager=await RequestQueue.open(alias=f"{self.source.nom}-{id(demandes)}",
                                                    storage_client=stockage),
            use_session_pool=False,
            retry_on_blocked=False,
            max_request_retries=1,
            max_requests_per_crawl=limite,
            concurrency_settings=ConcurrencySettings(max_concurrency=1, desired_concurrency=1),
            request_handler_timeout=timedelta(minutes=5),
            ignore_http_error_status_codes=range(400, 600),
            configure_logging=False,
        )

        @robot.pre_navigation_hook
        async def ralentir(_: BasicCrawlingContext) -> None:
            await self._attendre()

        @robot.router.default_handler
        async def traiter(contexte: HttpCrawlingContext) -> None:
            try:
                await self._traiter(robot, contexte)
            except Arret as arret:
                self._stopper(robot, arret)

        @robot.failed_request_handler
        async def echec(contexte: BasicCrawlingContext, erreur: Exception) -> None:
            self._erreur(robot, contexte.request.url, f"échec ({type(erreur).__name__})")

        await robot.run(demandes)

    async def lancer(self) -> Bilan:
        nom, limite = self.source.nom, self.reglages.pages_max
        try:
            depart = self.source.depart(self.reglages.sources.get(nom, {}))
            demandes = await self._demandes([(None, u) for u in depart])
            if not demandes:
                raise Arret("refus", "robots.txt interdit les pages de départ")
            await self._parcourir(demandes, limite)
            choisies = choisir_fiches(self.fiches, self.base.refs_suivies(nom),
                                      self.base.derniers_passages(nom), limite - self.bilan.pages)
            if not self.arret:
                await self._parcourir(await self._demandes(choisies), limite - self.bilan.pages)
        except Arret as arret:
            self.arret = arret
        if self.arret:
            self.bilan.statut, self.bilan.message = self.arret.statut, str(self.arret)
        elif not self.bilan.offres:
            self.bilan.statut, self.bilan.message = "erreur", "aucune offre lue : le site a peut-être changé"
        self.base.noter_etat(nom, self.bilan.statut, self.bilan.message)
        return self.bilan


async def collecter(sources: list[Source], base: Base, reglages: Reglages) -> list[Bilan]:
    """Lit les sources l'une après l'autre. Une source en refus attend « radar reactiver »."""
    bilans = []
    for source in sources:
        etat = base.etat(source.nom)
        if etat and etat["statut"] == "refus":
            bilans.append(Bilan(source.nom, "refus", f"en pause : {etat['message']}"))
            continue
        try:
            bilan = await Collecte(source, base, reglages).lancer()
        except Exception as e:  # une source cassée ne doit pas empêcher les suivantes
            journal.exception("%s : erreur inattendue", source.nom)
            bilan = Bilan(source.nom, "erreur", type(e).__name__)
            base.noter_etat(source.nom, "erreur", type(e).__name__)
        journal.info("%s : %s, %d pages, %d offres %s", bilan.source, bilan.statut,
                     bilan.pages, bilan.offres, bilan.message)
        bilans.append(bilan)
    return bilans
