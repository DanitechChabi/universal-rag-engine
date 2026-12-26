# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mode hébergé (ADR-0045) : tout Ragoria dans un seul conteneur, pour un hébergeur à application unique.

``python -m urag_desktop.hosted`` démarre PostgreSQL, Qdrant, l'API et le worker comme le lanceur
du poste (un seul exemplaire des modèles en mémoire, partagé par l'API et le worker), mais en mode
Server : comptes multiples, connexion par mot de passe, cookies ``Secure``, écoute sur ``0.0.0.0``.

Variables lues :

- ``PORT`` : port d'écoute (fourni par l'hébergeur ; 8080 par défaut) ;
- ``URAG_DATA_DIR`` : dossier conservé entre deux déploiements (``/data`` par défaut) ; il contient la
  base, l'index, les modèles, les dépôts et ``profile.json`` (secrets tirés au hasard, fichier 600) ;
- ``URAG_ADMIN_PASSWORD`` : mot de passe du compte ``admin``, exigé au premier démarrage seulement
  (12 caractères au moins), jamais écrit dans les journaux ; ensuite, il se change dans « Mon compte » ;
- ``URAG_DEMO_SERVICE_PASSWORD`` (facultatif, 24 caractères au moins) : mot de passe du compte de
  service ``site-demo`` (ou ``URAG_DEMO_SERVICE_LOGIN``) de la démonstration publique, le même que
  ``RAGORIA_DEMO_SERVICE_PASSWORD`` dans Vercel ; compte, groupe et accès remis en état à chaque
  démarrage (ADR-0077) ;
- ``URAG_ORG_NAME`` : nom de l'organisation créée au premier démarrage (« Ragoria » par défaut) ;
- ``URAG_PUBLIC_URL`` ou, à défaut, ``ALTARE_URL`` : adresse publique https (retour des connexions
  Google et GitHub) ;
- les autres réglages ``URAG_*`` habituels (``URAG_FORWARDED_ALLOW_IPS``…).
"""

from __future__ import annotations

import logging
import os
import signal
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import profile
from .boite_noire import BlackBox
from .launcher import Launcher, Resources, configure_logging, new_secret

log = logging.getLogger("urag.desktop")
MIN_PASSWORD = 12


@dataclass
class HostedLauncher(Launcher):
    initial_admin_password: str = field(default="", repr=False)
    demo_service: tuple[str, str | None] | None = field(default=None, repr=False)

    def _prepare_database(self, s: profile.ProfileSecrets, superuser: str) -> None:
        super()._prepare_database(s, superuser)
        if self.demo_service is None:
            return
        from urag_api.demo_service import ensure_demo_service

        login, password = self.demo_service
        try:
            changes = ensure_demo_service(superuser, self.org_slug, login, password)
        except Exception as e:  # noqa: BLE001 - la démonstration ne bloque jamais le démarrage
            log.error("compte de service de démonstration non préparé : %s", e)
            return
        if changes:
            self.progress("demo", f"Démonstration publique : compte « {login} » prêt ({', '.join(changes)})")
        else:
            log.info("démonstration publique : compte « %s » déjà prêt", login)

    def _profile(self) -> profile.ProfileSecrets:
        path = self.data / "profile.json"
        if profile.load(path) is None and not self.pg.initialized:
            password = self.initial_admin_password
            if len(password) < MIN_PASSWORD:
                raise RuntimeError(
                    f"Premier démarrage : définissez la variable URAG_ADMIN_PASSWORD ({MIN_PASSWORD} caractères "
                    "au moins) dans les réglages de l'hébergeur ; ce sera le mot de passe du compte « admin »."
                )
            value = profile.ProfileSecrets.new()
            value.admin_password = password
            profile.save(path, value)
        return super()._profile()

    def settings(self, s: profile.ProfileSecrets, port: int):
        base = super().settings(s, port)
        public = os.environ.get("URAG_PUBLIC_URL") or os.environ.get("ALTARE_URL") or None
        update = {
            "mode": "server",
            "desktop_secret": None,
            # OCR du mode Server, inclus dans l'image (RapidOCR télécharge ses modèles à l'exécution).
            "ocr_engine": os.environ.get("URAG_OCR_ENGINE", "tesseract"),
            # Reclassement : 11 s par recherche sur 1,25 CPU (mesure ADR-0045) ; poste et serveur seulement.
            "rerank_backend": os.environ.get("URAG_RERANK_BACKEND", "none"),
            "cookie_secure": True,  # l'hébergeur sert l'application en https
            "api_host": self.bind_host,
            "public_url": public if public and public.startswith("https://") else None,
            "refresh_token_ttl_hours": int(os.environ.get("URAG_REFRESH_TOKEN_TTL_HOURS", "12")),
            # Le relais https de l'hébergeur est le seul chemin vers le conteneur.
            "forwarded_allow_ips": os.environ.get("URAG_FORWARDED_ALLOW_IPS", "*"),
        }
        return base.model_copy(update=update)


def _demo_service() -> tuple[str, str | None] | None:
    """Compte de service de la démonstration publique (ADR-0077) : avec un mot de passe (retiré de
    l'environnement) ou seulement la clé publique du site (URAG_DEMO_SITE_KEY, connexion signée)."""
    password = os.environ.pop("URAG_DEMO_SERVICE_PASSWORD", "").strip() or None
    login = os.environ.get("URAG_DEMO_SERVICE_LOGIN", "").strip() or "site-demo"
    if password is None and not os.environ.get("URAG_DEMO_SITE_KEY", "").strip():
        return None
    return login, password


def main() -> int:
    data = Path(os.environ.get("URAG_DATA_DIR", "/data"))
    data.mkdir(parents=True, exist_ok=True)
    configure_logging(data)
    console = logging.StreamHandler(sys.stderr)  # journaux visibles dans la console de l'hébergeur
    console.setFormatter(logging.getLogger().handlers[0].formatter)
    logging.getLogger().addHandler(console)

    # Fichiers locaux : seulement un dossier du volume ; dépôts « Mes documents » dans le volume.
    os.environ.setdefault("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(data / "documents"))
    os.environ.setdefault("URAG_UPLOADS_DIR", str(data / "depots"))
    for d in ("documents", "depots"):
        (data / d).mkdir(exist_ok=True)

    launcher = HostedLauncher(
        data,
        Resources.locate(Path(os.environ["URAG_RESOURCES"]) if os.environ.get("URAG_RESOURCES") else None),
        new_secret(),  # inutilisé en mode Server (aucune route Desktop)
        bind_host=os.environ.get("URAG_BIND_HOST", "0.0.0.0"),  # noqa: S104 - conteneur derrière le relais
        bind_port=int(os.environ.get("PORT", "8080")),
        org_name=os.environ.get("URAG_ORG_NAME", "Ragoria"),
        org_slug=os.environ.get("URAG_ORG_SLUG", "ragoria"),
        space=("Documents", "Documents partagés de l'organisation"),
        # Retiré de l'environnement : ni les modules chargés ensuite ni les processus enfants ne le voient.
        initial_admin_password=os.environ.pop("URAG_ADMIN_PASSWORD", ""),
        demo_service=_demo_service(),
        models_from=Path(os.environ["URAG_MODELS_FROM"]) if os.environ.get("URAG_MODELS_FROM") else None,
    )
    done = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: done.set())
    box = BlackBox(data)
    box.start()
    try:
        launcher.start()
    except Exception as e:  # noqa: BLE001
        log.exception("démarrage en échec")
        launcher.emit("error", message=str(e))
        launcher.stop()
        box.close()
        return 1
    done.wait()
    box.close()  # d'abord : un hébergeur pressé n'attend pas toujours la fin de l'arrêt
    launcher.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
