# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur de boîte mail : contrat commun et comportements propres, contre un faux serveur IMAP."""

from __future__ import annotations

import imaplib
import re

import pytest
import urag_connector_imap as imap
from fake_imap import FakeImap
from urag_connector_imap import ImapConnector, candidates, provider_for
from urag_connector_imap.protocol import (
    alternatives,
    decode_folder,
    html_text,
    parse_fetch,
    walk,
    without_quote,
)
from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    ExternalPrincipalRef,
    NotFoundError,
    TransientError,
    UnsupportedError,
    net,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness

PDF = b"%PDF-1.4 facture " + b"x" * 500


@pytest.fixture
def fake(monkeypatch):
    f = FakeImap().start()
    f.hosts = []

    def connect(host, port, public_only):
        f.hosts.append(host)
        return imaplib.IMAP4("127.0.0.1", f.port, 10)

    monkeypatch.setattr(imap, "CONNECT", connect)
    imap._pool.clear()
    yield f
    imap._pool.clear()
    f.stop()


def connector(f: FakeImap, **config) -> ImapConnector:
    base = {"address": f.login, "host": "imap.exemple.test", "mode": "personal"}
    return ImapConnector({**base, **config}, {"password": f.password})


def texts(c: ImapConnector, tmp_path) -> dict[str, str]:
    """Titre → texte de chaque conversation, relue par un connecteur neuf comme le fait l'indexation."""
    out = {}
    with c:
        docs = [d for d in c.list_documents() if d.ref.external_id.startswith("c:")]
    for i, d in enumerate(docs):
        fresh = ImapConnector(c.config, c.secrets)
        with fresh:
            out[d.title] = fresh.fetch_content(d.ref, tmp_path / str(i)).path.read_text("utf-8")
    return out


class ImapHarness(Harness):
    """« Modifier » un courriel n'existe pas : c'est une réponse qui fait évoluer la conversation."""

    def __init__(self, f: FakeImap) -> None:
        self.f = f
        self.ids: dict[str, str] = {}
        self.uids: dict[str, list[int]] = {}
        for n in "abc":
            self.add(n, f"Document {n.upper()}, version 1.")

    def connector(self):
        return connector(self.f)

    def external_id(self, name: str) -> str:
        return f"c:{imap.digest(self.ids.get(name, '<absent>').strip('<>'))[:32]}"

    def modify(self, name: str, text: str) -> None:
        _, uid = self.f.message("Koffi <koffi@x.test>", f"Re: {name}", text, reply_to=self.ids[name], days_ago=0.5)
        self.uids[name].append(uid)

    def delete(self, name: str) -> None:
        for uid in self.uids[name]:
            self.f.delete(uid)

    def add(self, name: str, text: str) -> None:
        mid, uid = self.f.message("Koffi <koffi@x.test>", name, text)
        self.ids[name], self.uids[name] = mid, [uid]


class TestConformiteImap(ConformanceSuite):
    @pytest.fixture
    def harness(self, fake):
        return ImapHarness(fake)


# ------------------------------------------------------------------ conversations


def test_une_conversation_est_un_document(fake, tmp_path):
    fake.folder("Envoy&AOk-s", "\\Sent")
    a, _ = fake.message("Marie Dossou <marie@garage.test>", "Devis de réparation",
                        "Bonjour,\nLa réparation coûte 85 000 FCFA.", days_ago=3)  # fmt: skip
    b, _ = fake.message(
        "Ama <ama@exemple.test>", "Re: Devis de réparation",
        "Pouvez-vous faire 80 000 ?\n\nLe lun. 3 mars 2026 à 10:12, Marie Dossou <marie@garage.test> a écrit :\n"
        "> La réparation coûte 85 000 FCFA.", to="marie@garage.test", reply_to=a, days_ago=2, folder="Envoy&AOk-s",
    )  # fmt: skip
    fake.message("Marie Dossou <marie@garage.test>", "RE: Re: Devis de réparation", "D'accord pour 80 000.",
                 reply_to=b, days_ago=1)  # fmt: skip
    found = texts(connector(fake), tmp_path)
    assert list(found) == ["Devis de réparation"]
    text = found["Devis de réparation"]
    assert text.count("85 000 FCFA") == 1, "le texte recopié sous la réponse est retiré"
    assert text.index("85 000") < text.index("Pouvez-vous") < text.index("D'accord pour 80 000")
    assert "## Vous, le " in text and "## Marie Dossou, le " in text
    assert "reçu de Marie Dossou" in text and "vous n'avez pas encore répondu" in text


def test_la_citation_est_gardee_si_le_message_cite_est_absent(fake, tmp_path):
    fake.message("Paul <paul@x.test>", "Re: Loyer", "Oui.\n\nOn Mon, 2 Mar 2026, Ama wrote:\n> Le loyer est-il payé ?",
                 reply_to="<perdu@x.test>")  # fmt: skip
    assert "Le loyer est-il payé ?" in texts(connector(fake), tmp_path)["Loyer"]


def test_dernier_mot_de_la_personne(fake, tmp_path):
    fake.message("Ama <ama@exemple.test>", "Candidature", "Voici mon CV.", to="rh@x.test")
    text = texts(connector(fake), tmp_path)["Candidature"]
    assert "Dernier message : envoyé par Vous" in text and "pas encore répondu" not in text


def test_identifiant_stable_quand_l_echange_vieillit(fake):
    a, uid = fake.message("Paul <paul@x.test>", "Bail", "Début", days_ago=20)
    fake.message("Paul <paul@x.test>", "Re: Bail", "Suite", reply_to=a, days_ago=2)
    with connector(fake) as c:
        before = [d.ref.external_id for d in c.list_documents()]
    fake.delete(uid)
    with connector(fake) as c:
        assert [d.ref.external_id for d in c.list_documents()] == before


# ------------------------------------------------------------------ pièces jointes


def test_pieces_jointes_et_logos(fake, tmp_path):
    fake.message(
        "SBEE <facture@sbee.test>", "Votre facture", "Ci-joint votre facture.", days_ago=2,
        files=[("Facture d’électricité été.pdf", "application/pdf", PDF), ("photo.jpg", "image/jpeg", b"J" * 60_000),
               ("pub.exe", "application/octet-stream", b"MZ")],
        inline=[("logo.png", "image/png", b"P" * 90_000)],
    )  # fmt: skip
    c = connector(fake)
    with c:
        docs = {d.filename: d for d in c.list_documents()}
        assert set(docs) == {"Votre facture.md", "Facture d’électricité été.pdf", "photo.jpg"}
        d = docs["Facture d’électricité été.pdf"]
        assert re.match(r"Facture d’électricité été — de SBEE, \d+(er)? \w+ \d{4}", d.title)
        assert d.location == "Courriels › Votre facture" and d.extension == "pdf"
    with connector(fake) as fresh:
        got = fresh.fetch_content(d.ref, tmp_path)
        assert got.path.read_bytes() == PDF and got.path.suffix == ".pdf"
    with connector(fake, attachments=False) as c:
        assert [d.extension for d in c.list_documents()] == ["md"]


def test_meme_piece_renvoyee_une_seule_fois(fake):
    a, _ = fake.message("P <p@x.test>", "Contrat", "v1", files=[("contrat.pdf", "application/pdf", PDF)], days_ago=2)
    fake.message(
        "P <p@x.test>", "Re: Contrat", "le revoici", reply_to=a, files=[("contrat.pdf", "application/pdf", PDF)]
    )
    with connector(fake) as c:
        assert sum(d.extension == "pdf" for d in c.list_documents()) == 1


# ------------------------------------------------------------------ contenu


def test_html_lu_quand_le_texte_est_vide_de_sens(fake, tmp_path):
    rich = "<html><head><style>p{color:red}</style></head><body><p>Votre colis arrive <b>jeudi</b>.</p>" + (
        "<p>Point relais de Cadjehoun, retrait jusqu&#39;au 12 mars.</p>" * 5
    )
    fake.message("Colis <c@x.test>", "Livraison", "Version HTML requise.", html=rich + "</body></html>")
    text = texts(connector(fake), tmp_path)["Livraison"]
    assert "Votre colis arrive jeudi." in text and "jusqu'au 12 mars" in text
    assert "color:red" not in text and "Version HTML requise" not in text


def test_un_courriel_ne_cree_pas_de_titres(fake, tmp_path):
    fake.message("X <x@x.test>", "Notes", "# Important\ntexte")
    assert "\\# Important" in texts(connector(fake), tmp_path)["Notes"]


def test_publicites_ecartees_sauf_demande(fake):
    bulk = {"List-Unsubscribe": "<https://x.test/stop>"}
    fake.message("Boutique <news@x.test>", "Soldes", "-50 %", headers=bulk)
    fake.message("Opérateur <f@x.test>", "Facture mobile", "Ci-joint", headers=bulk,
                 files=[("facture.pdf", "application/pdf", PDF)])  # fmt: skip
    with connector(fake) as c:
        assert {d.title.split(" — ")[0] for d in c.list_documents()} == {"Facture mobile", "facture"}
        assert c.scan_report()["publicites_ecartees"] == 1
    with connector(fake, newsletters=True) as c:
        assert "Soldes" in {d.title for d in c.list_documents()}


def test_dossiers_lus_et_dossiers_ignores(fake):
    for name, flags in [("Spam", "\\Junk"), ("Corbeille", "\\HasNoChildren"), ("Brouillons", "\\Drafts"),
                        ("[Racine]", "\\Noselect"), ("Travail", "\\HasNoChildren")]:  # fmt: skip
        fake.folder(name, flags)
        if name != "[Racine]":
            fake.message("X <x@x.test>", f"dans {name}", "t", folder=name)
    fake.message("X <x@x.test>", "dans INBOX", "t")
    with connector(fake) as c:
        assert {d.title for d in c.list_documents()} == {"dans INBOX", "dans Travail"}
    with connector(fake, folders=["Travail"]) as c:
        assert {d.title for d in c.list_documents()} == {"dans Travail"}


def test_gmail_tous_les_messages_une_seule_fois(fake):
    fake.folder("[Gmail]/Tous les messages", "\\All")
    mid = "<meme@x.test>"
    fake.message("X <x@x.test>", "Doublon", "t", message_id=mid)
    fake.message("X <x@x.test>", "Doublon", "t", message_id=mid, folder="[Gmail]/Tous les messages")
    with connector(fake) as c:
        assert [d.title for d in c.list_documents()] == ["Doublon"]
        assert c.scan().folders == ["[Gmail]/Tous les messages"]


def test_periode_lue(fake):
    fake.message("X <x@x.test>", "Ancien", "t", days_ago=400)
    fake.message("X <x@x.test>", "Récent", "t", days_ago=10)
    with connector(fake) as c:
        assert [d.title for d in c.list_documents()] == ["Récent"]


def test_dossier_recree_les_numeros_ne_sont_pas_reutilises(fake, tmp_path):
    fake.message("X <x@x.test>", "Secret", "contenu A")
    with connector(fake) as c:
        ref = next(c.list_documents()).ref
    fake.boxes["INBOX"].validity += 1
    imap._pool.clear()
    with connector(fake) as c, pytest.raises(NotFoundError):
        c.fetch_content(ref, tmp_path)


# ------------------------------------------------------------------ connexion


def test_lecture_seule_et_connexion_reutilisee(fake, tmp_path):
    for i in range(5):
        fake.message("X <x@x.test>", f"Sujet {i}", "t")
    texts(connector(fake), tmp_path)
    assert fake.logins == 1, "une seule connexion pour la liste et cinq lectures"
    names = {c.split(" ")[0] for c in fake.commands}
    assert names <= {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID", "NOOP", "LOGOUT"}


def test_mot_de_passe_refuse_explique(fake):
    c = ImapConnector({"address": "ama@gmail.com", "mode": "personal"}, {"password": "mauvais"})
    with pytest.raises(AuthenticationError, match="mot de passe d'application"):
        c.open()
    assert fake.hosts == ["imap.gmail.com"]
    c = ImapConnector({"address": "ama@exemple.test", "host": "imap.exemple.test"}, {"password": "secret-mauvais"})
    report = c.test_connection()
    assert not report.ok and "secret-mauvais" not in report.message


def test_code_google_colle_avec_ses_espaces(fake):
    fake.login, fake.password = "ama@gmail.com", "abcdefghijklmnop"
    c = ImapConnector({"address": "ama@gmail.com", "mode": "personal"}, {"password": "abcd efgh ijkl mnop"})
    assert c.test_connection().ok


def test_serveur_devine_puis_demande(fake, monkeypatch):
    def connect(host, port, public_only):
        fake.hosts.append(host)
        if host.startswith("imap."):
            raise TransientError("introuvable")
        return imaplib.IMAP4("127.0.0.1", fake.port, 10)

    monkeypatch.setattr(imap, "CONNECT", connect)
    c = ImapConnector({"address": fake.login, "mode": "personal"}, {"password": fake.password})
    assert c.test_connection().ok and fake.hosts == ["imap.exemple.test", "mail.exemple.test"]
    assert c.host == "mail.exemple.test"

    def none(host, port, public_only):
        raise TransientError("introuvable")

    monkeypatch.setattr(imap, "CONNECT", none)
    imap._pool.clear()
    c = ImapConnector({"address": fake.login, "mode": "personal"}, {"password": fake.password})
    assert "indiquez-le" in c.test_connection().message


def test_configurations_refusees():
    for bad in ({}, {"address": "pas une adresse"}, {"address": "a@b.test", "host": "http://x"},
                {"address": "a@b.test", "port": 143}, {"address": "a@b.test", "mode": "autre"}):  # fmt: skip
        with pytest.raises(UnsupportedError):
            ImapConnector(bad)
    with pytest.raises(UnsupportedError, match="Microsoft n'accepte plus"):
        ImapConnector({"address": "quelquun@hotmail.fr"})


def test_adresse_interne_refusee(monkeypatch):
    monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 993))])
    with pytest.raises(AccessDeniedError, match="interne"):
        imap._socket("imap.interne.test", 993, True)
    for address in ("127.0.0.1", "169.254.169.254", "::1", "::ffff:10.0.0.1", "fd00::1", "0.0.0.0"):  # noqa: S104
        monkeypatch.setattr(net, "RESOLVE", lambda *a, _x=address, **k: [(2, 1, 6, "", (_x, 993))])
        with pytest.raises(AccessDeniedError):
            net.resolve("imap.exemple.test", 993, public_only=True)
    monkeypatch.setattr(
        net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 993)), (2, 1, 6, "", ("10.0.0.1", 993))]
    )
    with pytest.raises(AccessDeniedError):  # une seule adresse interne suffit à refuser
        net.resolve("imap.exemple.test", 993, public_only=True)


def test_fournisseurs():
    assert provider_for("a@yahoo.fr").host == "imap.mail.yahoo.com"
    assert provider_for("a@yahoo.attaquant.test") is None
    assert candidates("a@gmail.com") == ["imap.gmail.com"] and candidates("a@live.fr") == []
    assert candidates("a@garage.bj") == ["imap.garage.bj", "mail.garage.bj"]


# ------------------------------------------------------------------ droits


def test_droits_personnel_et_partage(fake):
    fake.message("X <x@x.test>", "S", "t")
    with connector(fake) as c:
        refs = [d.ref for d in c.list_documents()]
        assert c.get_access(refs)[0].entries[0].principal == ExternalPrincipalRef("user", fake.login)
        assert c.list_principals().principals == (ExternalPrincipalRef("user", fake.login),)
    with connector(fake, mode="shared") as c:
        assert c.get_access(refs)[0].entries[0].principal == "space"
        assert c.list_principals().principals == ()


# ------------------------------------------------------------------ protocole


def test_structure_et_litteraux():
    data = [
        (b'1 (UID 5 BODYSTRUCTURE (("text" "plain" ("charset" "utf-8") NIL NIL "7bit" 3 1)("application" "pdf" '
         b'("name" {9}', b"a (b).pdf"),
        b') NIL NIL "base64" 900 NIL ("attachment" ("filename*0*" "utf-8\'\'%C3%A9" "filename*1" "t.pdf"))) "mixed"))',
        (b"2 (UID 6 BODY[1.2] {4}", b"a)\r\n"), b")",
    ]  # fmt: skip
    one, two = parse_fetch(data)
    parts = walk(one["BODYSTRUCTURE"])
    assert [(p.number, p.type) for p in parts] == [("1", "text/plain"), ("2", "application/pdf")]
    assert parts[1].filename == "ét.pdf" and parts[1].size == 900
    assert two["BODY[1.2]"] == b"a)\r\n" and two["UID"] == b"6"


def test_numerotation_imbriquee():
    text = [b"text", b"plain", None, None, None, b"7bit", b"5", b"1"]
    html = [b"text", b"html", None, None, None, b"7bit", b"5", b"1"]
    pdf = [b"application", b"pdf", [b"name", b"f.pdf"], None, None, b"base64", b"9"]
    body = [[text, html, b"alternative"], pdf, b"mixed", [b"boundary", b"x"]]
    assert [p.number for p in walk(body)] == ["1.1", "1.2", "2"]
    ((plain, rich),) = alternatives(body)
    assert (plain.number, rich.number) == ("1.1", "1.2")
    assert walk(text)[0].number == "1"


def test_petits_outils():
    assert decode_folder("Envoy&AOk-s &- archiv&AOk-s") == "Envoyés & archivés"
    assert html_text("<p>A&nbsp;B</p><script>x()</script><ul><li>un</li></ul>") == "A B\n\n- un"
    assert without_quote("> tout est cité") == "> tout est cité"
    assert without_quote("De : Paul, pour la suite") == "De : Paul, pour la suite"
    assert without_quote("Oui\n\nDe : Paul\nEnvoyé : lundi\nObjet : x\nancien") == "Oui"


def test_courriel_piege_ne_bloque_pas_la_boite():
    from urag_connector_imap.protocol import alternatives, walk

    leaf = [b"text", b"plain", None, None, None, b"7bit", b"3", b"1"]
    body = leaf
    for _ in range(3000):
        body = [body, b"mixed"]
    assert walk(body) == [] and alternatives(body) == []
    body = leaf
    for _ in range(20):
        body = [body, b"mixed"]
    assert len(walk(body)) == 1
