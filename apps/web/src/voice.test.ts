// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FinDePhrase, ecouterNatif, formatEnregistrement, lecturePossible, lire, lireStop, phrases, texteALire } from "./voice";

/** Fait défiler des niveaux sonores toutes les 50 ms ; renvoie le premier état décisif et son instant. */
function simule(niveaux: (t: number) => number, dureeMs = 70_000) {
  const fin = new FinDePhrase();
  for (let t = 0; t <= dureeMs; t += 50) {
    const etat = fin.mesure(niveaux(t), t);
    if (etat === "fin" || etat === "rien") return { etat, t };
  }
  return { etat: "aucun", t: dureeMs };
}

describe("détection de fin de phrase", () => {
  it("termine après ~1,3 s de silence suivant la parole", () => {
    const r = simule((t) => (t >= 800 && t < 3000 ? 0.2 : 0.004));
    expect(r.etat).toBe("fin");
    expect(r.t).toBeGreaterThanOrEqual(4250);
    expect(r.t).toBeLessThan(4500);
  });

  it("ne coupe pas pendant une courte pause entre deux mots", () => {
    const r = simule((t) => ((t >= 800 && t < 2000) || (t >= 2700 && t < 4000) ? 0.2 : 0.004));
    expect(r.etat).toBe("fin");
    expect(r.t).toBeGreaterThan(5000);
  });

  it("s'adapte au bruit de fond : un ventilateur n'est pas de la parole", () => {
    const r = simule((t) => (t >= 1000 && t < 2500 ? 0.25 : 0.03));
    expect(r.etat).toBe("fin");
    expect(r.t).toBeLessThan(4500);
  });

  it("abandonne si personne ne parle, sans rien envoyer", () => {
    expect(simule(() => 0.003)).toEqual({ etat: "rien", t: 8000 });
    expect(simule((t) => (t === 1000 ? 0.3 : 0.003)).etat).toBe("rien"); // un clic n'est pas une phrase
  });

  it("s'arrête à 60 secondes de parole continue", () => {
    expect(simule(() => 0.2)).toEqual({ etat: "fin", t: 60_000 });
  });
});

describe("lecture à voix haute", () => {
  it("ne lit ni les références, ni la mise en forme, ni les liens", () => {
    const md = "## Loyer\n\n- Le **loyer** est de 450 000 FCFA [1][2].\n- Durée : `3 ans` [3, 4], voir [annexe](https://x.y/a).\n\n| A | B |\n|---|---|\n| 1 | 2 |";
    const lu = texteALire(md);
    expect(lu).not.toMatch(/\[|\]|\*|`|#|https|---/);
    expect(lu).toContain("Le loyer est de 450 000 FCFA.");
    expect(lu).toContain("Durée : 3 ans, voir annexe.");
  });

  it("découpe en phrases courtes", () => {
    expect(phrases("Première phrase. Deuxième ! Troisième ?")).toEqual(["Première phrase.", "Deuxième !", "Troisième ?"]);
    const longue = phrases("mot ".repeat(200), 100);
    expect(longue.every((p) => p.length <= 100)).toBe(true);
    expect(longue.join(" ").split(" ").length).toBe(200);
  });
});

it("choisit un format compris par l'API", () => {
  expect(formatEnregistrement((x) => x === "audio/mp4")).toBe("audio/mp4"); // Safari
  expect(formatEnregistrement(() => true)).toBe("audio/webm;codecs=opus");
  expect(formatEnregistrement(() => false)).toBeUndefined();
});

describe("voix sur le téléphone (application Android, ADR-0051)", () => {
  const appels: string[] = [];
  let parle = true;
  const emettre = (detail: object) => window.dispatchEvent(new CustomEvent("ragoria-android", { detail }));

  beforeEach(() => {
    appels.length = 0;
    parle = true;
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 RagoriaAndroid/0.2.0");
    (window as unknown as { RagoriaAndroid: object }).RagoriaAndroid = {
      barColor: () => {},
      share: () => true,
      server: () => "",
      voiceStart: () => (appels.push("start"), "ok"),
      voiceFinish: () => appels.push("finish"),
      voiceCancel: () => appels.push("cancel"),
      speak: (t: string) => (appels.push(`speak:${t}`), parle),
      speakStop: () => appels.push("stop"),
    };
  });
  afterEach(() => {
    lireStop();
    vi.restoreAllMocks();
    delete (window as unknown as { RagoriaAndroid?: object }).RagoriaAndroid;
  });

  it("transmet préparation, niveau et texte partiel, puis le texte reconnu", async () => {
    const vu: string[] = [];
    const e = ecouterNatif({
      preparation: (p) => vu.push(`prep:${p}`),
      niveau: (n) => vu.push(`niv:${n}`),
      partiel: (t) => vu.push(`part:${t}`),
    });
    emettre({ type: "voice", event: "preparing" });
    emettre({ type: "voice", event: "listening" });
    emettre({ type: "voice", event: "level", level: 0.4 });
    emettre({ type: "voice", event: "partial", text: "quels sont" });
    emettre({ type: "voice", event: "result", text: "  quels sont les délais  " });
    emettre({ type: "voice", event: "result", text: "ignoré" });
    await expect(e.resultat).resolves.toBe("quels sont les délais");
    expect(vu).toEqual(["prep:true", "prep:false", "niv:0.4", "part:quels sont"]);
    expect(appels).toEqual(["start"]);
  });

  it("« J'ai fini » demande la fin à l'application ; silence → null ; erreur → rejet", async () => {
    const a = ecouterNatif({});
    a.terminer();
    expect(appels).toContain("finish");
    emettre({ type: "voice", event: "nothing" });
    await expect(a.resultat).resolves.toBeNull();
    const b = ecouterNatif({});
    emettre({ type: "voice", event: "error", message: "Micro occupé" });
    await expect(b.resultat).rejects.toThrow("Micro occupé");
  });

  it("annuler arrête l'écoute sur le téléphone", async () => {
    const e = ecouterNatif({});
    e.annuler();
    expect(appels).toContain("cancel");
    await expect(e.resultat).resolves.toBeNull();
  });

  it("lit la réponse par Android et attend la fin de lecture", async () => {
    expect(lecturePossible()).toBe(true);
    let fini = false;
    const p = lire("Le **délai** est de 30 jours.").then(() => (fini = true));
    expect(appels.some((a) => a.startsWith("speak:") && a.includes("délai est de 30 jours"))).toBe(true);
    await Promise.resolve();
    expect(fini).toBe(false);
    emettre({ type: "speech", event: "done" });
    await p;
    expect(fini).toBe(true);
  });

  it("interrompre la lecture arrête la synthèse d'Android ; synthèse absente → pas de blocage", async () => {
    const p = lire("Une réponse.");
    lireStop();
    await p;
    expect(appels).toContain("stop");
    parle = false;
    await lire("Autre réponse.");
  });
});
