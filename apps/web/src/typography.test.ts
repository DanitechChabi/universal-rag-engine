// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { french, plainSpaces, typeset } from "./typography";

describe("typographie", () => {
  it("retient les signes doubles et les guillemets avec leur mot", () => {
    expect(french("Retirer « Bail » ? Oui : tout.")).toBe("Retirer «\u00a0Bail\u00a0»\u00a0? Oui\u00a0: tout.");
    expect(french("https://exemple.test a: b ; c")).toBe("https://exemple.test a: b\u00a0; c");
  });
  it("traverse listes, objets et textes à trous, sans toucher aux autres valeurs", () => {
    const d = new Date(0);
    const x = typeset({ a: ["Quoi ?"], f: (n: number) => `${n} sur ${n} !`, d, n: 3 });
    expect(x.a[0]).toBe("Quoi\u00a0?");
    expect(x.f(2)).toBe("2 sur 2\u00a0!");
    expect(x.d).toBe(d);
    expect(x.n).toBe(3);
  });
  it("rend un texte ordinaire au serveur", () => expect(plainSpaces("Quoi\u00a0?")).toBe("Quoi ?"));
});
