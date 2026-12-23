"""Mot de passe du site : choix par un lien à usage unique, connexion, limite d'essais."""

import hashlib
import ipaddress
import json
import os
import secrets
import tempfile
from pathlib import Path
from threading import Lock
from time import monotonic, time

from werkzeug.security import check_password_hash, generate_password_hash

LONGUEUR_MIN = 10
DUREE_CODE = 7 * 24 * 3600
ESSAIS, FENETRE = 5, 15 * 60


def _empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()


class Acces:
    """État gardé dans un fichier lisible seulement par le compte du robot."""

    def __init__(self, fichier: Path) -> None:
        self.fichier, self.verrou = fichier, Lock()
        with self.verrou:
            etat = self._lire()
            if "cle" not in etat:
                self._ecrire({**etat, "cle": secrets.token_hex(32)})

    def _lire(self) -> dict:
        try:
            return json.loads(self.fichier.read_text())
        except FileNotFoundError:
            return {}

    def _ecrire(self, etat: dict) -> None:
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        fd, provisoire = tempfile.mkstemp(dir=self.fichier.parent)  # créé en lecture privée
        with os.fdopen(fd, "w") as f:
            json.dump(etat, f)
        os.replace(provisoire, self.fichier)

    @property
    def cle(self) -> str:
        return self._lire()["cle"]

    @property
    def version(self) -> str:
        """Change avec le mot de passe : les anciennes connexions ne sont plus valables."""
        mot = self._lire().get("mot_de_passe")
        return _empreinte(mot)[:16] if mot else ""

    def nouveau_code(self) -> str:
        code = secrets.token_urlsafe(24)
        with self.verrou:
            self._ecrire({**self._lire(), "code": _empreinte(code), "code_fin": time() + DUREE_CODE})
        return code

    def code_valable(self, code: str) -> bool:
        etat = self._lire()
        return bool(etat.get("code")) and time() < etat.get("code_fin", 0) and secrets.compare_digest(
            etat["code"], _empreinte(code))

    def choisir(self, code: str, mot_de_passe: str) -> bool:
        with self.verrou:
            if not self.code_valable(code):
                return False
            self._ecrire({"cle": self._lire()["cle"], "mot_de_passe": generate_password_hash(mot_de_passe)})
            return True

    def verifier(self, mot_de_passe: str) -> bool:
        attendu = self._lire().get("mot_de_passe")
        return bool(attendu) and check_password_hash(attendu, mot_de_passe)


class Limite:
    """Cinq mots de passe faux par connexion Internet, puis quinze minutes d'attente."""

    def __init__(self) -> None:
        self.echecs: dict[str, list[float]] = {}
        self.verrou = Lock()

    @staticmethod
    def _cle(adresse: str | None) -> str:
        try:
            ip = ipaddress.ip_address(adresse or "")
        except ValueError:
            return "inconnue"
        return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)

    def essayer(self, adresse: str | None) -> bool:
        """Compte un essai ; False si la limite est atteinte."""
        with self.verrou:
            debut = monotonic() - FENETRE
            self.echecs = {c: r for c, e in self.echecs.items() if (r := [t for t in e if t > debut])}
            essais = self.echecs.setdefault(self._cle(adresse), [])
            if len(essais) >= ESSAIS:
                return False
            essais.append(monotonic())
            return True

    def oublier(self, adresse: str | None) -> None:
        with self.verrou:
            self.echecs.pop(self._cle(adresse), None)
