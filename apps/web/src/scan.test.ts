// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { jpegPdf, scanName } from "./scan";

// Plus petit JPEG valide (1×1), suffisant pour vérifier la structure du PDF.
const JPEG = Uint8Array.from(
  atob(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=",
  ),
  (c) => c.charCodeAt(0),
);

async function text(blob: Blob) {
  return new TextDecoder("latin1").decode(await blob.arrayBuffer());
}

describe("PDF du scanner", () => {
  it("une page par image, table des renvois exacte", async () => {
    const pdf = jpegPdf([
      { jpeg: JPEG, width: 1000, height: 1414 },
      { jpeg: JPEG, width: 1414, height: 1000 },
    ]);
    const s = await text(pdf);
    expect(s.startsWith("%PDF-1.4")).toBe(true);
    expect(s).toContain("/Count 2");
    expect(s).toContain("/MediaBox [0 0 595 841]");
    expect(s).toContain("/MediaBox [0 0 595 421]");
    expect(s.match(/\/Filter \/DCTDecode/g)).toHaveLength(2);
    // Chaque entrée de la table pointe bien sur « n 0 obj ».
    const xref = Number(s.match(/startxref\n(\d+)/)![1]);
    expect(s.slice(xref, xref + 4)).toBe("xref");
    const entries = [...s.slice(xref).matchAll(/^(\d{10}) 00000 n $/gm)].map((m) => Number(m[1]));
    expect(entries).toHaveLength(8);
    entries.forEach((offset, i) => expect(s.slice(offset, offset + 10)).toMatch(new RegExp(`^${i + 1} 0 obj`)));
  });

  it("nom daté", () => {
    expect(scanName(new Date(2026, 11, 9, 14, 5))).toBe("Scan 2026-12-09 14h05.pdf");
  });
});
