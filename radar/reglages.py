"""Lecture de reglages.toml et du fichier .env."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .modeles import centimes


@dataclass(frozen=True)
class Canal:
    nom: str
    commission_pct: float = 0.0
    fixe: int = 0
    envoi: int = 0
    emballage: int = 0


@dataclass(frozen=True)
class Reglages:
    base: str = "sqlite:///donnees/radar.db"
    secondes_entre_pages: float = 5.0
    pages_max: int = 200
    sources: dict = field(default_factory=dict)
    taille: int = 10
    marge_min: int = 500
    fraicheur_jours: int = 3
    revente_valable_jours: int = 180
    prix_achat_max: int | None = None
    cotisations_pct: float = 0.0
    livraison_achat: dict[str, int] = field(default_factory=dict)
    canaux: dict[str, Canal] = field(default_factory=dict)


def charger(chemin: str | Path = "reglages.toml") -> Reglages:
    chemin = Path(chemin)
    load_dotenv(chemin.resolve().parent / ".env")
    brut = tomllib.loads(chemin.read_text(encoding="utf-8"))
    collecte, top = brut.get("collecte", {}), brut.get("top", {})
    pause = float(collecte.get("secondes_entre_pages", 5))
    if pause < 2:
        raise ValueError("secondes_entre_pages doit valoir au moins 2 : le robot lit lentement.")
    url = brut.get("general", {}).get("base", Reglages.base)
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        fichier = chemin.resolve().parent / url.removeprefix("sqlite:///")
        fichier.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{fichier}"
    return Reglages(
        base=os.environ.get("RADAR_BASE", url),
        secondes_entre_pages=pause,
        pages_max=int(collecte.get("pages_max", 200)),
        sources=brut.get("sources", {}),
        taille=int(top.get("taille", 10)),
        marge_min=centimes(top.get("marge_min_euros", 5)),
        fraicheur_jours=int(top.get("fraicheur_jours", 3)),
        revente_valable_jours=int(top.get("revente_valable_jours", 180)),
        prix_achat_max=centimes(top.get("prix_achat_max_euros")),
        cotisations_pct=float(brut.get("calcul", {}).get("cotisations_pct", 0)),
        livraison_achat={s: centimes(v) for s, v in brut.get("livraison_achat", {}).items()},
        canaux={
            nom: Canal(nom, float(c.get("commission_pct", 0)),
                       *(centimes(c.get(k, 0)) for k in ("fixe", "envoi", "emballage")))
            for nom, c in brut.get("canaux", {}).items()
        },
    )
