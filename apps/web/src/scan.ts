// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Scanner de « Mes documents » (ADR-0048) : photos réduites puis assemblées en un PDF, dans le
// navigateur. Un PDF d'images JPEG s'écrit en quelques lignes : aucune bibliothèque.

export type ScanPage = { id: string; jpeg: Uint8Array; width: number; height: number; preview: string };

export const MAX_SIDE = 2000; // assez pour l'OCR, léger pour les données mobiles
const QUALITY = 0.82;

/** Photo (orientation de l'appareil respectée) → JPEG réduit, contraste légèrement relevé si demandé. */
export async function preparePage(file: Blob, enhance = true): Promise<ScanPage> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const width = Math.max(1, Math.round(bitmap.width * scale));
  const height = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas indisponible");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, width, height);
  if (enhance) ctx.filter = "contrast(1.18) brightness(1.04) saturate(.85)";
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close?.();
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("image illisible"))), "image/jpeg", QUALITY),
  );
  const jpeg = new Uint8Array(await blob.arrayBuffer());
  return { id: crypto.randomUUID(), jpeg, width, height, preview: URL.createObjectURL(blob) };
}

/** PDF d'une page par image JPEG (filtre DCTDecode), largeur A4 (595 pt), hauteur proportionnelle. */
export function jpegPdf(pages: { jpeg: Uint8Array; width: number; height: number }[]): Blob {
  const enc = new TextEncoder();
  const chunks: Uint8Array[] = [];
  const offsets: number[] = [];
  let length = 0;
  const push = (part: string | Uint8Array) => {
    const bytes = typeof part === "string" ? enc.encode(part) : part;
    chunks.push(bytes);
    length += bytes.length;
  };
  const object = (n: number, body: string) => {
    offsets[n] = length;
    push(`${n} 0 obj\n${body}\nendobj\n`);
  };
  const n = pages.length;
  // 1 catalogue, 2 arbre des pages, puis 3 objets par page : page, contenu, image.
  push("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
  object(1, "<< /Type /Catalog /Pages 2 0 R >>");
  const kids = pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ");
  object(2, `<< /Type /Pages /Kids [${kids}] /Count ${n} >>`);
  pages.forEach((p, i) => {
    const page = 3 + i * 3;
    const w = 595;
    const h = Math.round((595 * p.height) / p.width);
    object(
      page,
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /Im${i} ${page + 2} 0 R >> >> /Contents ${page + 1} 0 R >>`,
    );
    const draw = `q ${w} 0 0 ${h} 0 0 cm /Im${i} Do Q`;
    object(page + 1, `<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
    offsets[page + 2] = length;
    push(
      `${page + 2} 0 obj\n<< /Type /XObject /Subtype /Image /Width ${p.width} /Height ${p.height} ` +
        `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${p.jpeg.length} >>\nstream\n`,
    );
    push(p.jpeg);
    push("\nendstream\nendobj\n");
  });
  const count = 3 + n * 3;
  const xref = length;
  let table = `xref\n0 ${count}\n0000000000 65535 f \n`;
  for (let i = 1; i < count; i++) table += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  push(table);
  push(`trailer\n<< /Size ${count} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(chunks as BlobPart[], { type: "application/pdf" });
}

/** Nom proposé pour un scan : « Scan 2026-12-09 14h05.pdf ». */
export function scanName(date = new Date()): string {
  const pad = (v: number) => String(v).padStart(2, "0");
  return `Scan ${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}h${pad(date.getMinutes())}.pdf`;
}
