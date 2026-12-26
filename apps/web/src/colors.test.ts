// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { colorsIn, encodeChanges, palette, recolor } from "./colors";

const CSS = ":root { --accent: rgb(138, 98, 12); --fond: #fff; }\n.a { color: var(--accent); border: 1px solid rgba(138, 98, 12, .4); }\n#abc-def { top: 0 }";

describe("couleurs d'un code (ADR-0100)", () => {
  it("trouve les couleurs telles qu'elles sont écrites", () => {
    expect(colorsIn(CSS).map((c) => [c.raw, c.rgb.join()])).toEqual([
      ["rgb(138, 98, 12)", "138,98,12"],
      ["#fff", "255,255,255"],
      ["rgba(138, 98, 12, .4)", "138,98,12"],
    ]);
    expect(colorsIn("hsl(120, 100%, 25%)")[0].rgb).toEqual([0, 128, 0]);
    expect(colorsIn("rgb(300, 0, 0) ticket #123", true)).toEqual([]);
  });

  it("réunit la palette, nommée par ses variables", () => {
    expect(palette([{ nom: "style.css", contenu: CSS }])).toEqual([
      { key: "138,98,12", rgb: [138, 98, 12], name: "--accent", count: 3 },
      { key: "255,255,255", rgb: [255, 255, 255], name: "--fond", count: 1 },
    ]);
  });

  it("change les couleurs comme le serveur, transparence gardée", () => {
    const changes = { "138,98,12": [20, 60, 160], "255,255,255": [250, 250, 250] } as Record<string, [number, number, number]>;
    expect(recolor(CSS, changes)).toContain("--accent: rgb(20, 60, 160); --fond: #fafafa");
    expect(recolor(CSS, changes)).toContain("rgba(20, 60, 160, .4)");
    expect(recolor("a{color:#8a620c80}", changes)).toBe("a{color:#143ca080}");
    expect(encodeChanges(changes)).toBe("138,98,12:20,60,160;255,255,255:250,250,250");
    expect(encodeChanges({ "1,2,3": [1, 2, 3] })).toBe("");
  });
});
