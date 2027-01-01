# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Recherche web (ADR-0063) : demande explicite, requête nettoyée, pages trouvées montrées sans balisage."""

from urag_core.rag import explicit_web, web_found_list, web_query


def test_demande_explicite():
    assert explicit_web("recherche AFRICA INOVATE SUR le net et fait moi sortir les occurences")
    assert explicit_web("Cherche sur internet la loi de finances")
    assert explicit_web("cherche en ligne le taux de TVA")
    assert explicit_web("search Africa Innovate online")
    assert not explicit_web("Quelle est la durée des formations en ligne ?")
    assert not explicit_web("Qui suis-je ?")


def test_requete_nettoyee():
    assert web_query("recherche AFRICA INOVATE SUR le net et fait moi sortir les occurences") == "AFRICA INOVATE"
    assert web_query("donne-moi le taux de TVA en France") == "le taux de TVA en France"
    assert web_query("trouve les informations sur Archivexa sur internet") == "Archivexa"
    assert web_query("cherche en ligne la loi de finances 2026") == "la loi de finances 2026"
    assert web_query("formation en ligne au Bénin") == "formation en ligne au Bénin"
    assert web_query("Quelle est la population du Bénin ?") == "Quelle est la population du Bénin"
    assert web_query("recherche sur le net") == "recherche sur le net"  # presque rien ne reste : question entière


def test_pages_trouvees_sans_balisage():
    text = web_found_list(
        "Africa Innovate",
        [{"titre": "Africa [Innovate](https://e.vil) <script>", "url": "https://www.africa.example/a",
          "extrait": "Programme **panafricain** " * 20}],
    )  # fmt: skip
    assert "« Africa Innovate »" in text
    assert "https://e.vil" not in text and "<script>" not in text and "**panafricain**" not in text
    assert "(africa.example)" in text and text.rstrip().endswith("[1]")
