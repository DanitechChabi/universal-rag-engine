# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » importée de test_phase1
"""Le premier jour (ADR-0145) : les documents répondent par leurs mots avant que leur sens soit calculé, celui qu'une
personne dépose passe devant, et une longue lecture reprend à la page où elle s'est arrêtée."""

from __future__ import annotations

import threading
import uuid
from types import SimpleNamespace

import pytest
import urag_core.ingestion as ingestion
from PIL import Image, ImageDraw
from sqlalchemy import text
from urag_core.ingestion import IngestionService
from urag_core.jobs import NEW, UNDERSTAND, Job, take
from urag_core.ocr import OcrPage
from urag_worker.main import Pace, Worker

from tests.integration.test_mes_documents import _send, _user
from tests.integration.test_phase1 import env, search, sync  # noqa: F401

pytestmark = pytest.mark.integration
WORDS = ("sync_source", "ingest_document")


class Cut(BaseException):
    """Coupure de courant : rien ne s'exécute après elle."""


LINES = (
    "La parcelle d'Adjarra est bornée au nord par la lagune.",
    "Le marché de Ouidah rouvre chaque vendredi matin.",
    "Savè compte douze greniers communaux en bon état.",
    "La piste de Kandi sera rechargée avant les pluies.",
    "Natitingou demande deux forages supplémentaires.",
    "Le barrage de Parakou alimente quatre quartiers.",
    "Bohicon reçoit le train de marchandises le lundi.",
    "Lokossa tient son registre foncier à jour.",
)


class Scanner:
    """Faux moteur : lit le numéro de la page dans sa teinte de gris. ``at`` : ce qui arrive à une page donnée."""

    name = "faux-moteur"

    def __init__(self, at=None) -> None:
        self.at = at or {}
        self.read: list[int] = []
        self._lock = threading.Lock()

    def recognize(self, image) -> OcrPage:
        page = (255 - image.convert("L").getpixel((5, 5))) // 10
        with self._lock:
            self.read.append(page)
        if page in self.at:
            self.at[page]()
        return OcrPage(LINES[page - 1], 0.931)


def scan(path, pages: int, mark: int = 60) -> None:
    images = []
    for n in range(1, pages + 1):
        im = Image.new("L", (300, 400), 255 - 10 * n)
        ImageDraw.Draw(im).rectangle((50, 50, mark, 60), fill=0)
        images.append(im)
    images[0].save(path, save_all=True, append_images=images[1:], resolution=72)


@pytest.fixture(autouse=True)
def _at_once(env, monkeypatch):
    """Une page à la fois, chaque pas compté ; la file est vide au départ et à l'arrivée."""
    monkeypatch.setenv("URAG_OCR_THREADS", "1")
    monkeypatch.setattr(Pace, "EVERY_S", 0.0)
    sync(env)
    before = set(env["corpus"].iterdir())
    yield
    for path in set(env["corpus"].iterdir()) - before:
        path.unlink()
    sync(env)


@pytest.fixture
def scanner(env):
    """Le même travailleur, avec une reconnaissance de texte."""

    def build(at=None) -> tuple[Worker, Scanner]:
        st, engine = env["state"], Scanner(at)
        return Worker(st.db, IngestionService(st.db, st.vectors, st.encoder, st.settings.tmp_dir, ocr=engine)), engine

    return build


def _org(env) -> uuid.UUID:
    login = env["client"].get("/api/v1/auth/me", headers=env["admin_a"]).json()["login"]
    with env["worker"].db.anonymous() as conn:
        return uuid.UUID(str(conn.execute(text("SELECT org_id FROM urag_auth_lookup(:l)"), {"l": login}).scalar_one()))


def _rows(env, sql: str, **values) -> list:
    with env["worker"].db.org(_org(env)) as conn:
        return list(conn.execute(text(sql), values).all())


def _doc(env, filename: str) -> SimpleNamespace:
    row = _rows(
        env,
        """SELECT d.id, d.status::text AS status, d.status_detail AS detail, d.current_version_id AS version,
                  coalesce(v.chunk_count, 0) AS chunks, v.ocr_min_confidence AS confidence
           FROM documents d LEFT JOIN document_versions v ON v.id = d.current_version_id
           WHERE d.filename = :f ORDER BY d.created_at DESC LIMIT 1""",
        f=filename,
    )
    return SimpleNamespace(**row[0]._mapping)


def _job(env, document_id) -> SimpleNamespace:
    row = _rows(
        env,
        """SELECT status::text AS status, attempts, priority, progress, payload FROM jobs
           WHERE payload->>'document_id' = :d AND kind = 'ingest_document' ORDER BY id DESC LIMIT 1""",
        d=str(document_id),
    )
    return SimpleNamespace(**row[0]._mapping)


def _ask_sync(env) -> None:
    assert env["client"].post(f"/api/v1/sources/{env['source']}/sync", headers=env["admin_a"]).status_code == 202


def _turn(env, worker: Worker, kinds: tuple[str, ...] | None = None) -> Job | None:
    """Une tâche, la prochaine : rend ce qui vient d'être traité."""
    with worker.db.org(_org(env)) as conn:
        job = take(conn, worker.name, kinds)
    if job is not None:
        worker._run(job)
    return job


def _all(env, worker: Worker, kinds: tuple[str, ...] | None = None) -> list[Job]:
    done = []
    while (job := _turn(env, worker, kinds)) is not None:
        done.append(job)
        assert len(done) < 100
    return done


def _in_index(env, version) -> int:
    service = env["worker"].ingestion
    with env["worker"].db.org(_org(env)) as conn:
        collection = service.profile(conn).collection
    return service.vectors.version_count(collection, _org(env), version)


def _kept(env, filename: str) -> int:
    sql = "SELECT count(*) AS n FROM page_readings WHERE document_id = :d"
    return _rows(env, sql, d=_doc(env, filename).id)[0].n


def _indexing(env, who: str = "admin_a") -> dict:
    return env["client"].get("/api/v1/indexing", headers=env[who]).json()


# ---------------------------------------------------------------- les mots d'abord


def test_un_document_repond_par_ses_mots_avant_que_son_sens_soit_calcule(env):
    for n in range(3):
        (env["corpus"] / f"fiche_{n}.txt").write_text(f"La pirogue {n}42 est amarrée au quai de Ganvié.", "utf-8")
    _ask_sync(env)
    assert [j.kind for j in _all(env, env["worker"], WORDS)] == ["sync_source"] + ["ingest_document"] * 3
    docs = [_doc(env, f"fiche_{n}.txt") for n in range(3)]
    assert all(d.status == "indexed" and d.chunks >= 1 and _in_index(env, d.version) == 0 for d in docs)
    hit = search(env, "bob", "où est amarrée la pirogue 142")[0]
    assert hit["title"] == "fiche_1" and hit["channels"] == ["lexical"]
    # Le reste est en route : ce n'est ni une lecture à faire, ni un passage perdu.
    # Une question qui n'a pas trouvé sa réponse le dit à la personne qui peut voir ces documents, et à elle seule.
    rag = env["state"].rag
    assert rag._not_ready(_org(env), uuid.UUID(env["bob_id"])) == {"documents_non_lus": 0, "documents_a_affiner": 3}
    carol = uuid.UUID(env["client"].get("/api/v1/auth/me", headers=env["carol"]).json()["user_id"])
    assert rag._not_ready(_org(env), carol)["documents_a_affiner"] == 0
    now = _indexing(env)
    assert now["refining"] == 3 and now["queued"] == 0 and now["active"] is False
    assert _indexing(env, "carol")["refining"] == 0
    service = env["worker"].ingestion
    assert service.index_gaps(_org(env))[0] == [] and service.repair(_org(env))["restored"] == 0
    sync_again = service.sync_source(_org(env), uuid.UUID(env["source"]), "full")
    assert sync_again.queued == 0
    assert {j.kind for j in _all(env, env["worker"])} == {UNDERSTAND}
    assert all(_in_index(env, d.version) == d.chunks for d in docs)
    assert "dense" in search(env, "bob", "pirogue amarrée au quai")[0]["channels"]
    assert _indexing(env)["refining"] == 0


def test_tous_les_mots_passent_avant_le_premier_sens(env):
    for n in range(3):
        (env["corpus"] / f"bordereau_{n}.txt").write_text(f"Bordereau de versement {n}", "utf-8")
    _ask_sync(env)
    kinds = [j.kind for j in _all(env, env["worker"])]
    assert kinds == ["sync_source"] + ["ingest_document"] * 3 + [UNDERSTAND] * 3


def test_le_document_qu_une_personne_depose_passe_devant(env, monkeypatch, tmp_path):
    c = env["client"]
    _, dina = _user(env, "Dina")
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    settings = {"enabled": True, "max_documents": 3, "max_size_mb": 1}
    assert c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"], json=settings).status_code == 204
    for n in range(4):
        (env["corpus"] / f"registre_{n}.txt").write_text(f"Registre des naissances {n}", "utf-8")
    _ask_sync(env)
    assert _turn(env, env["worker"]).kind == "sync_source"
    assert _turn(env, env["worker"]).kind == "ingest_document"
    assert _send(env, dina, "Mon bail.txt", b"Le bail de Dina finit le 3 mars 2028.").status_code == 201
    done = [_turn(env, env["worker"]) for _ in range(3)]
    mine = _doc(env, "Mon bail.txt")
    assert [j.kind for j in done] == ["sync_source", "ingest_document", UNDERSTAND]
    assert {j.payload["document_id"] for j in done[1:]} == {str(mine.id)}
    assert mine.status == "indexed" and _in_index(env, mine.version) == mine.chunks
    _all(env, env["worker"])


def test_les_scans_apres_les_documents_tapes(env, scanner):
    scan(env["corpus"] / "a_scan.pdf", 4)
    scan(env["corpus"] / "b_court.pdf", 2)
    (env["corpus"] / "z_courrier.txt").write_text("Courrier arrivé de la mairie de Porto-Novo. " * 400, "utf-8")
    worker, engine = scanner()
    _ask_sync(env)
    done = _all(env, worker, WORDS)
    names = {str(_doc(env, n).id): n for n in ("a_scan.pdf", "b_court.pdf", "z_courrier.txt")}
    order = [names[j.payload["document_id"]] for j in done if j.kind == "ingest_document"]
    # Le long scan s'écarte dès qu'on l'ouvre : les autres, même plus gros, n'attendent pas ses pages.
    assert order.index("a_scan.pdf") < order.index("z_courrier.txt") and order[-1] == "a_scan.pdf"
    assert order.count("a_scan.pdf") == 2 and order.count("b_court.pdf") == 1
    assert sorted(engine.read) == [1, 1, 2, 2, 3, 4]
    doc = _doc(env, "a_scan.pdf")
    assert doc.status == "indexed" and _job(env, doc.id).attempts == 1 and _kept(env, "a_scan.pdf") == 0
    _all(env, worker)


def _retrieve(env, query: str, **filters) -> list:
    from urag_core.permissions import AccessScope
    from urag_core.retrieval import SearchFilters

    with env["state"].db.org(_org(env)) as conn:
        scope = AccessScope.for_user(conn, _org(env), uuid.UUID(env["bob_id"]))
        return env["state"].retriever.search(conn, scope, query, limit=8, filters=SearchFilters(**filters))


def test_un_document_joint_tout_juste_lu_a_toujours_de_quoi_repondre(env, long_text):
    """« De quoi parle-t-il ? » ne reprend aucun de ses mots, et son sens n'est pas encore calculé."""
    found = _retrieve(env, "De quoi parle-t-il ?", document_ids=(long_text.id,))
    assert found and {p.document_id for p in found} == {long_text.id}
    assert found[0].text.startswith("Règlement") and found[0].channels == ("parcours",)
    assert _retrieve(env, "toiture du lot 5", document_ids=(long_text.id,))[0].channels == ("lexical",)
    _all(env, env["worker"])
    assert all(
        "parcours" not in p.channels for p in _retrieve(env, "De quoi parle-t-il ?", document_ids=(long_text.id,))
    )


def test_des_mots_neufs_ne_passent_pas_derriere_des_passages_voisins(env):
    """Un document dont le sens se calcule encore n'est trouvé que par ses mots : il garde sa place devant ceux que
    la recherche par le sens propose faute de mieux."""
    (env["corpus"] / "acte.txt").write_text("Acte de notoriété établi à Kétou pour la famille Adékambi.", "utf-8")
    _ask_sync(env)
    _all(env, env["worker"], WORDS)
    first = _retrieve(env, "notoriété de la famille Adékambi")[0]
    assert first.title == "acte" and first.score == pytest.approx(2 / 61)
    _all(env, env["worker"])


# ---------------------------------------------------------------- une longue lecture s'arrête et reprend


def test_un_long_scan_laisse_passer_une_personne_puis_reprend_a_sa_page(env, scanner, monkeypatch, tmp_path):
    c = env["client"]
    _, eli = _user(env, "Eli")
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    settings = {"enabled": True, "max_documents": 3, "max_size_mb": 1}
    assert c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"], json=settings).status_code == 204
    scan(env["corpus"] / "cadastre.pdf", 6)
    sent = []
    worker, engine = scanner({3: lambda: sent.append(_send(env, eli, "Devis.txt", b"Devis du toit : 85 000 FCFA"))})
    _ask_sync(env)
    done = _all(env, worker)
    assert sent[0].status_code == 201
    big, small = _doc(env, "cadastre.pdf"), _doc(env, "Devis.txt")
    order = [j.payload.get("document_id") for j in done if j.kind == "ingest_document"]
    assert order == [str(big.id), str(small.id), str(big.id)]
    assert engine.read == [1, 2, 3, 4, 5, 6]  # chaque page une seule fois
    job = _job(env, big.id)
    assert (job.status, job.attempts, job.priority) == ("succeeded", 1, NEW)
    assert big.status == "indexed" and round(big.confidence, 3) == 0.931 and _kept(env, "cadastre.pdf") == 0
    assert "page 2" in [h["pages"] for h in search(env, "bob", "marché de Ouidah") if h["title"] == "cadastre"]


def _cut() -> None:
    raise Cut


def _power_back(env) -> None:
    """Ragoria est rouvert : ce qui tournait au moment de la coupure est repris tout de suite."""
    worker = Worker(env["state"].db, env["worker"].ingestion)
    worker._resume()


@pytest.mark.parametrize("filename", ["actes.pdf", "actes.tiff"])  # un TIFF contient souvent tout un dossier
def test_apres_une_coupure_de_courant_la_lecture_reprend_a_la_page_suivante(env, scanner, filename):
    scan(env["corpus"] / filename, 6, mark=70)
    worker, first = scanner({4: _cut})
    _ask_sync(env)
    with pytest.raises(Cut):
        _all(env, worker)
    doc = _doc(env, filename)
    assert doc.status == "processing" and _job(env, doc.id).status == "running" and _kept(env, filename) == 3
    assert _job(env, doc.id).progress == pytest.approx(0.5)
    now = _indexing(env)
    assert now["active"] and now["running"][0] == {"name": filename, "progress": pytest.approx(0.5)}
    _power_back(env)
    worker, second = scanner()
    _all(env, worker)
    assert first.read == [1, 2, 3, 4] and second.read == [4, 5, 6]
    doc = _doc(env, filename)
    assert doc.status == "indexed" and _kept(env, filename) == 0 and _in_index(env, doc.version) == doc.chunks
    assert "page 1" in [h["pages"] for h in search(env, "bob", "parcelle d'Adjarra") if h["title"] == "actes"]


def test_des_coupures_repetees_ne_font_pas_croire_le_fichier_abime(env, scanner):
    scan(env["corpus"] / "plan.pdf", 8, mark=80)
    _ask_sync(env)
    for page in range(2, 9):  # sept soirs de suite, une page de plus chaque jour
        worker, _ = scanner({page: _cut})
        with pytest.raises(Cut):
            _all(env, worker)
        _power_back(env)
    assert _job(env, _doc(env, "plan.pdf").id).status == "queued"
    worker, engine = scanner()
    _all(env, worker)
    assert engine.read == [8] and _doc(env, "plan.pdf").status == "indexed"


def test_un_arret_toujours_a_la_meme_page_finit_par_etre_dit(env, scanner):
    scan(env["corpus"] / "casse.pdf", 4, mark=90)
    _ask_sync(env)
    for _ in range(5):
        worker, _ = scanner({2: _cut})
        with pytest.raises(Cut):
            _all(env, worker)
        _power_back(env)
    doc = _doc(env, "casse.pdf")
    assert doc.status == "failed" and "abîmé" in doc.detail
    assert _all(env, scanner()[0]) == []


def test_fermer_ragoria_arrete_la_lecture_sans_rien_perdre(env, scanner):
    scan(env["corpus"] / "minutes.pdf", 5, mark=100)
    worker, engine = scanner()
    engine.at[2] = worker.stop
    _ask_sync(env)
    assert _turn(env, worker).kind == "sync_source"
    _turn(env, worker)
    doc = _doc(env, "minutes.pdf")
    job = _job(env, doc.id)
    assert engine.read == [1, 2] and (job.status, job.attempts) == ("queued", 0) and doc.status == "pending"
    worker, again = scanner()
    _all(env, worker)
    assert again.read == [3, 4, 5] and _doc(env, "minutes.pdf").status == "indexed"


def test_un_fichier_modifie_entre_temps_est_relu_en_entier(env, scanner):
    path = env["corpus"] / "liste.pdf"
    scan(path, 4, mark=110)
    worker, _ = scanner({3: _cut})
    _ask_sync(env)
    with pytest.raises(Cut):
        _all(env, worker)
    scan(path, 4, mark=120)
    _power_back(env)
    worker, engine = scanner()
    _all(env, worker)
    assert engine.read == [1, 2, 3, 4] and _kept(env, "liste.pdf") == 0


def test_un_document_retire_pendant_sa_lecture_n_est_pas_lu_jusqu_au_bout(env, scanner):
    scan(env["corpus"] / "secret.pdf", 6, mark=130)

    def exclude() -> None:
        r = env["client"].post(f"/api/v1/documents/{_doc(env, 'secret.pdf').id}/exclude", headers=env["admin_a"])
        assert r.status_code == 204

    worker, engine = scanner({2: exclude})
    _ask_sync(env)
    _all(env, worker)
    assert engine.read == [1, 2] and _kept(env, "secret.pdf") == 0
    assert "secret" not in [h["title"] for h in search(env, "bob", "parcelle d'Adjarra")]
    doc = _doc(env, "secret.pdf")
    assert env["client"].post(f"/api/v1/documents/{doc.id}/include", headers=env["admin_a"]).status_code == 204
    worker, again = scanner()
    _all(env, worker)
    assert again.read == [1, 2, 3, 4, 5, 6] and _doc(env, "secret.pdf").status == "indexed"


# ---------------------------------------------------------------- le sens, par tranches


@pytest.fixture
def long_text(env, monkeypatch):
    """Un document de plusieurs tranches, lu par ses mots."""
    monkeypatch.setattr(ingestion, "SLICE", 2)
    parts = [f"Article {n}. Le locataire du lot {n} entretient sa toiture. " + "Il paie. " * 90 for n in range(1, 9)]
    (env["corpus"] / "reglement.txt").write_text("\n\n".join([f"Règlement {uuid.uuid4()}", *parts]), "utf-8")
    _ask_sync(env)
    _all(env, env["worker"], WORDS)
    doc = _doc(env, "reglement.txt")
    assert doc.chunks >= 6
    return doc


def _during(env, monkeypatch, call: int, event) -> list[int]:
    """Fait arriver ``event`` pendant le calcul de la tranche ``call`` ; rend la taille des tranches calculées."""
    encoder, sizes = env["worker"].ingestion.encoder, []
    real = type(encoder).encode

    def encode(self, texts):
        sizes.append(len(texts))
        if len(sizes) == call:
            event()
        return real(self, texts)

    monkeypatch.setattr(type(encoder), "encode", encode)
    return sizes


def test_le_sens_interrompu_ne_recalcule_que_le_reste(env, long_text, monkeypatch):
    with monkeypatch.context() as m:
        _during(env, m, 3, _cut)
        with pytest.raises(Cut):
            _all(env, env["worker"])
    assert _in_index(env, long_text.version) == 4
    _power_back(env)
    sizes = _during(env, monkeypatch, 0, None)
    _all(env, env["worker"])
    assert sum(sizes) == long_text.chunks - 4 and _in_index(env, long_text.version) == long_text.chunks


def _payloads(env, version) -> list[dict]:
    service = env["worker"].ingestion
    with env["worker"].db.org(_org(env)) as conn:
        collection = service.profile(conn).collection
    ids = [str(i) for i in service.vectors.version_points(collection, _org(env), version)]
    return [p.payload for p in service.vectors.client.retrieve(collection, ids, with_payload=True)]


def test_des_droits_retires_pendant_le_calcul_valent_pour_tous_les_passages(env, long_text, monkeypatch):
    someone = f"sp:{uuid.uuid4()}"

    def revoke() -> None:
        with env["worker"].db.org(_org(env)) as conn:
            conn.execute(
                text("UPDATE documents SET access_keys = ARRAY[CAST(:k AS text)] WHERE id = :d"),
                {"k": someone, "d": long_text.id},
            )

    _during(env, monkeypatch, 2, revoke)
    _all(env, env["worker"])
    found = _payloads(env, long_text.version)
    assert len(found) == long_text.chunks and {tuple(p["access_keys"]) for p in found} == {(someone,)}


def test_des_droits_changes_pendant_un_arret_valent_aussi_pour_ce_qui_etait_deja_calcule(env, long_text, monkeypatch):
    with monkeypatch.context() as m:
        _during(env, m, 3, _cut)
        with pytest.raises(Cut):
            _all(env, env["worker"])
    someone = f"sp:{uuid.uuid4()}"
    with env["worker"].db.org(_org(env)) as conn:
        conn.execute(
            text("UPDATE documents SET access_keys = ARRAY[CAST(:k AS text)] WHERE id = :d"),
            {"k": someone, "d": long_text.id},
        )
    _power_back(env)
    _all(env, env["worker"])
    assert {tuple(p["access_keys"]) for p in _payloads(env, long_text.version)} == {(someone,)}


def test_un_document_remplace_pendant_le_calcul_ne_laisse_rien_derriere_lui(env, long_text, monkeypatch):
    def replace() -> None:
        (env["corpus"] / "reglement.txt").write_text("Article unique. Le lot 9 est vendu.", "utf-8")
        other = Worker(env["state"].db, env["worker"].ingestion)
        _ask_sync(env)
        _all(env, other, WORDS)

    _during(env, monkeypatch, 2, replace)
    _all(env, env["worker"])
    now = _doc(env, "reglement.txt")
    assert now.version != long_text.version
    assert _in_index(env, long_text.version) == 0 and _in_index(env, now.version) == now.chunks


def test_une_personne_passe_devant_le_calcul_du_sens(env, long_text, monkeypatch):
    def arrive() -> None:
        (env["corpus"] / "nouveau.txt").write_text("Nouveau courrier de la SONEB.", "utf-8")
        _ask_sync(env)

    _during(env, monkeypatch, 1, arrive)
    done = [(j.kind, j.attempts) for j in _all(env, env["worker"])]
    assert done == [
        (UNDERSTAND, 1),
        ("sync_source", 1),
        ("ingest_document", 1),
        (UNDERSTAND, 1),
        (UNDERSTAND, 1),
    ]
    assert _in_index(env, long_text.version) == long_text.chunks


def test_un_sens_impossible_a_calculer_est_repris_le_lendemain(env, long_text, monkeypatch):
    """Le service qui calcule le sens est arrêté toute la nuit : le document répond par ses mots, puis se complète."""

    def broken(self, texts):
        raise OSError("service d'encodage arrêté")

    later = "UPDATE jobs SET run_after = now() WHERE status = 'queued' AND kind = :k RETURNING id"
    tries = 0
    with monkeypatch.context() as night:
        night.setattr(type(env["worker"].ingestion.encoder), "encode", broken)
        while _rows(env, later, k=UNDERSTAND):
            assert [j.kind for j in _all(env, env["worker"])] == [UNDERSTAND]
            tries += 1
    assert tries == 12 and _in_index(env, long_text.version) == 0
    assert _doc(env, "reglement.txt").status == "indexed"
    assert long_text.id in env["worker"].ingestion.index_gaps(_org(env))[0]  # « État de Ragoria » le dit
    env["worker"].purge_retention()  # passage quotidien
    _all(env, env["worker"])
    assert _in_index(env, long_text.version) == long_text.chunks
    env["worker"].purge_retention()
    assert _all(env, env["worker"]) == []


# ---------------------------------------------------------------- ce qui part chez l'IA de vision reste tracé


def test_une_page_envoyee_en_ligne_est_tracee_meme_si_la_lecture_s_arrete(env, monkeypatch):
    from urag_core.ocr import OnlineVisionEngine

    class Poor(Scanner):
        def recognize(self, image) -> OcrPage:
            return OcrPage(super().recognize(image).text, 0.2)

    sent = []

    def reader(png: bytes) -> str:
        sent.append(len(png))
        if len(sent) == 2:
            worker.stop()
        return "Écriture à la main relue par l'IA."

    scan(env["corpus"] / "manuscrit.pdf", 4, mark=140)
    st = env["state"]
    service = IngestionService(
        st.db, st.vectors, st.encoder, st.settings.tmp_dir, ocr=Poor(), vision_for=lambda conn, org: reader
    )
    worker = Worker(st.db, service)
    assert isinstance(OnlineVisionEngine(Poor(), reader).name, str)
    with st.db.org(_org(env)) as conn:
        conn.execute(
            text("""UPDATE sources SET config = config || '{"handwriting_online": true}'::jsonb WHERE id = :s"""),
            {"s": env["source"]},
        )
    traced = "SELECT coalesce(sum((details->>'pages_lues')::int), 0) AS n FROM audit_log WHERE action = :a"
    before = _rows(env, traced, a="ai.external_ocr")[0].n
    try:
        _ask_sync(env)
        _turn(env, worker)
        _turn(env, worker)
        assert len(sent) == 2 and _rows(env, traced, a="ai.external_ocr")[0].n - before == 2
        worker._stop = False
        _all(env, worker)
        assert len(sent) == 4 and _rows(env, traced, a="ai.external_ocr")[0].n - before == 4
        assert "pages lues par l'IA" in (_doc(env, "manuscrit.pdf").detail or "") or _doc(env, "manuscrit.pdf").detail
    finally:
        with st.db.org(_org(env)) as conn:
            conn.execute(text("UPDATE sources SET config = config - 'handwriting_online' WHERE id = :s"),
                         {"s": env["source"]})  # fmt: skip
