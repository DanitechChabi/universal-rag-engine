# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Publication de l'installateur Windows (ADR-0102), contre un dépôt Git local et le vrai fichier de travail GitHub."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).parents[1]
MODELE = RACINE / "tools/depot-telechargements"
pytestmark = pytest.mark.skipif(not (shutil.which("jq") and shutil.which("bash")), reason="jq ou bash absent")


def git(dossier: Path, *commande: str) -> str:
    qui = ("-c", "user.name=Essai", "-c", "user.email=essai@example.com")
    return subprocess.run(["git", *qui, *commande], cwd=dossier, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def outil(tmp_path, monkeypatch):
    """Dépôt public d'essai, prêt comme le vrai, et l'outil réglé dessus avec des morceaux de 1 000 octets."""
    graine = tmp_path / "graine"
    shutil.copytree(MODELE, graine)
    git(tmp_path, "init", "-q", "-b", "main", str(graine))
    git(graine, "add", "-A")
    git(graine, "commit", "-q", "-m", "modèle")
    git(tmp_path, "clone", "-q", "--bare", str(graine), "public.git")
    spec = importlib.util.spec_from_file_location("publier_installateur", RACINE / "tools/publier_installateur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ORIGINE", str(tmp_path / "public.git"))
    monkeypatch.setattr(module, "MORCEAU", 1000)
    dit = tmp_path / "nouveautes.json"
    dit.write_text(
        json.dumps({"1.2.3": {"tous": ["Plus rapide."], "administrateur": ["Plus simple."]}, "0.11.0": {"tous": ["x"]}})
    )
    monkeypatch.setattr(module, "NOUVEAUTES", dit)
    for nom in ("GITHUB_ACTIONS", "JETON_TELECHARGEMENTS"):
        monkeypatch.delenv(nom, raising=False)
    module.public = tmp_path / "public.git"
    return module


def installateur(dossier: Path, version: str, taille: int = 3500) -> Path:
    fichier = dossier / f"Ragoria_{version}_x64-setup.exe"
    fichier.write_bytes(b"MZ" + bytes(i * 7 % 251 for i in range(taille - 2)))
    return fichier


def rassembler(tmp_path: Path, public: Path, version: str) -> subprocess.CompletedProcess:
    """La première étape du travail GitHub, telle qu'écrite dans le fichier, sur la branche reçue."""
    travail = tmp_path / f"runner-{version}"
    git(tmp_path, "clone", "-q", "-b", f"publication/v{version}", str(public), str(travail))
    etapes = yaml.safe_load((MODELE / ".github/workflows/publier.yml").read_text())["jobs"]["publier"]["steps"]
    env = {**os.environ, "GITHUB_REF_NAME": f"publication/v{version}", "GITHUB_ENV": str(travail / "env")}
    return subprocess.run(
        ["bash", "-eo", "pipefail", "-c", etapes[1]["run"]], cwd=travail, env=env, capture_output=True, text=True
    )


def test_installateur_envoye_en_morceaux_et_rassemble_a_l_identique(outil, tmp_path, monkeypatch):
    fichier = installateur(tmp_path, "1.2.3")
    vus = []
    monkeypatch.setattr(outil, "en_ligne", lambda: {"version": "1.2.2"})
    monkeypatch.setattr(outil, "verifier", vus.append)
    monkeypatch.setattr(outil.sys, "argv", ["x", str(fichier)])
    outil.main()
    branche = "publication/v1.2.3"
    assert git(outil.public, "ls-tree", "--name-only", branche, "publication/").split() == [
        *(
            f"publication/{n}"
            for n in ("notes.md", "partie-001", "partie-002", "partie-003", "partie-004", "version.json")
        )
    ]
    # « version.json » arrive dans le dernier envoi seulement : c'est lui qui déclenche la publication.
    assert git(outil.public, "show", "--stat", "--format=", branche).count("version.json") == 1
    assert "version.json" not in git(outil.public, "ls-tree", "-r", "--name-only", f"{branche}~1")
    r = rassembler(tmp_path, outil.public, "1.2.3")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "runner-1.2.3" / fichier.name).read_bytes() == fichier.read_bytes()
    assert vus[0]["sha256"] == hashlib.sha256(fichier.read_bytes()).hexdigest()
    assert "fichier=Ragoria_1.2.3_x64-setup.exe" in (tmp_path / "runner-1.2.3/env").read_text()
    # Ce qu'elle apporte part avec elle : les Ragoria déjà installés le montrent avant de télécharger (ADR-0141).
    fiche = json.loads(git(outil.public, "show", f"{branche}:publication/version.json"))
    assert fiche["nouveautes"] == ["Plus rapide.", "Plus simple."] == vus[0]["nouveautes"]
    assert "- Plus rapide.\n- Plus simple.\n" in git(outil.public, "show", f"{branche}:publication/notes.md")
    # La branche principale du dépôt public ne reçoit jamais l'installateur.
    assert "partie-" not in git(outil.public, "ls-tree", "-r", "--name-only", "main")


def test_une_version_qui_ne_dit_pas_ce_qu_elle_apporte_n_est_pas_publiee(outil, tmp_path, monkeypatch):
    monkeypatch.setattr(outil, "en_ligne", lambda: {"version": "1.2.3"})
    monkeypatch.setattr(outil.sys, "argv", ["x", str(installateur(tmp_path, "1.3.0"))])
    with pytest.raises(SystemExit, match=r"Rien n'est dit de la version 1\.3\.0"):
        outil.main()
    assert "publication/" not in git(outil.public, "branch", "--list")


def test_un_morceau_abime_n_est_pas_publie(outil, tmp_path):
    fichier = installateur(tmp_path, "1.2.4")
    fiche = {"version": "1.2.4", "taille": 3500, "sha256": "0" * 64, "date": "2026-12-22"}
    outil.deposer(fichier, fiche, tmp_path)
    assert rassembler(tmp_path, outil.public, "1.2.4").returncode != 0


def test_un_envoi_interrompu_est_repris_depuis_le_debut(outil, tmp_path):
    fiche = {"version": "1.2.5", "taille": 3500, "sha256": "", "date": "2026-12-22"}
    for passage in ("a", "b"):
        dossier = tmp_path / passage
        dossier.mkdir()
        fichier = installateur(dossier, "1.2.5", 3500 if passage == "b" else 5000)
        fiche |= {"taille": fichier.stat().st_size, "sha256": hashlib.sha256(fichier.read_bytes()).hexdigest()}
        outil.deposer(fichier, fiche, dossier)
    assert rassembler(tmp_path, outil.public, "1.2.5").returncode == 0


def test_rien_a_publier(outil, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(outil, "deposer", lambda *a: pytest.fail("ne doit pas envoyer"))
    monkeypatch.setattr(outil, "en_ligne", lambda: {"version": "0.10.0"})
    monkeypatch.setattr(outil.sys, "argv", ["x", str(installateur(tmp_path, "0.9.9"))])
    outil.main()
    assert "Rien à faire" in capsys.readouterr().out
    # Dans GitHub Actions sans jeton : un avis, pas un échec.
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(outil.sys, "argv", ["x", str(installateur(tmp_path, "0.11.0"))])
    outil.main()
    assert "JETON_TELECHARGEMENTS" in capsys.readouterr().out


def test_le_jeton_n_apparait_ni_dans_la_commande_ni_dans_le_dossier(outil, tmp_path, monkeypatch):
    monkeypatch.setenv("JETON_TELECHARGEMENTS", "jeton-tres-secret")
    vues = []
    vrai = subprocess.run
    monkeypatch.setattr(outil.subprocess, "run", lambda c, **k: (vues.append((c, k["env"])), vrai(c, **k))[1])
    fichier = installateur(tmp_path, "2.0.0", 1500)
    outil.deposer(fichier, {"version": "2.0.0", "taille": 1500, "sha256": "x", "date": "d"}, tmp_path)
    assert vues and all("jeton-tres-secret" not in json.dumps(c) and "JETON_TELECHARGEMENTS" not in e for c, e in vues)
    assert all(e["GIT_CONFIG_KEY_0"].startswith("http.https://github.com/") for _, e in vues)
    assert "secret" not in (tmp_path / "depot/.git/config").read_text()
