# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Processus de l'IA de cet ordinateur (ADR-0094) : un modèle OpenVINO derrière une adresse locale.

    python -m urag_desktop.local_ai_server <dossier du modèle> [--prudent]

``--prudent`` : sans les optimisations propres à chaque processeur ni la mémoire des consignes. Plus lent au début
de chaque réponse ; réservé aux postes où le moteur s'arrête tout seul (constaté sur une machine d'essai Windows).

Processus à part, et non un fil du service : une panne du moteur ou un manque de mémoire n'emporte pas
Ragoria, et l'arrêter rend toute la mémoire au poste. Il écrit une ligne JSON sur sa sortie standard
(``{"port": …}`` ou ``{"error": …}``), écoute sur 127.0.0.1 seulement, exige la clé reçue par variable
d'environnement, et s'arrête quand son entrée standard se ferme (fin du lanceur).

Format des échanges : « chat completions » d'OpenAI, en flux, comme les autres fournisseurs.
"""

from __future__ import annotations

import hmac
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY_ENV = "URAG_LOCAL_AI_KEY"
CAREFUL = "--prudent"
MAX_BODY = 8 * 1024 * 1024
MAX_OUTPUT = 4096


class OpenVinoEngine:
    """Modèle texte OpenVINO GenAI. Le début commun des questions (les consignes) est gardé en mémoire :
    la première réponse le lit, les suivantes commencent aussitôt."""

    def __init__(self, folder: str, cache_gb: int = 1, careful: bool = False) -> None:
        # 1 Go : 14 000 mots-clés de contexte au moins pour les deux modèles ; au-delà, un poste de 8 Go peine.
        # Mesures d'usage de la bibliothèque : jamais chargées (rien ne part de cet ordinateur).
        sys.modules.setdefault("openvino_telemetry", None)  # type: ignore[arg-type]
        import openvino_genai as genai

        self._genai = genai
        if careful:
            self._pipe = genai.LLMPipeline(folder, "CPU", ATTENTION_BACKEND="SDPA", INFERENCE_PRECISION_HINT="f32")
        else:
            scheduler = genai.SchedulerConfig()
            scheduler.cache_size = cache_gb
            scheduler.enable_prefix_caching = True
            self._pipe = genai.LLMPipeline(folder, "CPU", scheduler_config=scheduler)
        self._tokenizer = self._pipe.get_tokenizer()

    def generate(self, messages: list[dict], max_tokens: int, temperature: float, emit) -> dict:
        """``emit(texte)`` renvoie ``False`` pour arrêter la réponse (personne ne la lit plus)."""
        genai = self._genai
        prompt = self._tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, extra_context={"enable_thinking": False}
        )
        config = genai.GenerationConfig()
        config.max_new_tokens = max_tokens
        config.apply_chat_template = False
        config.do_sample = temperature > 0.2  # en dessous : toujours la même réponse à la même question
        if config.do_sample:
            config.temperature, config.top_p = temperature, 0.9
        stopped = False

        def stream(piece: str):
            nonlocal stopped
            if emit(piece) is False:
                stopped = True
                return genai.StreamingStatus.CANCEL
            return genai.StreamingStatus.RUNNING

        metrics = self._pipe.generate([prompt], config, stream).perf_metrics
        written = metrics.get_num_generated_tokens()
        reason = "stop" if stopped or written < max_tokens else "length"
        return {
            "prompt_tokens": metrics.get_num_input_tokens(),
            "completion_tokens": written,
            "finish_reason": reason,
        }


def make_server(engine, key: str, port: int = 0) -> ThreadingHTTPServer:
    turn = threading.Lock()  # une réponse à la fois : deux ensemble iraient deux fois moins vite

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:  # jamais de question dans un journal
            pass

        def _json(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
            self.close_connection = True

        def _allowed(self) -> bool:
            if hmac.compare_digest(
                self.headers.get("Authorization", "").encode("utf-8", "replace"), f"Bearer {key}".encode()
            ):
                return True
            self._json(401, {"error": {"message": "clé refusée"}})
            return False

        def do_GET(self) -> None:  # noqa: N802 - nom imposé par http.server
            if self._allowed():
                found = self.path == "/v1/models"
                self._json(200 if found else 404, {"data": [{"id": "ia-locale"}]} if found else {"error": {}})

        def do_POST(self) -> None:  # noqa: N802
            if not self._allowed():
                return
            length = int(self.headers.get("Content-Length") or 0)
            if self.path != "/v1/chat/completions" or not 0 < length <= MAX_BODY:
                return self._json(404 if length <= MAX_BODY else 413, {"error": {"message": "demande refusée"}})
            try:
                body = json.loads(self.rfile.read(length))
                messages = [{"role": str(m["role"]), "content": str(m["content"])} for m in body["messages"]]
                limit = max(1, min(int(body.get("max_tokens") or 800), MAX_OUTPUT))
                temperature = float(body.get("temperature") or 0)
            except (ValueError, KeyError, TypeError):
                return self._json(422, {"error": {"message": "demande illisible"}})
            with turn:
                self._stream(messages, limit, temperature)

        def _stream(self, messages: list[dict], limit: int, temperature: float) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

            def send(event: dict | str) -> bool:
                try:
                    payload = event if isinstance(event, str) else json.dumps(event)
                    self.wfile.write(f"data: {payload}\n\n".encode())
                    self.wfile.flush()
                    return True
                except OSError:  # la personne a arrêté la réponse
                    return False

            def emit(piece: str) -> bool:
                return send({"choices": [{"delta": {"content": piece}, "finish_reason": None}]})

            try:
                usage = engine.generate(messages, limit, temperature, emit)
            except Exception as e:  # noqa: BLE001 - réponse déjà commencée : flux coupé, dit par l'appelant
                print(f"réponse interrompue : {type(e).__name__} : {e}", file=sys.stderr, flush=True)
                return
            reason = usage.pop("finish_reason")
            send({"choices": [{"delta": {}, "finish_reason": reason}]})
            send({"choices": [], "usage": usage})
            send("[DONE]")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    key = os.environ.pop(KEY_ENV, "")
    if not args or not key:
        print("usage : python -m urag_desktop.local_ai_server <dossier du modèle>", file=sys.stderr)
        return 2
    out = sys.stdout
    started = time.monotonic()
    try:
        server = make_server(OpenVinoEngine(args[0], careful=CAREFUL in args[1:]), key)
    except Exception as e:  # noqa: BLE001 - rendu au lanceur, qui l'explique
        print(json.dumps({"error": f"{type(e).__name__} : {e}"[:500]}), file=out, flush=True)
        return 1
    ready = {"port": server.server_address[1], "seconds": round(time.monotonic() - started, 1)}
    print(json.dumps(ready), file=out, flush=True)
    threading.Thread(target=server.serve_forever, name="ia-locale", daemon=True).start()
    try:
        while sys.stdin.buffer.read(1):  # fermée quand le lanceur s'arrête, même brutalement
            pass
    except (OSError, ValueError):
        pass
    # Une réponse en cours ne retient pas l'arrêt.
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
