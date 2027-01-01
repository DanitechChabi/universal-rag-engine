# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA de cet ordinateur (ADR-0094) : téléchargement, essai, activation, mise au repos, retrait.

Le modèle est remplacé par un faux moteur dans un **vrai** processus séparé : adresse, clé, flux, arrêt et
pannes sont donc ceux de l'application. Le vrai modèle est essayé par ``tools/essai_ia_locale.py``.
"""

from __future__ import annotations

import hashlib
import json
import sys
import textwrap
import time
from pathlib import Path

import httpx
import pytest
from urag_core.ai import ChatMessage, ChatResult, ModelSpec, ProviderError
from urag_core.ai.catalog import build_adapter
from urag_core.ai.local import ENDPOINT, set_engine
from urag_desktop import local_ai
from urag_desktop.local_ai import Choice, LocalAI, recommend

SRC = Path(__file__).resolve().parents[1] / "src"
FAKE = textwrap.dedent("""
    import json, os, sys, threading, time
    sys.path.insert(0, {src!r})
    from urag_desktop.local_ai_server import make_server

    class Engine:
        def generate(self, messages, limit, temperature, emit):
            question = messages[-1]["content"]
            if "PANNE" in question or ({trouble!r} and "--prudent" not in sys.argv):
                os._exit(3)
            text = {answer!r} if "Facture d'eau" in question else "Vu : " + question
            n = 0
            for word in text.split(" "):
                time.sleep({pause})
                n += 1
                if emit(word + " ") is False:
                    return {{"prompt_tokens": 1, "completion_tokens": n, "finish_reason": "stop"}}
            return {{"prompt_tokens": 7, "completion_tokens": n, "finish_reason": "stop"}}

    if {broken!r}:
        print(json.dumps({{"error": "mémoire insuffisante"}}), flush=True)
        sys.exit(1)
    print("bruit d'une bibliothèque", flush=True)
    server = make_server(Engine(), os.environ["URAG_LOCAL_AI_KEY"])
    print(json.dumps({{"port": server.server_address[1], "seconds": 0.1}}), flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sys.stdin.buffer.read()
    os._exit(0)
""")
FILES = {"openvino_model.bin": b"M" * 4000, "config.json": b"{}"}


def _choice(cid: str, memory: int = 0) -> Choice:
    files = tuple((n, hashlib.sha256(d).hexdigest(), len(d)) for n, d in FILES.items())
    return Choice(cid, cid.title(), f"essai/{cid}", "rev", files, memory, 8192)


class Poste:
    """Un poste d'essai : dossier, faux site de téléchargement, faux moteur."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.changes: list[str | None] = []
        self.opened: list[LocalAI] = []
        self.serve = lambda request: httpx.Response(200, content=FILES[request.url.path.rsplit("/", 1)[-1]])
        self.engine()

    def engine(
        self, answer="Il faut payer 12 500 FCFA avant le 14 mars.", pause=0.01, broken=False, trouble=False
    ) -> None:
        script = FAKE.format(src=str(SRC), answer=answer, pause=pause, broken=broken, trouble=trouble)
        (self.tmp / "moteur.py").write_text(script, encoding="utf-8")

    def open(self, **options) -> LocalAI:
        ai = LocalAI(
            self.tmp / "data" / "ia-locale",
            on_change=lambda c: self.changes.append(c.id if c else None),
            command=lambda model: [sys.executable, str(self.tmp / "moteur.py"), str(model)],
            client=httpx.Client(transport=httpx.MockTransport(lambda r: self.serve(r))),
            **options,
        )
        self.opened.append(ai)
        return ai


@pytest.fixture
def poste(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(local_ai, "CHOICES", (_choice("legere"), _choice("precise")))
    value = Poste(tmp_path)
    yield value
    set_engine(None)
    for ai in value.opened:
        ai.close()


def wait(ai: LocalAI, *states: str, seconds: float = 20) -> dict:
    end = time.monotonic() + seconds
    while (s := ai.status())["state"] not in states:
        assert time.monotonic() < end, s
        time.sleep(0.02)
    return s


def ask(text: str) -> tuple[str, ChatResult]:
    result = ChatResult()
    model = ModelSpec(id="x", name="IA de cet ordinateur", provider="p", locality="local")
    adapter = build_adapter("openai_compatible", ENDPOINT, None)
    return "".join(adapter.chat(model, [ChatMessage("user", text)], result)), result


def test_installation_essai_reponse_et_retrait(poste):
    ai = poste.open()
    assert ai.status()["state"] == "absent" and not ai.installed()
    ai.install("legere")
    s = wait(ai, "ready", "error")
    assert s["state"] == "ready" and s["model"] == "legere" and s["speed"] > 1.5
    assert poste.changes == ["legere"]  # activé seulement après l'essai réussi
    set_engine(ai)
    said, result = ask("bonjour")
    assert said.strip() == "Vu : bonjour" and result.finish_reason == "stop" and result.tokens_in == 7

    ai.remove()
    assert poste.changes == ["legere", None] and not (poste.tmp / "data" / "ia-locale").exists()
    assert ai.status()["state"] == "absent" and not ai.status()["running"]
    with pytest.raises(ProviderError, match="pas installée"):
        ask("encore là ?")


def test_le_choix_survit_au_redemarrage(poste):
    ai = poste.open()
    ai.install("legere")
    wait(ai, "ready")
    ai.close()
    again = poste.open()
    s = again.status()
    assert s["state"] == "ready" and s["model"] == "legere" and s["speed"] and not s["running"]
    set_engine(again)
    assert ask("re")[0].strip() == "Vu : re"  # démarré à la première question


def test_modele_qui_repond_mal_jamais_active(poste):
    poste.engine(answer="Je ne sais pas.")
    ai = poste.open()
    ai.install("legere")
    s = wait(ai, "ready", "error")
    assert s["state"] == "error" and "n'a pas su répondre" in s["message"]
    assert poste.changes == [] and not ai.installed() and not s["running"]


def test_poste_trop_lent_ou_trop_petit(poste):
    poste.engine(pause=0.9)
    ai = poste.open()
    ai.install("legere")
    s = wait(ai, "ready", "error", seconds=30)
    assert s["state"] == "error" and "trop lentement" in s["message"] and "en ligne" in s["message"]
    poste.engine(broken=True)
    ai.install("legere")
    s = wait(ai, "ready", "error")
    assert s["state"] == "error" and "n'a pas pu démarrer" in s["message"] and poste.changes == []


def test_connexion_coupee_reprise_seule_puis_annulation(poste, monkeypatch):
    monkeypatch.setattr(local_ai.models, "PAUSES", (0.2,))
    good, tries = poste.serve, []

    def shaky(request: httpx.Request) -> httpx.Response:
        tries.append(1)
        if len(tries) <= 2:
            raise httpx.ReadError("coupure")
        return good(request)

    poste.serve = shaky
    ai = poste.open()
    ai.install("legere")
    end = time.monotonic() + 10
    while (s := ai.status())["message"] is None:
        assert s["state"] == "downloading" and time.monotonic() < end, s
        time.sleep(0.01)
    assert s["state"] == "downloading" and "réessaie tout seul" in s["message"]
    assert wait(ai, "ready", "error")["state"] == "ready" and len(tries) >= 3  # personne n'a rien eu à faire

    monkeypatch.setattr(local_ai.models, "PAUSES", (30,))
    tries.clear()
    ai.install("precise")
    while not ai.status()["message"]:
        assert time.monotonic() < end + 20
        time.sleep(0.01)
    ai.cancel()
    assert wait(ai, "ready", "error", seconds=3)["model"] == "legere"  # « Annuler » n'attend pas le prochain essai


def test_connexion_coupee_puis_reprise(poste, monkeypatch):
    monkeypatch.setattr(local_ai.models, "TRIES", 1)  # plus rien n'arrive depuis longtemps
    asked = []

    def cut(request: httpx.Request) -> httpx.Response:
        asked.append((request.url.path.rsplit("/", 1)[-1], request.headers.get("range")))
        raise httpx.ConnectError("coupure")

    good, poste.serve = poste.serve, cut
    ai = poste.open()
    ai.install("legere")
    s = wait(ai, "error", "ready")
    assert s["state"] == "error" and "continuera où il en était" in s["message"]
    poste.serve = good
    ai.install("legere")
    assert wait(ai, "ready", "error")["state"] == "ready"


def test_annuler_garde_le_modele_deja_actif(poste, monkeypatch):
    ai = poste.open()
    ai.install("legere")
    wait(ai, "ready")
    slow = poste.serve

    def drip(request):
        time.sleep(0.3)
        return slow(request)

    poste.serve = drip
    ai.install("precise")
    with pytest.raises(RuntimeError):
        ai.install("precise")  # une seule installation à la fois
    ai.cancel()
    assert wait(ai, "ready", "error")["model"] == "legere"
    poste.serve = slow
    ai.install("precise")
    end = time.monotonic() + 20
    while ai.status()["model"] != "precise":
        assert time.monotonic() < end
        time.sleep(0.02)
    wait(ai, "ready")
    assert not (poste.tmp / "data" / "ia-locale" / "legere").exists()  # l'ancien modèle rend sa place


def test_place_insuffisante_dite_avant_de_telecharger(poste, monkeypatch):
    monkeypatch.setattr(local_ai.shutil, "disk_usage", lambda p: type("U", (), {"free": 10})())
    poste.serve = lambda r: pytest.fail("aucun téléchargement attendu")
    ai = poste.open()
    ai.install("legere")
    s = wait(ai, "error", "ready")
    assert s["state"] == "error" and "place sur le disque" in s["message"] and "Go" in s["message"]


def test_mise_au_repos_jamais_pendant_une_reponse(poste):
    """Le repos coupait l'essai du modèle quand celui-ci durait plus que le délai (trouvé en essai réel)."""
    ai = poste.open(idle_s=0.4)
    poste.engine(pause=0.12)  # l'essai dure plus longtemps que le délai de repos
    ai.install("legere")
    assert wait(ai, "ready", "error")["state"] == "ready"
    set_engine(ai)
    assert ask("un deux trois quatre cinq six sept huit neuf dix")[1].finish_reason == "stop"
    end = time.monotonic() + 5
    while ai.status()["running"]:
        assert time.monotonic() < end, "le modèle devait rendre sa mémoire"
        time.sleep(0.05)
    assert ask("réveil")[0].strip() == "Vu : réveil"


def test_panne_du_moteur_sans_consequence(poste):
    ai = poste.open()
    ai.install("legere")
    wait(ai, "ready")
    set_engine(ai)
    with pytest.raises(ProviderError):
        ask("PANNE")
    assert ask("suite")[0].strip() == "Vu : suite"  # processus relancé à la question suivante


def test_moteur_qui_s_arrete_mode_prudent_retenu(poste):
    """Constaté sur une machine d'essai Windows : le moteur s'éteint à la première réponse."""
    poste.engine(trouble=True)
    ai = poste.open()
    ai.install("legere")
    s = wait(ai, "ready", "error")
    assert s["state"] == "ready" and s["careful"] is True and poste.changes == ["legere"]
    ai.close()
    again = poste.open()  # le choix survit au redémarrage : aucun nouvel arrêt à subir
    set_engine(again)
    assert again.status()["careful"] is True and ask("bonjour")[0].strip() == "Vu : bonjour"


def test_arrets_en_cours_d_usage_puis_mode_prudent(poste):
    ai = poste.open()
    ai.install("legere")
    assert wait(ai, "ready")["careful"] is False
    set_engine(ai)
    for expected in (False, True):  # un arrêt isolé ne change rien, le second oui
        with pytest.raises(ProviderError):
            ask("PANNE")
        assert ask("ça va ?")[0].strip() == "Vu : ça va ?"
        assert ai.status()["careful"] is expected


def test_moteur_qui_s_arrete_toujours(poste, monkeypatch):
    asked = []
    monkeypatch.setattr(local_ai, "TRIAL", [{"role": "user", "content": "PANNE"}])
    ai = poste.open()
    start = ai._launch
    monkeypatch.setattr(ai, "_launch", lambda choice: (asked.append(ai._careful), start(choice)))
    ai.install("legere")
    s = wait(ai, "ready", "error")
    assert s["state"] == "error" and "même en mode prudent" in s["message"] and not s["running"]
    assert asked == [False, False, True] and s["careful"] is False and poste.changes == []


def test_serveur_ferme_sans_cle(poste):
    ai = poste.open()
    ai.install("legere")
    wait(ai, "ready")
    url, key = ai.acquire()
    try:
        assert url.startswith("http://127.0.0.1:")
        good = {"authorization": f"Bearer {key}"}
        for headers in ({}, {"authorization": "Bearer faux"}):
            assert httpx.get(f"{url}/models", headers=headers, trust_env=False).status_code == 401
            r = httpx.post(f"{url}/chat/completions", headers=headers, json={"messages": []}, trust_env=False)
            assert r.status_code == 401
        assert httpx.get(f"{url}/models", headers=good, trust_env=False).status_code == 200
        for body in ("pas du JSON", json.dumps({"messages": [{"role": "user"}]})):
            r = httpx.post(f"{url}/chat/completions", headers=good, content=body, trust_env=False)
            assert r.status_code == 422
    finally:
        ai.release()


def test_modele_propose_selon_la_memoire():
    go = 1024**3
    assert recommend(4 * go) is None
    assert recommend(8 * go - 200_000_000) == "legere"  # « 8 Go » annoncés par Windows : un peu moins
    assert recommend(16 * go - 300_000_000) == "precise"
    assert recommend(0) == "legere"  # mémoire inconnue : le plus léger


def test_modeles_a_revision_figee_et_licence_permise():
    for c in local_ai.CHOICES:
        assert len(c.revision) == 40 and c.repo.startswith("OpenVINO/Qwen3-")
        names = {n for n, _, _ in c.files}
        assert {"openvino_model.bin", "openvino_model.xml", "openvino_tokenizer.xml", "config.json"} <= names
        assert all(len(sha) == 64 and size > 0 for _, sha, size in c.files)
