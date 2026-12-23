"""Base de données : produits, historique des prix, prix de revente, état des sources.

SQLAlchemy Core permet de passer à PostgreSQL en changeant seulement l'URL.
Les dates sont enregistrées en UTC, sans fuseau.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime

import sqlalchemy as sa

from .modeles import Offre

meta = sa.MetaData()

produits = sa.Table(
    "produits", meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("source", sa.String(40), nullable=False),
    sa.Column("ref", sa.String(200), nullable=False),
    sa.Column("titre", sa.Text, nullable=False),
    sa.Column("url", sa.Text, nullable=False),
    sa.Column("genre", sa.String(20), nullable=False),
    sa.Column("prix", sa.Integer),
    sa.Column("ancien_prix", sa.Integer),
    sa.Column("en_stock", sa.Boolean),
    sa.Column("marque", sa.Text),
    sa.Column("categorie", sa.Text),
    sa.Column("enseigne", sa.Text),
    sa.Column("fin", sa.DateTime),
    sa.Column("vu_premier", sa.DateTime, nullable=False),
    sa.Column("vu_dernier", sa.DateTime, nullable=False),
    sa.UniqueConstraint("source", "ref"),
)
eans = sa.Table(
    "eans", meta,
    sa.Column("produit_id", sa.ForeignKey("produits.id"), primary_key=True),
    sa.Column("ean", sa.String(13), primary_key=True, index=True),
)
historique = sa.Table(
    "historique", meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("produit_id", sa.ForeignKey("produits.id"), nullable=False, index=True),
    sa.Column("prix", sa.Integer, nullable=False),
    sa.Column("vu_le", sa.DateTime, nullable=False),
)
reventes = sa.Table(
    "reventes", meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("cle", sa.String(250), nullable=False, index=True),  # EAN, ou source:ref
    sa.Column("canal", sa.String(40), nullable=False),
    sa.Column("prix", sa.Integer, nullable=False),
    sa.Column("statut", sa.String(10), nullable=False),  # vendu | estime
    sa.Column("observe_le", sa.Date, nullable=False),
    sa.Column("jours_vente", sa.Integer),
    sa.Column("note", sa.Text, nullable=False, default=""),
)
etats = sa.Table(
    "etats_sources", meta,
    sa.Column("source", sa.String(40), primary_key=True),
    sa.Column("dernier_passage", sa.DateTime),
    sa.Column("statut", sa.String(20), nullable=False),  # ok | pause | refus | erreur
    sa.Column("message", sa.Text, nullable=False, default=""),
)


def maintenant() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base:
    def __init__(self, url: str) -> None:
        self.moteur = sa.create_engine(url)
        if self.moteur.dialect.name == "sqlite":
            # Permet de consulter le site pendant qu'une collecte écrit.
            with self.moteur.connect() as cx:
                cx.exec_driver_sql("PRAGMA journal_mode=WAL")
        meta.create_all(self.moteur)

    def enregistrer(self, offres: Iterable[Offre], quand: datetime | None = None) -> int:
        """Ajoute ou met à jour des offres. L'historique ne grandit que si le prix change."""
        quand, nombre = quand or maintenant(), 0
        with self.moteur.begin() as cx:
            for o in offres:
                valeurs = {
                    "titre": o.titre, "url": o.url, "genre": o.genre, "prix": o.prix,
                    "ancien_prix": o.ancien_prix, "en_stock": o.en_stock, "marque": o.marque,
                    "categorie": o.categorie, "enseigne": o.enseigne, "fin": o.fin,
                    "vu_dernier": quand,
                }
                avant = cx.execute(sa.select(produits.c.id, produits.c.prix).where(
                    produits.c.source == o.source, produits.c.ref == o.ref)).first()
                if avant:
                    pid = avant.id
                    cx.execute(produits.update().where(produits.c.id == pid).values(**valeurs))
                else:
                    pid = cx.execute(produits.insert().values(
                        source=o.source, ref=o.ref, vu_premier=quand, **valeurs)).inserted_primary_key[0]
                if o.prix is not None and (not avant or avant.prix != o.prix):
                    cx.execute(historique.insert().values(produit_id=pid, prix=o.prix, vu_le=quand))
                if o.eans:  # une page sans EAN n'efface pas celui déjà connu
                    cx.execute(eans.delete().where(eans.c.produit_id == pid))
                    cx.execute(eans.insert(), [{"produit_id": pid, "ean": e} for e in dict.fromkeys(o.eans)])
                nombre += 1
        return nombre

    def marquer_absent(self, source: str, ref: str) -> None:
        """La fiche n'existe plus : le produit n'est plus achetable."""
        with self.moteur.begin() as cx:
            cx.execute(produits.update().where(
                produits.c.source == source, produits.c.ref == ref
            ).values(en_stock=False, vu_dernier=maintenant()))

    def lignes_produits(self) -> list[dict]:
        """Tous les produits, avec leurs EAN et leur historique de prix."""
        with self.moteur.connect() as cx:
            lignes = {p["id"]: {**p, "eans": [], "prix_vus": []}
                      for p in cx.execute(sa.select(produits)).mappings()}
            for pid, ean in cx.execute(sa.select(eans.c.produit_id, eans.c.ean)):
                lignes[pid]["eans"].append(ean)
            for pid, prix in cx.execute(
                    sa.select(historique.c.produit_id, historique.c.prix).order_by(historique.c.id)):
                lignes[pid]["prix_vus"].append(prix)
        return list(lignes.values())

    def derniers_passages(self, source: str) -> dict[str, datetime]:
        with self.moteur.connect() as cx:
            return dict(tuple(r) for r in cx.execute(sa.select(produits.c.ref, produits.c.vu_dernier)
                                   .where(produits.c.source == source)))

    def refs_suivies(self, source: str) -> set[str]:
        """Produits dont on connaît un prix de revente : à relire en premier."""
        p, prefixe = produits.c, f"{source}:"
        with self.moteur.connect() as cx:
            par_ean = cx.scalars(sa.select(p.ref).join(eans).join(
                reventes, reventes.c.cle == eans.c.ean).where(p.source == source)).all()
            par_ref = cx.scalars(sa.select(reventes.c.cle).where(
                reventes.c.cle.startswith(prefixe, autoescape=True))).all()
        return set(par_ean) | {c.removeprefix(prefixe) for c in par_ref}

    def ajouter_reventes(self, lignes: list[dict]) -> int:
        """Ajoute des prix de revente ; une ligne déjà présente n'est pas comptée deux fois."""
        champs, ajoutees = ("cle", "canal", "prix", "statut", "observe_le", "jours_vente", "note"), 0
        with self.moteur.begin() as cx:
            deja = {tuple(r) for r in cx.execute(sa.select(*(reventes.c[c] for c in champs)))}
            nouvelles = [ligne for ligne in lignes if tuple(ligne[c] for c in champs) not in deja]
            if nouvelles:
                cx.execute(reventes.insert(), nouvelles)
            ajoutees = len(nouvelles)
        return ajoutees

    def lignes_reventes(self, depuis: date) -> list[dict]:
        with self.moteur.connect() as cx:
            return [dict(r) for r in cx.execute(
                sa.select(reventes).where(reventes.c.observe_le >= depuis)).mappings()]

    def produit(self, pid: int) -> dict | None:
        """Un produit, avec ses EAN et son historique daté."""
        with self.moteur.connect() as cx:
            p = cx.execute(sa.select(produits).where(produits.c.id == pid)).mappings().first()
            if p is None:
                return None
            return {**p, "eans": list(cx.scalars(sa.select(eans.c.ean).where(eans.c.produit_id == pid))),
                    "historique": [dict(h) for h in cx.execute(
                        sa.select(historique.c.prix, historique.c.vu_le)
                        .where(historique.c.produit_id == pid).order_by(historique.c.id)).mappings()]}

    def reventes_de(self, cles: list[str]) -> list[dict]:
        with self.moteur.connect() as cx:
            return [dict(r) for r in cx.execute(sa.select(reventes).where(reventes.c.cle.in_(cles))
                                                .order_by(reventes.c.observe_le.desc())).mappings()]

    def supprimer_revente(self, rid: int) -> None:
        with self.moteur.begin() as cx:
            cx.execute(reventes.delete().where(reventes.c.id == rid))

    def noter_etat(self, source: str, statut: str, message: str = "") -> None:
        with self.moteur.begin() as cx:
            cx.execute(etats.delete().where(etats.c.source == source))
            cx.execute(etats.insert().values(
                source=source, statut=statut, message=message, dernier_passage=maintenant()))

    def etat(self, source: str) -> dict | None:
        with self.moteur.connect() as cx:
            ligne = cx.execute(sa.select(etats).where(etats.c.source == source)).mappings().first()
        return dict(ligne) if ligne else None

    def compte(self, source: str) -> int:
        with self.moteur.connect() as cx:
            return cx.scalar(sa.select(sa.func.count()).select_from(produits)
                             .where(produits.c.source == source))
