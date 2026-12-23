"""Choix du top 10 et des produits dont il faut chercher le prix de revente."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .base import Base, maintenant
from .calcul import ESTIME, Marge, meilleure_marge, resumer_reventes
from .modeles import CATALOGUE, ENCHERE, cle_ref, euros
from .reglages import Reglages


@dataclass(frozen=True)
class Affaire:
    produit: dict
    marge: Marge
    livraison_connue: bool


@dataclass(frozen=True)
class AVerifier:
    produit: dict
    baisse: float  # 0.4 = -40 %
    raison: str


@dataclass
class Resultat:
    affaires: list[Affaire] = field(default_factory=list)
    a_verifier: list[AVerifier] = field(default_factory=list)
    examines: int = 0
    sans_revente: int = 0


def cles(produit: dict) -> list[str]:
    return [*produit["eans"], cle_ref(produit["source"], produit["ref"])]


def achetable(p: dict, reglages: Reglages, quand: datetime) -> bool:
    return (p["genre"] != ENCHERE and p["prix"] is not None and p["en_stock"] is not False
            and p["vu_dernier"] >= quand - timedelta(days=reglages.fraicheur_jours)
            and (p["fin"] is None or p["fin"] >= quand)
            and (reglages.prix_achat_max is None or p["prix"] <= reglages.prix_achat_max))


def _baisse(p: dict) -> tuple[float, str]:
    """Baisse par rapport au plus haut prix relevé, sinon au prix barré de la source."""
    releve = max(p["prix_vus"], default=0)
    if releve > p["prix"]:
        return 1 - p["prix"] / releve, f"relevé à {euros(releve)} auparavant"
    if (p["ancien_prix"] or 0) > p["prix"]:
        return 1 - p["prix"] / p["ancien_prix"], f"prix barré annoncé {euros(p['ancien_prix'])}"
    return 0.0, ""


def preparer(base: Base, reglages: Reglages, quand: datetime | None = None) -> Resultat:
    quand = quand or maintenant()
    releves: dict[str, list[dict]] = {}
    for r in base.lignes_reventes((quand - timedelta(days=reglages.revente_valable_jours)).date()):
        releves.setdefault(r["cle"], []).append(r)

    def cout(p: dict) -> int:
        return p["prix"] + reglages.livraison_achat.get(p["source"], 0)

    resultat, deja = Resultat(), set()
    # Du moins cher au plus cher : un même EAN n'est retenu qu'une fois, au meilleur prix.
    for p in sorted((p for p in base.lignes_produits() if achetable(p, reglages, quand)), key=cout):
        if deja & set(p["eans"]):
            continue
        deja |= set(p["eans"])
        resultat.examines += 1
        reventes = resumer_reventes([r for c in cles(p) for r in releves.get(c, [])], quand.date())
        marge = meilleure_marge(p["prix"], reglages.livraison_achat.get(p["source"], 0), reventes, reglages)
        if marge is None:
            resultat.sans_revente += 1
            resultat.a_verifier.append(AVerifier(p, *_baisse(p)))
        elif marge.net >= reglages.marge_min:
            resultat.affaires.append(Affaire(p, marge, p["source"] in reglages.livraison_achat))
    resultat.affaires.sort(key=lambda a: (-a.marge.score, -a.marge.net))
    del resultat.affaires[reglages.taille:]
    # Baisse, puis EAN connu (recherche plus sûre), puis prix.
    resultat.a_verifier.sort(key=lambda v: (-round(v.baisse, 2), not v.produit["eans"], -v.produit["prix"]))
    return resultat


def details(a: Affaire) -> list[str]:
    """Lignes de texte communes à l'écran et à Telegram."""
    p, m, r = a.produit, a.marge, a.marge.revente
    lieu = p["enseigne"] or p["source"]
    achat = f"Acheter : {euros(p['prix'])} chez {lieu}"
    if p["genre"] == CATALOGUE:
        achat += " (prospectus, en magasin)"
    elif not a.livraison_connue:
        achat += " (livraison d'achat non comptée)"
    if p["en_stock"] is None:
        achat += ", stock inconnu"
    if r.statut == ESTIME:
        origine = "prix ESTIMÉ, à confirmer"
    else:
        origine = f"prix vendu, {r.nombre} relevé{'s' if r.nombre > 1 else ''}"
    delai = f"environ {r.jours:g} j" if r.jours is not None else "délai inconnu"
    return [achat, f"Revendre : {euros(r.prix)} sur {r.canal} ({origine}, {delai})",
            f"Gain net : {euros(m.net)} ({m.roi:.0%} du coût)"]
