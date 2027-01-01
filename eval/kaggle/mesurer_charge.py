# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: S310, S602, S603, S607 - carnet Kaggle isolé : commandes fixes, seule adresse appelée = Ollama local
"""Carnet Kaggle (GPU) : mesure de charge de la génération, comme sur un serveur Ragoria avec GPU.

Inséré dans le carnet par ``preparer_charge.py`` (la cellule précédente définit ``PROMPTS_GZ_B64`` :
messages construits comme par le moteur, corpus public uniquement). Reproduit l'appel du produit
(adaptateur ``ollama`` : ``/api/chat`` en flux, température 0,1, contexte 8 192 jetons, 800 jetons
de réponse au plus) avec la version d'Ollama de ``infrastructure/compose.yml``.

Pour chaque modèle et chaque nombre d'utilisateurs simultanés : chaque utilisateur pose des
questions en boucle pendant ``DUREE`` secondes. Mesures : délai du premier morceau, durée totale,
vitesse d'écriture, questions par minute, échecs. Résultat : ``/kaggle/working/charge-gpu.json``.
"""

import base64
import gzip
import json
import os
import subprocess
import threading
import time
import urllib.request

MODELES = os.environ.get("URAG_MODELES", "qwen2.5:14b,qwen2.5:7b").split(",")
NIVEAUX = [int(x) for x in os.environ.get("URAG_NIVEAUX", "1,2,4,8").split(",")]
DUREE = int(os.environ.get("URAG_DUREE", "120"))  # secondes de mesure par niveau
OLLAMA_VERSION = "0.12.3"  # même version que infrastructure/compose.yml
OPTIONS = {"temperature": 0.1, "num_ctx": 8192, "num_predict": 800}  # ModelSpec par défaut du produit
OLLAMA = "http://127.0.0.1:11434"
SORTIE = os.environ.get("URAG_SORTIE", "/kaggle/working/charge-gpu.json")


def appel(chemin, corps=None, delai=900):
    donnees = json.dumps(corps).encode() if corps is not None else None
    req = urllib.request.Request(f"{OLLAMA}{chemin}", data=donnees, headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read())


def question(modele, messages):
    """Une question en flux, comme l'adaptateur du produit. Renvoie les mesures."""
    corps = {"model": modele, "messages": messages, "stream": True, "options": OPTIONS}
    req = urllib.request.Request(
        f"{OLLAMA}/api/chat", data=json.dumps(corps).encode(), headers={"content-type": "application/json"}
    )
    t0 = time.time()
    premier = None
    texte = []
    fin = {}
    with urllib.request.urlopen(req, timeout=600) as r:
        for ligne in r:
            if not ligne.strip():
                continue
            m = json.loads(ligne)
            contenu = m.get("message", {}).get("content", "")
            if contenu and premier is None:
                premier = time.time() - t0
            texte.append(contenu)
            if m.get("done"):
                fin = m
    duree = time.time() - t0
    jetons = fin.get("eval_count") or 0
    ecriture = (fin.get("eval_duration") or 0) / 1e9
    return {
        "premier": round(premier if premier is not None else duree, 2),
        "duree": round(duree, 2),
        "jetons_lus": fin.get("prompt_eval_count"),
        "jetons_ecrits": jetons,
        "jetons_par_s": round(jetons / ecriture, 1) if ecriture else None,
        "reponse": "".join(texte),
    }


def quantile(valeurs, q):
    if not valeurs:
        return None
    v = sorted(valeurs)
    return round(v[min(len(v) - 1, int(q * len(v)))], 2)


def niveau(modele, prompts, utilisateurs):
    resultats, verrou = [], threading.Lock()
    debut = time.time()

    def utilisateur(n):
        i = n * 7  # chaque utilisateur commence ailleurs dans la liste
        while time.time() - debut < DUREE:
            p = prompts[i % len(prompts)]
            i += 1
            try:
                r = question(modele, p["messages"])
                r["id"] = p["id"]
            except Exception as e:  # noqa: BLE001 - un échec est une mesure, pas un arrêt
                r = {"id": p["id"], "erreur": f"{type(e).__name__}: {e}"}
            r["fin"] = round(time.time() - debut, 1)
            with verrou:
                resultats.append(r)

    fils = [threading.Thread(target=utilisateur, args=(n,)) for n in range(utilisateurs)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    ecoule = time.time() - debut
    ok = [r for r in resultats if "erreur" not in r]
    jetons = sum(r["jetons_ecrits"] for r in ok)
    return {
        "utilisateurs": utilisateurs,
        "secondes": round(ecoule, 1),
        "questions": len(resultats),
        "echecs": len(resultats) - len(ok),
        "questions_par_min": round(len(ok) / ecoule * 60, 1),
        "premier_morceau_median": quantile([r["premier"] for r in ok], 0.5),
        "premier_morceau_p90": quantile([r["premier"] for r in ok], 0.9),
        "duree_mediane": quantile([r["duree"] for r in ok], 0.5),
        "duree_p90": quantile([r["duree"] for r in ok], 0.9),
        "jetons_par_s_median_par_question": quantile([r["jetons_par_s"] for r in ok if r["jetons_par_s"]], 0.5),
        "jetons_ecrits_par_s_total": round(jetons / ecoule, 1),
        "jetons_lus_median": quantile([r["jetons_lus"] for r in ok if r["jetons_lus"]], 0.5),
        "detail": resultats,
    }


def enregistrer(rapport):
    with open(SORTIE, "w", encoding="utf-8") as f:
        json.dump(rapport, f, ensure_ascii=False, indent=1)


def main():
    gpu = subprocess.run(
        "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", shell=True, capture_output=True, text=True
    ).stdout.strip()
    print("GPU :", gpu or "AUCUN — activer « GPU T4 x2 » dans les réglages du carnet", flush=True)
    # L'installateur d'Ollama a besoin de zstd, absent de l'image Kaggle.
    subprocess.run("apt-get update -qq && apt-get install -y -qq zstd", shell=True, check=True)
    subprocess.run(
        f"curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION={OLLAMA_VERSION} sh", shell=True, check=True
    )
    # Par défaut, réglages d'Ollama du conteneur du produit (aucune variable OLLAMA_* imposée).
    # URAG_OLLAMA_PARALLEL : nombre de réponses rédigées en même temps par Ollama (OLLAMA_NUM_PARALLEL).
    parallele = os.environ.get("URAG_OLLAMA_PARALLEL")
    env = dict(os.environ, **({"OLLAMA_NUM_PARALLEL": parallele} if parallele else {}))
    subprocess.run(["pkill", "-f", "ollama serve"], capture_output=True)  # serveur d'un lancement précédent
    time.sleep(2)
    subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    for _ in range(60):
        try:
            version = appel("/api/version")["version"]
            break
        except OSError:
            time.sleep(2)
    print("Ollama", version, "— réponses simultanées :", parallele or "réglage par défaut", flush=True)

    if "PROMPTS_GZ_B64" in globals():
        prompts = json.loads(gzip.decompress(base64.b64decode(globals()["PROMPTS_GZ_B64"])))
    else:  # variante : fichier prompts*.json ajouté comme jeu de données Kaggle
        import glob

        with open(sorted(glob.glob("/kaggle/input/**/prompts*.json", recursive=True))[0], encoding="utf-8") as f:
            prompts = json.load(f)
    print(len(prompts), "questions", flush=True)

    rapport = {
        "gpu": gpu,
        "ollama": version,
        "ollama_num_parallel": parallele or "défaut",
        "options": OPTIONS,
        "duree_par_niveau": DUREE,
        "modeles": [],
    }
    for modele in MODELES:
        t = time.time()
        tire = subprocess.run(["ollama", "pull", modele], capture_output=True, text=True)
        if tire.returncode != 0:
            print(f"{modele} : téléchargement impossible ({tire.stderr[-200:]})", flush=True)
            continue
        entree = {"modele": modele, "telechargement_s": round(time.time() - t), "niveaux": []}
        t = time.time()
        froid = question(modele, prompts[0]["messages"])  # chargement en mémoire du GPU
        entree["premiere_question_a_froid_s"] = round(time.time() - t, 1)
        entree["memoire_gpu"] = subprocess.run(
            "nvidia-smi --query-gpu=memory.used --format=csv,noheader", shell=True, capture_output=True, text=True
        ).stdout.strip()
        print(
            f"\n{modele} : chargé, 1re question à froid {entree['premiere_question_a_froid_s']} s ; "
            f"mémoire GPU {entree['memoire_gpu']!r} ; exemple : {froid['reponse'][:160]!r}",
            flush=True,
        )
        rapport["modeles"].append(entree)
        entete = ("util.", "q/min", "1er morceau méd/p90", "durée méd/p90", "jetons/s/q", "jetons/s total", "échecs")
        print(" | ".join(entete), flush=True)
        for u in NIVEAUX:
            r = niveau(modele, prompts, u)
            entree["niveaux"].append(r)
            enregistrer(rapport)
            ligne = (
                u,
                r["questions_par_min"],
                f"{r['premier_morceau_median']} / {r['premier_morceau_p90']}",
                f"{r['duree_mediane']} / {r['duree_p90']}",
                r["jetons_par_s_median_par_question"],
                r["jetons_ecrits_par_s_total"],
                r["echecs"],
            )
            print(" | ".join(map(str, ligne)), flush=True)
        subprocess.run(["ollama", "stop", modele], capture_output=True)
    enregistrer(rapport)
    print(f"\nterminé : {SORTIE} (onglet Output du carnet)", flush=True)


main()
