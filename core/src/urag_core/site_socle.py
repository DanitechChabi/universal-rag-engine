"""Socle des sites codés (ADR-0100) : mise en page et menu écrits une fois pour toutes, que l'IA personnalise.

Un modèle qui repart d'une feuille blanche oublie le téléphone, l'impression ou le contraste. Le socle porte ces
acquis sous des noms de classes connus du modèle ; celui-ci choisit les couleurs et le caractère, puis n'écrit que
ce qui est propre au sujet. Les couleurs sont en rgb(), déclarées une seule fois dans ``:root``.
"""

from __future__ import annotations

import re
from collections.abc import Container, Iterable

from .atelier import _COLOR, CodeFile, Defect, controls, has_code, rgb

SOCLE_CSS = """/* fichier : style.css */
:root {
  --fond: rgb(255, 255, 255);
  --voile: rgb(246, 246, 247);
  --texte: rgb(22, 23, 28);
  --discret: rgb(88, 90, 99);
  --trait: rgb(226, 227, 232);
  --accent: rgb(31, 78, 121);
  --sur-accent: rgb(255, 255, 255);
  --rayon: 14px;
  --largeur: 70rem;
  --titres: inherit;
}

*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
html { scroll-behavior: smooth; scroll-padding-top: 5rem; -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--fond);
  color: var(--texte);
  font: 1.0625rem/1.65 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  overflow-wrap: break-word;
}
h1, h2, h3 {
  margin: 0 0 0.6em;
  font-family: var(--titres);
  line-height: 1.15;
  letter-spacing: -0.02em;
  text-wrap: balance;
}
h1 { font-size: clamp(2.2rem, 1.4rem + 3.8vw, 4rem); }
h2 { font-size: clamp(1.6rem, 1.2rem + 1.7vw, 2.4rem); }
h3 { font-size: 1.15rem; letter-spacing: -0.01em; }
p { margin: 0 0 1em; max-width: 68ch; text-wrap: pretty; }
a { color: var(--accent); text-underline-offset: 0.2em; }
img, svg { max-width: 100%; height: auto; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; border-radius: 4px; }

main > section, .accroche, .pied, .entete {
  padding-inline: max(1.25rem, (100% - var(--largeur)) / 2);
}
main > section { padding-block: clamp(3rem, 7vw, 5.5rem); }
main > section:nth-of-type(odd):not(.accroche) { background: var(--voile); }
.evitement {
  position: absolute;
  left: -100vw;
  padding: 0.7rem 1.1rem;
  background: var(--accent);
  color: var(--sur-accent);
  z-index: 30;
}
.evitement:focus { left: 1rem; top: 1rem; }
.surtitre { margin-bottom: 1rem; color: var(--accent); font-size: 0.95rem; font-weight: 600; }
.chapeau, .intro { color: var(--discret); font-size: 1.15em; }

/* En-tête et menu */
.entete {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 1rem 2rem;
  min-height: 4.25rem;
  border-bottom: 1px solid var(--trait);
  background: color-mix(in srgb, var(--fond) 88%, transparent);
  backdrop-filter: blur(12px);
}
.marque {
  margin-right: auto;
  color: var(--texte);
  font-weight: 700;
  font-size: 1.1rem;
  letter-spacing: -0.01em;
  text-decoration: none;
}
.entete nav ul { display: flex; gap: 0.25rem; margin: 0; padding: 0; list-style: none; }
.entete nav a {
  display: block;
  padding: 0.5rem 0.8rem;
  border-radius: 999px;
  color: var(--discret);
  font-size: 0.95rem;
  font-weight: 500;
  text-decoration: none;
  transition: color 0.2s, background-color 0.2s;
}
.entete nav a:hover { color: var(--texte); background: var(--voile); }
.entete nav a[aria-current] {
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
}
.menu-bouton { display: none; }

/* Accroche */
.accroche {
  position: relative;
  isolation: isolate;
  padding-block: clamp(4rem, 12vw, 8rem) clamp(3rem, 8vw, 5rem);
  overflow: hidden;
}
.accroche::before {
  content: "";
  position: absolute;
  inset: 0;
  z-index: -1;
  background: radial-gradient(60rem 30rem at 85% -10%, var(--accent), transparent 70%);
  opacity: 0.16;
}
.accroche h1 { max-width: 18ch; }
.accroche .chapeau { max-width: 56ch; }
.accroche.centre { text-align: center; }
.accroche.centre > * { margin-inline: auto; }
.accroche.centre .actions { justify-content: center; }
.accroche.pleine { background: var(--accent); color: var(--sur-accent); }
.accroche.pleine::before {
  background: radial-gradient(50rem 28rem at 90% 0%, var(--sur-accent), transparent 70%);
  opacity: 0.12;
}
.accroche.pleine :is(.surtitre, .chapeau) { color: color-mix(in srgb, var(--sur-accent) 88%, var(--accent)); }
.accroche.pleine .bouton { background: var(--sur-accent); color: var(--accent); }
.accroche.pleine .bouton.clair { border-color: currentColor; background: none; color: var(--sur-accent); }
.actions { display: flex; flex-wrap: wrap; gap: 0.75rem; margin-top: 2rem; }
.bouton, main button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 3rem;
  padding: 0.6rem 1.5rem;
  border: 1px solid transparent;
  border-radius: 999px;
  background: var(--accent);
  color: var(--sur-accent);
  font: inherit;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}
.bouton:hover, main button:hover {
  transform: translateY(-1px);
  box-shadow: 0 8px 20px -10px var(--accent);
}
.bouton.clair, main button.clair {
  border-color: var(--trait);
  background: var(--fond);
  color: var(--texte);
}

/* Chiffres clés, cartes, étapes */
.chiffres {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 12.5rem), 1fr));
  gap: 2rem 1.5rem;
  margin: 0;
  padding: 0;
  list-style: none;
}
.chiffres > * {
  margin: 0;
  padding-top: 1rem;
  border-top: 2px solid var(--accent);
  color: var(--discret);
}
.chiffres strong {
  display: block;
  margin-bottom: 0.3rem;
  color: var(--texte);
  font-family: var(--titres);
  font-size: clamp(2rem, 1.5rem + 1.8vw, 3rem);
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}
@media (min-width: 760px) {
  .chiffres:has(> :nth-child(6):last-child) { grid-template-columns: repeat(3, 1fr); }
}
@media (max-width: 520px) {
  .chiffres { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.5rem 1.25rem; }
}
.cartes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 18.5rem), 1fr));
  gap: 1.25rem;
  margin: 0;
  padding: 0;
  list-style: none;
}
.carte {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  margin: 0;
  padding: 1.5rem;
  border: 1px solid var(--trait);
  border-radius: var(--rayon);
  background: var(--fond);
  transition: border-color 0.2s, transform 0.2s;
}
.carte:hover {
  border-color: color-mix(in srgb, var(--accent) 45%, var(--trait));
  transform: translateY(-2px);
}
.carte > * { margin: 0; }
.etiquette {
  display: inline-block;
  width: fit-content;
  padding: 0.2rem 0.7rem;
  border-radius: 999px;
  background: color-mix(in srgb, var(--accent) 11%, transparent);
  color: var(--accent);
  font-size: 0.85rem;
  font-weight: 600;
}
.prix {
  margin-top: auto;
  padding-top: 0.6rem;
  font-size: 1.25rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.etapes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  gap: 1.5rem;
  margin: 0;
  padding: 0;
  list-style: none;
  counter-reset: etape;
}
.etapes > li { counter-increment: etape; }
.etapes > li::before {
  content: counter(etape);
  display: grid;
  place-items: center;
  width: 2.4rem;
  height: 2.4rem;
  margin-bottom: 0.9rem;
  border-radius: 50%;
  background: var(--accent);
  color: var(--sur-accent);
  font-weight: 700;
}
.deux {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr));
  gap: clamp(1.5rem, 4vw, 3.5rem);
  align-items: start;
}
.encadre {
  margin-top: 1.75rem;
  padding: 1.1rem 1.35rem;
  border-left: 3px solid var(--accent);
  border-radius: 0 var(--rayon) var(--rayon) 0;
  background: color-mix(in srgb, var(--accent) 6%, var(--fond));
}
.encadre > :last-child { margin-bottom: 0; }

/* Tableaux : ils défilent dans leur cadre */
.tableau {
  overflow-x: auto;
  border: 1px solid var(--trait);
  border-radius: var(--rayon);
  background: var(--fond);
}
table { width: 100%; border-collapse: collapse; font-size: 0.98rem; }
caption { padding: 1rem 1.1rem 0; color: var(--discret); text-align: left; }
th, td {
  padding: 0.85rem 1.1rem;
  border-bottom: 1px solid var(--trait);
  text-align: left;
  vertical-align: top;
}
thead th { color: var(--discret); font-size: 0.88rem; font-weight: 600; white-space: nowrap; }
tbody tr:last-child > * { border-bottom: 0; }
tbody tr:hover { background: var(--voile); }

/* Questions fréquentes */
details { border-bottom: 1px solid var(--trait); }
summary {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.1rem 0;
  font-weight: 600;
  cursor: pointer;
  list-style: none;
}
summary::-webkit-details-marker { display: none; }
summary::after {
  content: "";
  flex: none;
  width: 0.6rem;
  height: 0.6rem;
  margin: 0.4rem 0.3rem 0 0;
  border: solid var(--accent);
  border-width: 0 2px 2px 0;
  transform: rotate(45deg);
  transition: transform 0.2s;
}
details[open] > summary::after { transform: rotate(-135deg); }
details > :not(summary) { color: var(--discret); }

/* Filtres et formulaires */
.outils { display: flex; flex-wrap: wrap; align-items: end; gap: 1rem; margin-bottom: 1.5rem; }
.compte { margin: 0 0 0.7rem; color: var(--discret); font-size: 0.95rem; }
label { display: block; margin-bottom: 0.35rem; font-size: 0.95rem; font-weight: 600; }
input, select, textarea {
  width: 100%;
  min-height: 3rem;
  padding: 0.6rem 0.9rem;
  border: 1px solid color-mix(in srgb, var(--discret) 45%, var(--fond));
  border-radius: calc(var(--rayon) * 0.7);
  background: var(--fond);
  color: var(--texte);
  font: inherit;
}
input[type="checkbox"], input[type="radio"] {
  width: 1.15rem;
  min-height: 1.15rem;
  accent-color: var(--accent);
}
.outils > * { flex: 0 1 17rem; }
.formulaire {
  display: grid;
  gap: 1.1rem;
  max-width: 34rem;
  padding: clamp(1.25rem, 4vw, 2rem);
  border: 1px solid var(--trait);
  border-radius: var(--rayon);
  background: var(--fond);
}
.formulaire > * { margin: 0; }
@media (min-width: 900px) {
  /* Un titre et un formulaire seuls : côte à côte, sans moitié vide. */
  main > section:has(> h2 + .formulaire:last-child) {
    display: grid;
    grid-template-columns: 1fr minmax(0, 36rem);
    align-items: start;
    gap: 3rem;
  }
}
.resultat {
  display: block;
  min-height: 3.5rem;
  padding: 1rem 1.2rem;
  border-radius: calc(var(--rayon) * 0.7);
  background: color-mix(in srgb, var(--accent) 8%, var(--fond));
  font-size: 1.2rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.resultat:empty { display: none; }
.erreur { color: rgb(168, 32, 32); font-weight: 600; }

.pied {
  padding-block: 2.5rem;
  border-top: 1px solid var(--trait);
  color: var(--discret);
  font-size: 0.95rem;
}
address { font-style: normal; }

@media (max-width: 760px) {
  .menu-bouton {
    display: grid;
    place-items: center;
    width: 2.9rem;
    height: 2.9rem;
    margin-right: -0.6rem;
    border: 0;
    border-radius: 50%;
    background: none;
    color: var(--texte);
    font-size: 0;
    cursor: pointer;
  }
  .menu-bouton::before {
    content: "";
    width: 1.25rem;
    height: 0.55rem;
    border: solid currentColor;
    border-width: 2px 0;
    transition: height 0.2s;
  }
  .menu-bouton[aria-expanded="true"]::before { height: 0; border-bottom-width: 0; }
  .menu-pret nav {
    position: absolute;
    inset: 100% 0 auto;
    max-height: calc(100vh - 4.25rem);
    padding: 0.75rem 1.25rem 1.25rem;
    border-bottom: 1px solid var(--trait);
    background: var(--fond);
    overflow-y: auto;
  }
  .menu-pret nav:not(.ouvert) { display: none; }
  .entete nav ul { flex-direction: column; }
  .entete nav a { padding: 0.8rem; font-size: 1.05rem; }
  .entete:not(.menu-pret) { flex-wrap: wrap; padding-block: 0.75rem; }
  .actions > * { flex: 1 1 12rem; }
}
@media (prefers-reduced-motion: no-preference) {
  @supports (animation-timeline: view()) {
    main > section > * {
      animation: parait linear both;
      animation-timeline: view();
      animation-range: entry 0% entry 32%;
    }
    @keyframes parait { from { opacity: 0; transform: translateY(1.2rem); } }
  }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  *, *::before, *::after { transition: none !important; }
}
@media print {
  .entete nav, .menu-bouton, .actions, .outils, .formulaire { display: none; }
  .entete { position: static; }
  main > section { padding-block: 1rem; break-inside: avoid; background: none !important; }
}"""

SOCLE_JS = """// fichier : script.js

// Menu : replié sur téléphone, fermé par Échap ou par un choix.
{
  const entete = document.querySelector(".entete");
  const bouton = entete?.querySelector(".menu-bouton");
  const menu = entete?.querySelector("nav");
  if (bouton && menu) {
    const ouvrir = (oui) => {
      menu.classList.toggle("ouvert", oui);
      bouton.setAttribute("aria-expanded", String(oui));
    };
    entete.classList.add("menu-pret");
    bouton.addEventListener("click", () => ouvrir(!menu.classList.contains("ouvert")));
    menu.addEventListener("click", (e) => e.target.closest("a") && ouvrir(false));
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !menu.classList.contains("ouvert")) return;
      ouvrir(false);
      bouton.focus();
    });
  }
  // La section lue est signalée dans le menu.
  const liens = new Map([...(menu?.querySelectorAll('a[href^="#"]') ?? [])].map((a) => [a.hash.slice(1), a]));
  const vues = new IntersectionObserver(
    (entrees) => {
      for (const { target, isIntersecting } of entrees) {
        if (!isIntersecting) continue;
        for (const [id, a] of liens) a.toggleAttribute("aria-current", id === target.id);
      }
    },
    { rootMargin: "-40% 0px -55%" },
  );
  for (const id of liens.keys()) {
    const section = id && document.getElementById(id);
    if (section) vues.observe(section);
  }
}"""

# Ce que le modèle connaît du socle quand il écrit la page, puis le style.
VOCABULARY = """Classes déjà mises en forme, à employer telles quelles :
- header.entete > a.marque (nom), button.menu-bouton (type="button", aria-expanded="false", aria-controls="menu", \
aria-label="Menu", sans texte), nav#menu > ul > li > a href="#section" (quatre à six liens courts)
- a.evitement (lien d'évitement, juste après <body>)
- main > section.accroche (ou "accroche centre", ou "accroche pleine" sur fond de couleur) : p.surtitre, h1, \
p.chapeau, div.actions > a.bouton et a.bouton.clair
- main > section id="…" : h2, puis p.intro si utile
- ul.chiffres > li : <strong>valeur courte</strong> puis son libellé (jamais une phrase dans strong)
- div.cartes > article.carte : span.etiquette (durée ou catégorie, jamais le titre répété), h3, p, p.prix
- ol.etapes > li : h3 et p (le numéro s'affiche tout seul)
- div.tableau > table ; details > summary puis p ; div.encadre (point important)
- div.deux : deux colonnes, par exemple un formulaire et, à côté, les règles qu'il applique
- div.outils > div > label et champ (filtre, recherche), p.compte (nombre de résultats)
- form.formulaire > div > label et champ, output.resultat
- footer.pied"""

# Le socle règle ses propres classes ; le modèle choisit la palette et écrit les blocs propres à la page. Un fond de
# couleur passe par « accroche pleine », dont les textes et les boutons s'accordent.
_KNOWN = set(re.findall(r"\.([a-z][\w-]*)", re.sub(r"\{[^{}]*\}", " ", SOCLE_CSS))) | {"ouvert", "menu-pret"}
_COLORS = ("--fond", "--voile", "--texte", "--discret", "--trait", "--accent", "--sur-accent")
_BLOCK = re.compile(r"([^{};]+)\{((?:[^{}]|\{[^{}]*\})*)\}")
_ROOT = re.compile(r":root\s*\{([^{}]*)\}")
_VAR = re.compile(r"(--[\w-]+)\s*:\s*([^;{}]+);?")
_MIN_CONTRAST = 4.5


def _light(c: tuple[int, int, int]) -> float:
    r, g, b = (v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    hi, lo = sorted((_light(a), _light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _readable(color: tuple[int, int, int], on: tuple[int, int, int]) -> tuple[int, int, int]:
    """La même teinte, foncée ou éclaircie pas à pas jusqu'à se lire sur ce fond."""
    end = 0 if _light(on) > 0.18 else 255
    for step in range(21):
        c = tuple(round(v + (end - v) * step / 20) for v in color)
        if contrast(c, on) >= _MIN_CONTRAST:
            return c
    return (end, end, end)


def in_rgb(css: str) -> str:
    """Couleurs « #hex » d'une feuille de style écrites en rgb() : elles se lisent et se changent de la même façon."""

    def plain(m: re.Match[str]) -> str:
        raw = m.group(0)
        c = rgb(raw)
        if not raw.startswith("#") or c is None:
            return raw
        digits = raw[1:]
        alpha = digits[6:] if len(digits) == 8 else digits[3] * 2 if len(digits) == 4 else ""
        said = ", ".join(map(str, c))
        return f"rgb({said})" if not alpha or alpha.lower() == "ff" else f"rgba({said}, {int(alpha, 16) / 255:.2g})"

    return _COLOR.sub(plain, css)


def _character(css: str) -> str:
    """Règles du modèle, sans celles qui déferaient la mise en page du socle."""

    def kept(m: re.Match[str]) -> str:
        head, body = m.group(1), m.group(2)
        selector = re.sub(r"/\*[\s\S]*?\*/", "", head).strip()
        if selector.startswith("@"):
            if not re.match(r"@(?:media|supports|container)\b", selector):
                return m.group(0) if selector.startswith("@keyframes") else ""
            inner = _BLOCK.sub(kept, body)
            return f"{head}{{{inner}}}" if inner.strip() else ""
        own = any(c not in _KNOWN for c in re.findall(r"\.([A-Za-z_][\w-]*)", selector))
        return m.group(0) if own else ""

    out = _BLOCK.sub(kept, re.sub(r"@import[^;]*;", "", css))
    # Un commentaire qui n'annonce plus aucune règle est retiré.
    return re.sub(r"/\*(?:(?!\*/)[\s\S])*\*/\s*(?=/\*|$)", "", out)


def dress(custom: str) -> str:
    """Socle personnalisé : couleurs et caractère choisis par le modèle, réglés pour rester lisibles, puis ses
    propres règles. Sans personnalisation, le socle suffit à une page nette."""
    custom = re.sub(r"^\s*/\*\s*fichier\s*:[^*]*\*/\s*", "", in_rgb(custom), count=1, flags=re.I)
    # « rgba(var(--accent), 0.1) » n'est pas du CSS valide : la règle entière serait ignorée.
    custom = re.sub(
        r"rgba?\(\s*(var\(--[\w-]+\))\s*[,/]\s*(0?\.\d+|\d{1,3}%)\s*\)",
        lambda m: (
            f"color-mix(in srgb, {m[1]} {m[2] if m[2].endswith('%') else f'{float(m[2]) * 100:g}%'}, transparent)"
        ),
        custom,
    )
    chosen = {name: value.strip() for body in _ROOT.findall(custom) for name, value in _VAR.findall(body)}
    # Le premier :root rejoint celui du socle ; un :root dans une règle (@media…) garde sa place.
    first = _ROOT.search(custom)
    if first and custom.count("{", 0, first.start()) == custom.count("}", 0, first.start()):
        custom = custom[: first.start()] + custom[first.end() :]
        chosen = {name: value.strip() for name, value in _VAR.findall(first.group(1))}
    elif first:
        chosen = {}
    base = dict(_VAR.findall(_ROOT.search(SOCLE_CSS).group(1)))
    # Une couleur du socle est une vraie couleur : « color-mix(…) » ou « var(…) » échapperait au contrôle de lecture.
    values = _legible(base | {n: v for n, v in chosen.items() if n not in _COLORS or (_COLOR.fullmatch(v) and rgb(v))})
    root = ":root {\n" + "\n".join(f"  {n}: {v};" for n, v in values.items()) + "\n}"
    out = _ROOT.sub(lambda _: root, SOCLE_CSS, count=1)
    custom = re.sub(r"\n{3,}", "\n\n", _character(custom)).strip()
    return f"{out}\n\n/* Propre à ce site */\n{custom}" if custom else out


def _legible(values: dict[str, str], keep: Container[tuple[int, int, int]] = ()) -> dict[str, str]:
    """Variables dont chaque texte se lit sur son fond. ``keep`` : couleurs que la personne a écrites elle-même."""
    values = dict(values)
    colors = {n: rgb(v) for n, v in values.items() if _COLOR.fullmatch(v)}
    if contrast(colors["--voile"], colors["--fond"]) > 1.35:  # trop marqué : les textes posés dessus se liraient mal
        end = 0 if _light(colors["--fond"]) > 0.18 else 255
        colors["--voile"] = tuple(round(v + (end - v) * 0.04) for v in colors["--fond"])
        values["--voile"] = f"rgb({', '.join(map(str, colors['--voile']))})"
    ground = min((colors["--fond"], colors["--voile"]), key=lambda c: contrast(c, colors["--texte"]))
    for name in ("--texte", "--discret", "--accent"):
        c = colors.get(name)
        if c and c not in keep and contrast(c, ground) < _MIN_CONTRAST:
            colors[name] = _readable(c, ground)
            values[name] = f"rgb({', '.join(map(str, colors[name]))})"
    accent = colors.get("--accent")
    if accent and contrast(colors.get("--sur-accent") or ground, accent) < _MIN_CONTRAST:
        best = max(((255, 255, 255), (20, 20, 24)), key=lambda c: contrast(c, accent))
        values["--sur-accent"] = f"rgb({', '.join(map(str, best))})"
    return values


def repaint(css: str, asked: str = "") -> str:
    """Feuille d'un site dont la palette vient d'être modifiée : ses textes restent lisibles. Une couleur écrite
    dans la demande est gardée telle quelle ; seul le texte posé dessus s'y adapte."""
    first = _ROOT.search(css)
    values = {n: v.strip() for n, v in _VAR.findall(first.group(1))} if first else {}
    if not {"--fond", "--voile", "--texte", "--accent"} <= {n for n, v in values.items() if _COLOR.fullmatch(v)}:
        return css
    kept = {c for m in _COLOR.finditer(asked) if (c := rgb(m.group(0)))}
    body = first.group(1)
    for name, value in _legible(values, kept).items():
        if value != values[name]:
            body = re.sub(rf"({re.escape(name)}\s*:\s*)[^;{{}}]+", lambda m, v=value: m.group(1) + v, body, count=1)
    return css[: first.start(1)] + body + css[first.end(1) :]


def enliven(custom: str) -> str:
    """Script du site : le menu du socle, puis les interactions écrites pour cette page."""
    custom = re.sub(r"^\s*//\s*fichier\s*:[^\n]*\n", "", custom, count=1, flags=re.I).strip()
    return f"{SOCLE_JS}\n\n{custom}" if custom else SOCLE_JS


def asleep(files: Iterable[CodeFile]) -> list[Defect]:
    """Page dont le filtre ou le calcul attend toujours son script : elle s'affiche, mais ne réagit pas."""
    files = list(files)
    page = next((f for f in files if f.name.lower().endswith((".html", ".htm"))), None)
    script = next((f for f in files if f.name.lower() == "script.js"), None)
    menu = SOCLE_JS.split("\n", 2)[-1].strip()
    if page is None or script is None or menu not in script.text or has_code(script.text.split(menu, 1)[1]):
        return []
    # Un formulaire envoyé ailleurs et un script écrit dans la page se passent de script.js.
    if not controls(page.text) or re.search(r"<form\b[^>]*\baction=|\son\w+=|<script>", page.text, re.I):
        return []
    return [
        Defect(script.name, f"le filtre ou le calcul de {page.name} n'est pas encore écrit : la page n'y réagit pas")
    ]
