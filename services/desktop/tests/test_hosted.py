"""Mode hébergé (ADR-0045) : premier démarrage, réglages Server. L'essai complet se fait sur l'image."""

# ruff: noqa: S104 - adresse d'écoute du conteneur, vérifiée ici

from __future__ import annotations

import io
from pathlib import Path

import pytest
from urag_desktop import profile
from urag_desktop.hosted import HostedLauncher
from urag_desktop.launcher import Resources


def _hosted(tmp_path: Path, password: str = "") -> HostedLauncher:
    res = Resources(tmp_path / "pg", tmp_path / "qdrant", None, tmp_path / "db")
    return HostedLauncher(tmp_path / "data", res, "s" * 43, emit_stream=io.StringIO(), bind_host="0.0.0.0",
                          bind_port=8080, initial_admin_password=password)  # fmt: skip


@pytest.mark.parametrize("password", ["", "court"])
def test_premier_demarrage_exige_un_mot_de_passe(tmp_path, password):
    with pytest.raises(RuntimeError, match="URAG_ADMIN_PASSWORD"):
        _hosted(tmp_path, password)._profile()
    assert not (tmp_path / "data" / "profile.json").exists()


def test_mot_de_passe_retenu_puis_inutile(tmp_path):
    (tmp_path / "data").mkdir()
    s = _hosted(tmp_path, "un mot de passe solide")._profile()
    assert s.admin_password == "un mot de passe solide"
    assert len(s.master_key) == 64 and s.pg_app_password != s.admin_password
    # Démarrages suivants : le profil suffit, la variable n'est plus demandée.
    again = _hosted(tmp_path)._profile()
    assert again == profile.load(tmp_path / "data" / "profile.json") == s
    assert "solide" not in repr(_hosted(tmp_path, "un mot de passe solide"))


def test_reglages_server(tmp_path, monkeypatch):
    monkeypatch.setenv("ALTARE_URL", "https://ragoria.go.altare.global")
    monkeypatch.delenv("URAG_PUBLIC_URL", raising=False)
    h = _hosted(tmp_path)
    h.qdrant = type("Q", (), {"url": "http://127.0.0.1:1"})()
    st = h.settings(profile.ProfileSecrets.new(), 8080)
    assert st.mode == "server" and st.desktop_secret is None and st.cookie_secure
    assert (st.api_host, st.api_port) == ("0.0.0.0", 8080)
    assert st.public_url == "https://ragoria.go.altare.global"
    assert st.web_dir is None and st.refresh_token_ttl_hours == 12 and st.ocr_engine == "tesseract"
    assert st.rerank_backend == "none"  # trop lent sur 1,25 CPU (ADR-0045)
    monkeypatch.setenv("ALTARE_URL", "http://non-chiffre.exemple")
    assert h.settings(profile.ProfileSecrets.new(), 8080).public_url is None
