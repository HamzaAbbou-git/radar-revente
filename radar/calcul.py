"""Marge nette par canal de revente et Flip Score. Tout est expliqué dans docs/calcul.md."""

from dataclasses import dataclass
from datetime import date
from statistics import median, quantiles

from .reglages import Canal, Reglages

VENDU, ESTIME = "vendu", "estime"


@dataclass(frozen=True)
class Revente:
    """Ce qu'on sait du prix de revente d'un produit sur un canal."""

    canal: str
    prix: int             # prix prudent, utilisé pour la marge
    statut: str           # vendu | estime
    nombre: int           # nombre de relevés utilisés
    jours: float | None   # délai de vente médian, None si inconnu
    age: int              # âge en jours du relevé le plus récent


@dataclass(frozen=True)
class Marge:
    revente: Revente
    cout: int   # achat et livraison d'achat
    net: int    # bénéfice net
    roi: float  # bénéfice / coût
    score: int


def resumer_reventes(releves: list[dict], aujourdhui: date) -> list[Revente]:
    """Un résumé par canal. Les ventes conclues priment toujours sur les estimations."""
    par_canal: dict[str, list[dict]] = {}
    for r in releves:
        par_canal.setdefault(r["canal"], []).append(r)
    resume = []
    for canal, lignes in par_canal.items():
        vendus = [r for r in lignes if r["statut"] == VENDU]
        retenus = vendus or lignes
        prix = [r["prix"] for r in retenus]
        # Prix prudent : le plus bas, ou le quart inférieur à partir de 4 relevés.
        prudent = min(prix) if len(prix) < 4 else round(quantiles(prix, n=4, method="inclusive")[0])
        delais = [r["jours_vente"] for r in retenus if r["jours_vente"] is not None]
        resume.append(Revente(
            canal=canal, prix=prudent, statut=VENDU if vendus else ESTIME, nombre=len(prix),
            jours=median(delais) if delais else None,
            age=max(0, (aujourdhui - max(r["observe_le"] for r in retenus)).days)))
    return resume


def calculer_marge(prix_achat: int, livraison: int, revente: Revente, canal: Canal,
                   cotisations_pct: float = 0.0) -> Marge:
    cout = prix_achat + livraison
    retenue = round(revente.prix * (canal.commission_pct + cotisations_pct) / 100)
    net = revente.prix - retenue - canal.fixe - canal.envoi - canal.emballage - cout
    roi = net / cout if cout else float(net > 0)
    return Marge(revente, cout, net, roi, flip_score(net, roi, cout, revente))


def flip_score(net: int, roi: float, cout: int, revente: Revente) -> int:
    """Note sur 100 : gain 35, vitesse 30, fiabilité du prix 25, capital bloqué 10."""
    if net <= 0:
        return 0
    gain = 20 * min(net / 3000, 1) + 15 * min(roi, 1)
    # La vitesse est divisée par deux tous les 14 jours ; délai inconnu = note basse.
    vitesse = 8 if revente.jours is None else 30 * 0.5 ** (revente.jours / 14)
    if revente.statut == VENDU:
        fiabilite = 25 - (0 if revente.nombre >= 3 else 7) - (0 if revente.age <= 60 else 8)
    else:
        fiabilite = 5
    capital = 10 * max(0.0, 1 - cout / 30000)
    return round(gain + vitesse + fiabilite + capital)


def meilleure_marge(prix_achat: int, livraison: int, reventes: list[Revente], reglages: Reglages) -> Marge | None:
    marges = [calculer_marge(prix_achat, livraison, r, reglages.canaux[r.canal], reglages.cotisations_pct)
              for r in reventes if r.canal in reglages.canaux]
    return max(marges, key=lambda m: (m.score, m.net), default=None)
