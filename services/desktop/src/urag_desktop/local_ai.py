# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA de cet ordinateur (ADR-0094) : choisir, télécharger, essayer, démarrer et arrêter le modèle.

Une personne voit deux choix, « Légère » et « Précise », celui qui convient à sa mémoire étant proposé.
Après le téléchargement (empreintes vérifiées, repris s'il est coupé), Ragoria pose une vraie question au
modèle **sur ce poste** et mesure sa vitesse : il n'est activé que s'il a su répondre, et l'écran annonce la
vitesse mesurée ici, pas une promesse. Le modèle démarre à la première question et s'arrête après dix
minutes sans question, pour rendre sa mémoire.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import platform
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from . import models
from .local_ai_server import CAREFUL
from .models import ModelFile
from .services import NO_WINDOW

log = logging.getLogger("urag.desktop")
GO = 1024**3
IDLE_S = 600.0
START_TIMEOUT_S = 180.0
MIN_SPEED = 1.5  # mots par seconde : en dessous, lire la réponse demande trop de patience


@dataclass(frozen=True)
class Choice:
    """Un modèle proposé. ``memory`` : mémoire totale conseillée du poste, Ragoria compris."""

    id: str
    name: str
    repo: str
    revision: str
    files: tuple[tuple[str, str, int], ...]  # (fichier, SHA-256, octets)
    memory: int
    context_window: int
    right: int = 0  # réponses justes sur dix, mesurées sur les 40 questions de référence

    @property
    def manifest(self) -> tuple[ModelFile, ...]:
        return tuple(ModelFile(self.id, self.repo, self.revision, n, n, sha, size) for n, sha, size in self.files)

    @property
    def size(self) -> int:
        return sum(size for _, _, size in self.files)


# Modèles Qwen3 (Apache 2.0) convertis par OpenVINO, révisions figées. Mesures : docs/reports/IA-DU-POSTE.md.
CHOICES = (
    Choice(
        "legere", "Légère", "OpenVINO/Qwen3-1.7B-int4-ov", "6f32d81e9deebeca30bb5490a7176cf4fa8c79e3",
        (
            ("config.json",
             "bf22f3c9d7aa0a7937d1f9c2afe0218e3118e0f6494ca16afe324d76231d336a", 766),
            ("generation_config.json",
             "81051cd3f6e77013827148d0b8a6ead93f8ac390d5ab805f849199f0af6a08db", 214),
            ("tokenizer_config.json",
             "253153d0738ceb4c668d2eff957714dd2bea0b56de772a9fdccd96cbf517e6a0", 9_706),
            ("special_tokens_map.json",
             "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd", 613),
            ("openvino_tokenizer.xml",
             "13e45249ab6433bc30333ca6a6fcc047808c10e811217edd268d2608cf3886d5", 27_295),
            ("openvino_tokenizer.bin",
             "1e31f7285e95a4d08f1e5516c5099f96e169253100b4919db936990fa1923395", 5_588_868),
            ("openvino_detokenizer.xml",
             "5f6ba78f4af50b1d8fb169b62231910a0f93a6c5cd8f717e2dd387b8c636ad78", 11_369),
            ("openvino_detokenizer.bin",
             "d73093f72c80ebcaffb76a192727170ecd3c6a06c4df52df0e76b3f70ad9d7f7", 2_189_717),
            ("openvino_model.xml",
             "8d5e2cd13e046009835c488c2005d8f477ae8a0302e3e999cbd430ba0af9af19", 2_881_902),
            ("openvino_model.bin",
             "2f15d719cab2e475444ff84d77d432ecf757e0ec5b93dc1b48710802f96ef34f", 1_181_738_708),
        ),
        memory=7 * GO, context_window=8192, right=7,
    ),
    Choice(
        "precise", "Précise", "OpenVINO/Qwen3-4B-int4-ov", "b467368d16b75df14055562fe927ae8e1f15f7ef",
        (
            ("config.json",
             "8de935ea1cdb814c2795b8ca82764009cc2f0cfbe28af8e46559d371ece31cfe", 1_535),
            ("generation_config.json",
             "64d86df2173901c58389974bde21f7d2ab9eb7d79f35a337753329d39cf265c0", 214),
            ("tokenizer_config.json",
             "443bfa629eb16387a12edbf92a76f6a6f10b2af3b53d87ba1550adfcf45f7fa0", 5_404),
            ("special_tokens_map.json",
             "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd", 613),
            ("chat_template.jinja",
             "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8", 4_168),
            ("openvino_config.json",
             "35d87aee2f0eee5380820b4ab47d091a81fa6046f1eb3bd8cf7c9e952e2d7cf7", 516),
            ("openvino_tokenizer.xml",
             "26cfc9aab74ab653816a313af90ac04d0ec125a8042b6517f5939b7a0eb40f10", 28_644),
            ("openvino_tokenizer.bin",
             "63c613e041e2d7f84f7376d6b628b72c8af29259b4d1b27540035f0d9ef034b3", 5_588_835),
            ("openvino_detokenizer.xml",
             "f8acc3984a6c6afc7174051d41c4a369c2fe7dabc6d7aae2ceef53c7fa20496a", 11_650),
            ("openvino_detokenizer.bin",
             "d73093f72c80ebcaffb76a192727170ecd3c6a06c4df52df0e76b3f70ad9d7f7", 2_189_717),
            ("openvino_model.xml",
             "b0b632ea0e6b1c934b514a1cb48b03faac2868b2cdefc3e9c46de53bde5dab44", 3_433_696),
            ("openvino_model.bin",
             "074214fa29ab1b479536fc7184ef3036e7b355a5835e8590b61b70a8de1df2f9", 2_263_625_445),
        ),
        memory=14 * GO, context_window=12288, right=8,
    ),
)  # fmt: skip


def engine_available() -> bool:
    """Moteur livré avec cette application ? (absent de l'image hébergée et du développement courant)"""
    return importlib.util.find_spec("openvino_genai") is not None


def total_memory() -> int:
    """Mémoire vive du poste, en octets (0 si elle est inconnue)."""
    if sys.platform == "win32":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]  # fmt: skip

        status = Status(dwLength=ctypes.sizeof(Status))
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.ullTotalPhys if ok else 0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError):
        return 0


def recommend(memory: int) -> str | None:
    """Le plus précis que la mémoire du poste supporte ; ``None`` si aucun ne convient."""
    if memory <= 0:
        return CHOICES[0].id
    fits = [c for c in CHOICES if memory >= c.memory]
    return fits[-1].id if fits else None


class Cancelled(Exception):
    pass


class EngineStopped(RuntimeError):
    """Le moteur s'est éteint tout seul : à réessayer, au besoin en mode prudent."""


TRIAL = [
    {"role": "system", "content": "Tu réponds en français, en une phrase, à partir du texte fourni."},
    {
        "role": "user",
        "content": "TEXTE : Facture d'eau de Mme Adjovi. Montant à payer : 12 500 FCFA avant le 14 mars.\n"
        "QUESTION : Combien faut-il payer, et avant quelle date ?",
    },
]


class LocalAI:
    def __init__(
        self,
        folder: Path,
        on_change: Callable[[Choice | None], None] = lambda choice: None,
        command: Callable[[Path], list[str]] | None = None,
        client: httpx.Client | None = None,
        idle_s: float = IDLE_S,
    ) -> None:
        self.folder = folder
        self.on_change = on_change  # activé (modèle) ou retiré (None) : le lanceur met le catalogue à jour
        self._command = command or (lambda model: [sys.executable, "-m", "urag_desktop.local_ai_server", str(model)])
        self._client = client
        self._idle_s = idle_s
        self._lock = threading.RLock()  # état affiché et fichiers
        self._engine_lock = threading.Lock()  # démarrage et arrêt du processus
        self._proc: subprocess.Popen | None = None
        self._url = self._key = ""
        self._users = 0
        self._last_use = time.monotonic()
        self._closing = threading.Event()
        self._cancel = threading.Event()
        self._job: threading.Thread | None = None
        self._state = {"state": "absent", "message": None, "pct": None}
        saved = self._read()
        self._active = next((c for c in CHOICES if saved and c.id == saved.get("model")), None)
        self._speed = saved.get("speed") if self._active else None
        self._careful = bool(saved.get("careful")) and self._active is not None  # mode prudent (ADR-0105)
        self._stops = 0  # arrêts du moteur par lui-même depuis l'ouverture de Ragoria
        if self._active is not None:
            self._state["state"] = "ready"

    # ------------------------------------------------------------ état

    def _read(self) -> dict:
        try:
            value = json.loads((self.folder / "etat.json").read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _set(self, state: str, message: str | None = None, pct: float | None = None) -> None:
        with self._lock:
            self._state = {"state": state, "message": message, "pct": pct}

    def status(self) -> dict:
        memory = total_memory()
        with self._lock:
            return {
                **self._state,
                "model": self._active.id if self._active else None,
                "speed": self._speed,
                "careful": self._careful,
                "running": self._proc is not None and self._proc.poll() is None,
                "memory": memory,
                "recommended": recommend(memory),
                "choices": [
                    {
                        "id": c.id,
                        "size": c.size,
                        "done": self._done(c),
                        "right": c.right,
                        "memory": c.memory,
                        "fits": memory <= 0 or memory >= c.memory,
                    }
                    for c in CHOICES
                ],
            }

    def _done(self, choice: Choice) -> int:
        """Octets déjà sur le disque : un téléchargement interrompu se reprend, l'écran le dit."""
        total = 0
        for f in choice.manifest:
            target = self.folder / f.folder / f.local
            for path in (target, target.with_name(target.name + ".part")):
                if path.is_file():
                    total += path.stat().st_size
                    break
        return min(total, choice.size)

    def installed(self) -> bool:
        return self._active is not None

    @property
    def active(self) -> Choice | None:
        return self._active

    # ------------------------------------------------------------ installation

    def install(self, choice_id: str) -> None:
        choice = next((c for c in CHOICES if c.id == choice_id), None)
        if choice is None:
            raise ValueError("modèle inconnu")
        with self._lock:
            if self._job is not None and self._job.is_alive():
                raise RuntimeError("une installation est déjà en cours")
            self._cancel.clear()
            self._set("downloading", pct=0)
            self._job = threading.Thread(target=self._install, args=(choice,), name="ia-locale", daemon=True)
            self._job.start()

    def cancel(self) -> None:
        """Arrête l'installation. Ce qui est déjà téléchargé est gardé : reprendre ne repart pas de zéro."""
        self._cancel.set()

    def _save(self) -> None:
        assert self._active is not None
        target = self.folder / "etat.json"
        state = {"model": self._active.id, "speed": self._speed, "careful": self._careful}
        target.with_suffix(".tmp").write_text(json.dumps(state), encoding="utf-8")
        target.with_suffix(".tmp").replace(target)

    def _install(self, choice: Choice) -> None:
        previous = self._active
        try:
            free = shutil.disk_usage(self.folder if self.folder.exists() else self.folder.parent).free
            left = sum(f.size for f in models.missing(self.folder, choice.manifest))
            if left and free < left + GO:
                raise RuntimeError(
                    f"Il manque de la place sur le disque : {_go(left + GO)} nécessaires, {_go(free)} libres."
                )

            def step(done: int, total: int, name: str) -> None:
                if self._cancel.is_set() or self._closing.is_set():
                    raise Cancelled
                self._set("downloading", pct=round(100 * done / total, 1) if total else 100)

            def lost(
                _seconds: int,
            ) -> None:  # le téléchargement reprend seul (ADR-0131) : on le dit, sans rien demander
                self._set("downloading", "Connexion perdue : Ragoria réessaie tout seul.", self.status()["pct"])

            def pause(seconds: float) -> None:  # entre deux essais, « Annuler » et la fermeture répondent tout de suite
                end = time.monotonic() + seconds
                while (rest := end - time.monotonic()) > 0:
                    if self._cancel.wait(min(rest, 0.5)) or self._closing.is_set():
                        raise Cancelled

            models.ensure(self.folder, step, client=self._client, manifest=choice.manifest, waiting=lost, sleep=pause)
            self._set("testing")
            speed = self._try(choice)
            with self._lock:
                self._active, self._speed = choice, speed
                self._save()
            self.on_change(choice)
            if previous is not None and previous.id != choice.id:
                shutil.rmtree(self.folder / previous.id, ignore_errors=True)
            self._set("ready")
        except Cancelled:
            self._set("ready" if self._active else "absent")
        except httpx.HTTPError as e:
            log.warning("téléchargement de l'IA locale interrompu : %s", type(e).__name__)
            self._set("error", "La connexion s'est coupée. Reprenez : le téléchargement continuera où il en était.")
        except Exception as e:  # noqa: BLE001 - toujours dit à l'écran, jamais bloquant pour le reste
            log.exception("installation de l'IA locale en échec")
            self._stop_engine()
            known = isinstance(e, RuntimeError)
            self._set(
                "error", str(e) if known else "L'installation n'a pas abouti. Réessayez ; le détail est au journal."
            )

    def _try(self, choice: Choice) -> float:
        """Essai sur ce poste. Un moteur qui s'éteint tout seul a droit à un second essai, puis au mode prudent :
        une personne ne doit pas perdre l'IA hors ligne pour une panne passagère ou un processeur mal reconnu."""
        before = self._careful
        for careful in (False, False, True):
            self._careful = careful
            try:
                return self._trial(choice)
            except EngineStopped as e:
                stopped = e
                self._log_stop("essai de l'IA locale : moteur arrêté")
                if self._cancel.is_set() or self._closing.is_set():
                    self._careful = before
                    raise Cancelled from e
            except Exception:
                self._careful = before
                raise
        self._careful = before
        raise stopped

    def _log_stop(self, what: str) -> None:
        """Code d'arrêt et dernières lignes du moteur, qui n'écrit jamais de question."""
        try:
            code = self._proc.wait(1) if self._proc is not None else None
        except subprocess.TimeoutExpired:
            code = None  # encore là : une erreur du moteur, pas une panne du processus
        try:
            words = (self.folder.parent / "logs" / "ia-locale.log").read_text("utf-8", "replace")[-600:].strip()
        except OSError:
            words = ""
        details = {"code": code, "prudent": self._careful, "processeur": platform.processor(), "moteur": words}
        log.warning(what, extra=details)

    def _trial(self, choice: Choice) -> float:
        """Une vraie question, posée sur ce poste : le modèle sait-il répondre, et à quelle vitesse ?"""
        self._stop_engine()
        url, key = self._start(choice)
        body = {"messages": TRIAL, "stream": True, "max_tokens": 60, "temperature": 0}
        said, first, last, complete = "", 0.0, 0.0, False
        try:
            with httpx.stream("POST", f"{url}/chat/completions", json=body, headers={"authorization": f"Bearer {key}"},
                              timeout=120, trust_env=False) as r:  # fmt: skip
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    for c in json.loads(line[6:]).get("choices", []):
                        complete = complete or bool(c.get("finish_reason"))
                        piece = (c.get("delta") or {}).get("content")
                        if piece:
                            last = time.monotonic()
                            first = first or last
                            said += piece
        except httpx.TimeoutException:
            raise RuntimeError("Cet ordinateur répond trop lentement avec ce modèle. Gardez l'IA en ligne.") from None
        except httpx.HTTPError:
            complete = False
        finally:
            self.release()
        if not complete:
            raise EngineStopped(
                "Le moteur de l'IA s'arrête sur cet ordinateur, même en mode prudent. Gardez l'IA en ligne."
            )
        if "12" not in said or "14" not in said:
            log.warning("essai de l'IA locale, réponse inattendue : %r", said[:300])
            raise RuntimeError("Le modèle n'a pas su répondre à la question d'essai. Rien n'a été activé.")
        words = len(said.split())
        speed = round((words - 1) / (last - first), 1) if last > first and words > 1 else 99.0
        if speed < MIN_SPEED:
            raise RuntimeError(
                "Cet ordinateur répond trop lentement avec ce modèle. "
                + ("Essayez « Légère »." if choice is not CHOICES[0] else "Gardez l'IA en ligne.")
            )
        return speed

    def remove(self) -> None:
        self.cancel()
        job = self._job
        if job is not None and job.is_alive() and job is not threading.current_thread():
            job.join(30)
        self._stop_engine()
        with self._lock:
            self._active = self._speed = None
            self._careful = False
        self.on_change(None)
        shutil.rmtree(self.folder, ignore_errors=True)
        self._set("absent")

    # ------------------------------------------------------------ moteur

    def acquire(self) -> tuple[str, str]:
        choice = self._active
        if choice is None:
            raise RuntimeError("L'IA de cet ordinateur n'est pas installée.")
        with self._engine_lock:
            if not self._alive():
                self._after_stop()
                self._launch(choice)
            self._users += 1
            self._last_use = time.monotonic()
            return self._url, self._key

    def _after_stop(self) -> None:
        """Deux arrêts du moteur par lui-même : le mode prudent est retenu pour la suite."""
        if self._proc is None or self._proc.poll() in (None, 0):
            return  # mis au repos, ou jamais démarré
        self._stops += 1
        self._log_stop("IA locale arrêtée toute seule, redémarrée")
        if self._stops >= 2 and not self._careful:
            self._careful = True
            with self._lock:
                self._save()

    def release(self) -> None:
        with self._engine_lock:
            self._users = max(0, self._users - 1)
            self._last_use = time.monotonic()

    def _alive(self) -> bool:
        """Processus vraiment à l'écoute ? Juste après une panne, il figure encore quelques instants parmi les
        processus et Windows accepte encore l'appel à sa place : seule une vraie réponse fait foi."""
        if self._proc is None or self._proc.poll() is not None:
            return False
        try:
            headers = {"authorization": f"Bearer {self._key}"}
            httpx.get(f"{self._url}/models", headers=headers, timeout=2, trust_env=False)
            return True
        except httpx.TimeoutException:
            return True  # occupé par une autre réponse : surtout ne pas l'interrompre
        except httpx.HTTPError:
            _end(self._proc)
            return False

    def _start(self, choice: Choice) -> tuple[str, str]:
        with self._engine_lock:
            self._launch(choice)
            self._users += 1  # rendu par ``release`` : jamais mis au repos au milieu d'une réponse
            self._last_use = time.monotonic()
            return self._url, self._key

    def _launch(self, choice: Choice) -> None:
        """Démarre le processus et attend son adresse (verrou du moteur tenu par l'appelant)."""
        key = secrets.token_urlsafe(32)
        env = dict(os.environ, URAG_LOCAL_AI_KEY=key, PYTHONUTF8="1")
        command = [*self._command(self.folder / choice.id), *([CAREFUL] if self._careful else [])]
        logs = self.folder.parent / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        with (logs / "ia-locale.log").open("wb") as err:
            proc = subprocess.Popen(  # noqa: S603 - interpréteur embarqué, arguments construits ici
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                env=env, creationflags=NO_WINDOW,
            )  # fmt: skip
        answer: dict = {}
        reader = threading.Thread(target=lambda: answer.update(_first_line(proc)), daemon=True)
        reader.start()
        reader.join(START_TIMEOUT_S)
        if "port" not in answer:
            alone = not reader.is_alive()  # éteint tout seul, et non trop lent à démarrer
            proc.kill()
            proc.wait()
            log.error("IA locale non démarrée : %s", answer.get("error") or f"code {proc.returncode}")
            raise (EngineStopped if alone else RuntimeError)(
                "L'IA de cet ordinateur n'a pas pu démarrer. Fermez quelques applications, puis réessayez."
            )
        self._proc, self._key, self._url = proc, key, f"http://127.0.0.1:{int(answer['port'])}/v1"
        log.info("IA locale démarrée", extra={"modele": choice.id, "secondes": answer.get("seconds")})
        threading.Thread(target=self._watch, args=(proc,), name="ia-locale-repos", daemon=True).start()

    def _watch(self, proc: subprocess.Popen) -> None:
        """Rend la mémoire du poste après un temps sans question."""
        while proc.poll() is None and not self._closing.wait(min(15.0, self._idle_s / 4)):
            with self._engine_lock:
                if self._proc is proc and not self._users and time.monotonic() - self._last_use > self._idle_s:
                    _end(proc)
                    self._proc = None
                    log.info("IA locale mise au repos")

    def _stop_engine(self) -> None:
        with self._engine_lock:
            if self._proc is not None:
                _end(self._proc)
                self._proc = None
            self._users = 0

    def close(self) -> None:
        self._closing.set()
        self.cancel()
        self._stop_engine()


def _first_line(proc: subprocess.Popen) -> dict:
    """Première ligne JSON du processus (d'autres bibliothèques peuvent écrire avant elle)."""
    assert proc.stdout is not None
    for raw in proc.stdout:
        try:
            value = json.loads(raw)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return {}


def _end(proc: subprocess.Popen) -> None:
    try:
        if proc.stdin is not None:
            proc.stdin.close()  # signal d'arrêt compris par le processus
        proc.wait(5)
    except (OSError, subprocess.TimeoutExpired):
        proc.kill()
        proc.wait()
    if proc.stdout is not None:
        proc.stdout.close()


def _go(n: int) -> str:
    return f"{n / 1e9:.1f} Go".replace(".", ",")
