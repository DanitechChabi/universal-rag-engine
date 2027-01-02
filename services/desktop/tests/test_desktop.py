# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lanceur du mode Desktop (ADR-0033) : profil, modèles, et démarrage réel des services embarqués.

Le test de bout en bout utilise les binaires PostgreSQL 16 du poste (URAG_PG_BIN) et un binaire
Qdrant (URAG_QDRANT_EXE) ; il est ignoré s'ils sont absents. La CI Windows rejoue le même scénario
avec les binaires de l'installateur.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import socket
import sys
import threading
from pathlib import Path

import httpx
import pytest
from urag_desktop import models, profile
from urag_desktop.launcher import Launcher, Resources
from urag_desktop.services import kept_port

REPO = Path(__file__).resolve().parents[3]


# ------------------------------------------------------------------ profil


def test_profil_chiffre_et_prive(tmp_path):
    path = tmp_path / "profile.json"
    value = profile.ProfileSecrets.new()
    profile.save(path, value)
    assert profile.load(path) == value
    raw = path.read_text()
    assert value.pg_superuser_password not in raw and value.master_key not in raw.replace("\n", "")
    if sys.platform != "win32":
        assert path.stat().st_mode & 0o777 == 0o600
        path.chmod(0o644)
        with pytest.raises(PermissionError):
            profile.load(path)
    assert len({value.pg_app_password, value.pg_superuser_password, value.qdrant_api_key}) == 3


# ------------------------------------------------------------------ modèles


def test_manifeste_identique_au_script_serveur():
    script = (REPO / "infrastructure/scripts/fetch-models.sh").read_text()
    lines = re.findall(r"^([\w.-]+\|[^\n]+)$", script, re.M)
    shell = {tuple(ln.split("|")) for ln in lines}
    py = {(m.folder, m.repo, m.revision, m.remote, m.local, m.sha256) for m in models.MANIFEST}
    assert shell == py


def _fake_manifest(monkeypatch, files: dict[str, bytes]):
    manifest = tuple(
        models.ModelFile("enc", "x/y", "rev", f"onnx/{n}", n, hashlib.sha256(d).hexdigest(), len(d))
        for n, d in files.items()
    )
    monkeypatch.setattr(models, "MANIFEST", manifest)
    return manifest


def test_modeles_verifies_et_reprise(monkeypatch, tmp_path):
    data = {"a.onnx": b"A" * 5000, "t.json": b"{}"}
    _fake_manifest(monkeypatch, data)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append((name, request.headers.get("range")))
        body = data[name]
        if rng := request.headers.get("range"):
            start = int(rng.split("=")[1].rstrip("-"))
            return httpx.Response(206, content=body[start:])
        return httpx.Response(200, content=body)

    dest = tmp_path / "models"
    part = dest / "enc" / "a.onnx.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"A" * 1000)  # téléchargement interrompu
    seen = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        models.ensure(dest, lambda d, t, n: seen.append((d, t)), client=client)
    assert (dest / "enc" / "a.onnx").read_bytes() == data["a.onnx"]
    assert ("a.onnx", "bytes=1000-") in calls  # reprise
    assert seen[-1][0] == seen[-1][1] and not models.missing(dest)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        models.ensure(dest, client=client)  # rien à refaire
    assert len(calls) == 2


def test_modele_altere_rejete(monkeypatch, tmp_path):
    _fake_manifest(monkeypatch, {"a.onnx": b"original"})
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b"modifie!"))
    with httpx.Client(transport=transport) as client, pytest.raises(ValueError, match="empreinte"):
        models.ensure(tmp_path, client=client)
    assert not (tmp_path / "enc" / "a.onnx").exists() and not (tmp_path / "enc" / "a.onnx.part").exists()


def _cut_after(data: bytes, n: int):
    """Une réponse qui livre ``n`` octets puis perd la connexion."""
    yield data[:n]
    raise httpx.ReadError("connexion coupée")


def test_coupures_le_telechargement_reprend_seul(monkeypatch, tmp_path):
    data = b"A" * 9000
    _fake_manifest(monkeypatch, {"a.onnx": data})
    asked, pauses, lost = [], [], []
    # Sans réseau, puis deux livraisons coupées, puis un service débordé, puis la fin.
    steps = iter(["absent", 4000, 3000, "deborde", None])

    def handler(request: httpx.Request) -> httpx.Response:
        start = int((request.headers.get("range") or "bytes=0-").split("=")[1].rstrip("-"))
        asked.append(start)
        what = next(steps)
        if what == "absent":
            raise httpx.ConnectError("pas de réseau")
        if what == "deborde":
            return httpx.Response(503)
        body = data[start:]
        return httpx.Response(206 if start else 200, content=body if what is None else _cut_after(body, what))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        models.ensure(tmp_path, client=client, waiting=lost.append, sleep=pauses.append)
    assert (tmp_path / "enc" / "a.onnx").read_bytes() == data
    assert asked == [0, 0, 4000, 7000, 7000]  # jamais un octet redemandé
    assert pauses == lost == [2, 2, 2, 4]  # l'attente repart de zéro dès que des octets arrivent


def test_telechargement_abandonne_quand_rien_n_arrive(monkeypatch, tmp_path):
    _fake_manifest(monkeypatch, {"a.onnx": b"A"})
    pauses = []

    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("pas de réseau")

    with httpx.Client(transport=httpx.MockTransport(offline)) as client, pytest.raises(httpx.ConnectError):
        models.ensure(tmp_path, client=client, sleep=pauses.append)
    assert len(pauses) == models.TRIES - 1 and sum(pauses) == 479  # environ huit minutes
    gone = httpx.MockTransport(lambda r: httpx.Response(404))  # fichier absent : attendre n'y changerait rien
    with httpx.Client(transport=gone) as client, pytest.raises(httpx.HTTPStatusError):
        models.ensure(tmp_path, client=client, sleep=lambda s: pytest.fail("attente inutile"))


def test_ecran_de_demarrage_dit_ou_en_est_le_telechargement():
    now, said = [0.0], []
    track = models.Track(lambda message, pct: said.append((message.split("\n"), pct)), clock=lambda: now[0])
    track.step(100_000_000, 1_345_000_000)  # 100 Mo déjà là : ils ne comptent pas dans le débit
    assert said[-1] == ([models.Track.LABEL, "100 Mo sur 1,3 Go. Une seule fois."], 7.4)
    now[0] = 4
    track.step(101_000_000, 1_345_000_000)  # moins de 1 % et moins de 5 s : rien de neuf à dire
    assert len(said) == 1
    now[0] = 60
    track.step(200_000_000, 1_345_000_000)  # 100 Mo en une minute : 1 145 Mo demandent 12 minutes
    assert said[-1][0][1] == "200 Mo sur 1,3 Go, encore 12 minutes. Une seule fois."
    track.waiting(2)
    assert said[-1][0][0] == "Connexion perdue" and said[-1][1] == 14.9
    now[0] = 700
    track.step(200_500_000, 1_345_000_000)  # reprise : redit tout de suite, et le temps coupé ne fausse pas le débit
    assert said[-1][0] == [models.Track.LABEL, "200 Mo sur 1,3 Go. Une seule fois."]
    now[0] = 760
    track.step(1_340_000_000, 1_345_000_000)
    assert "encore une minute" in said[-1][0][1]
    track.step(1_345_000_000, 1_345_000_000)
    assert said[-1] == ([models.Track.LABEL, "1,3 Go sur 1,3 Go. Une seule fois."], 100.0)


def _with_tables_model(monkeypatch, tmp_path, ensure, here: tuple[str, ...]):
    """Lanceur dont les modèles sont ``enc`` (indispensable) et ``tab`` (facultatif) ; ``here`` : déjà téléchargés."""
    monkeypatch.setattr(
        models,
        "MANIFEST",
        tuple(models.ModelFile(f, "org/m", "rev", "m.onnx", "m.onnx", "0", 1) for f in ("enc", "tab")),
    )
    monkeypatch.setattr(models, "OPTIONAL", frozenset({"tab"}))
    monkeypatch.setattr(models, "missing", lambda dest: [m for m in models.MANIFEST if m.folder not in here])
    monkeypatch.setattr(models, "ensure", ensure)
    out = io.StringIO()
    res = Resources(Path("pg"), Path("qdrant"), None, REPO / "database")
    return Launcher(tmp_path, res, "s" * 43, emit_stream=out), out


def test_mise_a_jour_ragoria_s_ouvre_sans_attendre_le_modele_des_tableaux(monkeypatch, tmp_path):
    asked, free = threading.Event(), threading.Event()

    def ensure(*args, **kwargs):
        asked.set()
        free.wait(5)
        raise httpx.ConnectError("pas de connexion")  # sans conséquence : repris au prochain démarrage

    launcher, out = _with_tables_model(monkeypatch, tmp_path, ensure, here=("enc",))
    launcher._models()  # rend la main pendant que le téléchargement est encore en cours
    assert asked.wait(5) and "Téléchargement" not in out.getvalue()
    free.set()


def test_premier_demarrage_seuls_les_modeles_indispensables_l_arretent(monkeypatch, tmp_path):
    here: list[str] = []

    def ensure(*args, **kwargs):
        here.append("enc")
        raise httpx.ConnectError("coupure pendant le modèle des tableaux")

    launcher, _ = _with_tables_model(monkeypatch, tmp_path, ensure, here=here)
    launcher._models()

    def cut(*args, **kwargs):
        raise httpx.ConnectError("coupure")

    launcher, _ = _with_tables_model(monkeypatch, tmp_path, cut, here=())
    with pytest.raises(RuntimeError, match="connexion Internet"):
        launcher._models()


# ------------------------------------------------------------------ bout en bout

PG_BIN = Path(os.environ.get("URAG_PG_BIN", "/usr/lib/postgresql/16/bin"))
QDRANT = os.environ.get("URAG_QDRANT_EXE") or shutil.which("qdrant")
needs_binaries = pytest.mark.skipif(
    not (PG_BIN / "initdb").exists() or not QDRANT, reason="binaires PostgreSQL 16 ou Qdrant absents"
)


@pytest.fixture
def resources(tmp_path) -> Resources:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>Ragoria</title>")
    (web / "assets" / "app.js").write_text("console.log(1)")
    return Resources(PG_BIN, Path(QDRANT or "qdrant"), web, REPO / "database")


def _launcher(data: Path, res: Resources, secret: str) -> Launcher:
    from urag_core.embeddings import HashingEncoder

    return Launcher(data, res, secret, emit_stream=io.StringIO(), skip_models=True,
                    encoder_override=HashingEncoder(1024))  # fmt: skip


@needs_binaries
def test_demarrage_session_locale_et_arret(tmp_path, resources, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("initdb refuse de tourner en root (lancer en utilisateur normal)")
    monkeypatch.setenv("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(tmp_path))
    data, secret = tmp_path / "data", "s" * 43
    launcher = _launcher(data, resources, secret)
    try:
        url = launcher.start()
        events = [json.loads(ln) for ln in launcher.emit_stream.getvalue().splitlines()]
        steps = [e.get("step") for e in events]
        assert "bootstrap" in steps and "migrate" in steps and events[-1] == {"event": "ready", "url": url}
        with httpx.Client(base_url=url, trust_env=False) as c:
            assert c.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "faux"}).status_code == 403
            assert c.post("/api/v1/desktop/handoff").status_code == 403
            code = c.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": secret}).json()["code"]
            r = c.get("/api/v1/desktop/session", params={"code": code})
            assert r.status_code == 303 and r.headers["location"] == "/"
            me = c.get("/api/v1/auth/me").json()
            assert me["login"] == "admin" and "org_admin" in me["roles"]
            again = httpx.get(f"{url}/api/v1/desktop/session", params={"code": code}, trust_env=False)
            assert again.status_code == 403  # usage unique
            page = c.get("/documents/123")  # routage côté client : index.html
            assert page.status_code == 200 and "<title>Ragoria" in page.text
            assert "default-src 'self'" in page.headers["content-security-policy"]
            assert c.get("/assets/app.js").headers["cache-control"].startswith("public")
            assert c.get("/../../etc/passwd").text == page.text  # jamais hors du dossier
            assert c.get("/api/v1/inconnu").status_code == 404
        pg_port = launcher.pg.port
    finally:
        launcher.stop()
    assert '"stopped"' in launcher.emit_stream.getvalue()
    assert not (data / "pgdata" / "postmaster.pid").exists()
    assert launcher.qdrant is not None and launcher.qdrant.proc.poll() is not None
    assert pg_port

    # Second démarrage : même profil, pas de nouvelle organisation, schéma déjà à jour.
    second = _launcher(data, resources, "t" * 43)
    try:
        second.start()
        steps = [json.loads(ln).get("step") for ln in second.emit_stream.getvalue().splitlines()]
        assert "bootstrap" not in steps and "migrate" not in steps
        backup = second._backup(profile.load(data / "profile.json"))
        assert backup.stat().st_size > 1000
    finally:
        second.stop()


def test_meme_adresse_d_une_ouverture_a_l_autre(tmp_path):
    """Le thème, le menu replié, la visite déjà vue : la fenêtre les range sous l'adresse de l'interface."""
    place = tmp_path / "port"
    port = kept_port(place)
    assert 20_000 <= port < 40_000 and kept_port(place) == port
    with socket.socket() as busy:  # un autre logiciel l'a prise
        busy.bind(("127.0.0.1", port))
        busy.listen()
        other = kept_port(place)
        assert other != port
    assert kept_port(place) == other
    for unreadable in ("", "abc", "0", "99999999", "-5"):
        place.write_text(unreadable, "utf-8")
        assert 20_000 <= kept_port(place) < 40_000
    assert kept_port(tmp_path / "absent" / "port") > 0  # dossier illisible : Ragoria s'ouvre quand même


def test_routes_desktop_absentes_en_server():
    from fastapi.testclient import TestClient
    from urag_api.main import create_app
    from urag_core.config import Settings

    class S:  # état minimal : la vérification du secret précède tout accès à la base
        settings = Settings(_env_file=None, api_docs=False)

    server = TestClient(create_app(S()))  # type: ignore[arg-type]
    assert server.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "x"}).status_code == 404
    S.settings = Settings(_env_file=None, mode="desktop")  # Desktop sans secret : fermé aussi
    assert TestClient(create_app(S())).post("/api/v1/desktop/handoff").status_code == 404  # type: ignore[arg-type]
    S.settings = Settings(_env_file=None, mode="desktop", desktop_secret="x" * 40)
    desktop = TestClient(create_app(S()))  # type: ignore[arg-type]
    assert desktop.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "y" * 40}).status_code == 403
    assert desktop.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "x" * 40}).status_code == 200


def test_chemin_etendu_windows_simplifie():
    """resource_dir() de Tauri renvoie « \\?\C:\… » : initdb ne retrouvait plus postgres.exe."""
    from urag_desktop.__main__ import chemin_simple

    assert str(chemin_simple("\\\\?\\C:\\Users\\HP\\Ragoria\\backend")) == "C:\\Users\\HP\\Ragoria\\backend"
    assert str(chemin_simple("\\\\?\\UNC\\serveur\\partage")) == "\\\\serveur\\partage"
    assert str(chemin_simple("/opt/ragoria")) == "/opt/ragoria"
