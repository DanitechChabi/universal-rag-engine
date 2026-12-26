// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Créer un site (ADR-0111) : la description remplie dans le formulaire devient un message lisible, une information
// par ligne ; les retouches faites sur l'aperçu aussi. Ce fichier écrit ces messages et les relit.
import { API, api, raw } from "./api";

/** Champs de la description, dans l'ordre du message ; même nom que côté serveur (site_brief.py). */
export const SITE_FIELDS = [
  ["name", "Nom"],
  ["activity", "Activité"],
  ["about", "Présentation"],
  ["offers", "Prestations"],
  ["strengths", "Atouts"],
  ["city", "Ville"],
  ["address", "Adresse"],
  ["phone", "Téléphone"],
  ["email", "Courriel"],
  ["hours", "Horaires"],
  ["links", "Réseaux"],
  ["domain", "Adresse du site"],
  ["legal_form", "Forme juridique"],
  ["registration", "Immatriculation"],
  ["publisher", "Responsable"],
  ["host", "Hébergeur"],
  ["timezone", "Fuseau horaire"],
  ["photos", "Mes photos"],
  ["logo", "Logo"],
  ["style", "Style"],
  ["color", "Couleur"],
  ["language", "Langue"],
  ["documents", "Documents"],
] as const;
export type SiteField = (typeof SITE_FIELDS)[number][0];
export type SiteDraft = Partial<Record<SiteField, string>>;
export type OwnPhoto = { id: string; caption: string };

/** Longueur acceptée par le serveur pour un message. */
export const MAX_MESSAGE = 4000;
const START = "Crée un site web sur mesure :";
const COMPLETE = "Complète le site :";
const ADJUST = "Règle le site :";
/** Ce qui se change sans réécrire les textes : le site garde ses photos, ses phrases et ses retouches. */
const CARD: readonly SiteField[] = [
  "city", "address", "phone", "email", "hours", "links", "domain", "legal_form", "registration", "publisher", "host", "timezone", "logo",
];
const IMAGE = /\(\s*image\s+(p-[0-9a-f]{12})\s*\)/i;

/** Une information tient sur une ligne : les retours à la ligne d'une liste deviennent des points-virgules. */
const oneLine = (key: SiteField, value: string) => {
  const lines = value.split(/\n+/).map((x) => x.replace(/^\s*[-•*]\s*/, "").replace(/\s+/g, " ").trim()).filter(Boolean);
  return lines.join(key === "offers" || key === "strengths" || key === "hours" || key === "links" ? " ; " : " ").replace(/\s*;(?:\s*;)+/g, " ;");
};

export function siteMessage(draft: SiteDraft): string {
  const lines = SITE_FIELDS.flatMap(([key, label]) => {
    const value = oneLine(key, draft[key] ?? "");
    return value ? [`- ${label} : ${value}`] : [];
  });
  return [START, ...lines].join("\n");
}

const flat = (x: string) =>
  x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[\u2019]/g, "'").replace(/[\s\u00a0\u202f]+/g, " ").trim().toLowerCase();
const BY_LABEL = new Map<string, SiteField>(SITE_FIELDS.map(([key, label]) => [flat(label), key]));

/** Description contenue dans un message du formulaire, ou ``null`` : c'est une question comme une autre. */
export function readSite(text: string): SiteDraft | null {
  const [first, ...lines] = text.split("\n");
  if (flat(first ?? "") !== flat(START)) return null;
  const draft: SiteDraft = {};
  for (const line of lines) {
    const m = /^\s*-\s*([^:]{2,40}?)[\s\u00a0\u202f]*:\s*(.+)$/.exec(line);
    const key = m && BY_LABEL.get(flat(m[1]!));
    if (key) draft[key] = m[2]!.trim();
  }
  return draft.name || draft.activity ? draft : null;
}

export const ownPhotos = (value = ""): OwnPhoto[] =>
  value.split(";").flatMap((piece) => {
    const m = IMAGE.exec(piece);
    return m ? [{ id: m[1]!.toLowerCase(), caption: piece.replace(IMAGE, "").replace(/\s+/g, " ").trim() }] : [];
  });
export const writePhotos = (photos: OwnPhoto[]) =>
  photos.map((p) => `${p.caption.replace(/[;()\n]+/g, " ").replace(/\s+/g, " ").trim()} (image ${p.id})`.trim()).join(" ; ");

/** Description corrigée : seules des coordonnées ont changé, le site est complété sans réécrire ses textes. */
export function siteChange(before: SiteDraft, after: SiteDraft): string | null {
  const said = (d: SiteDraft, key: SiteField) => oneLine(key, d[key] ?? "");
  const changed = SITE_FIELDS.filter(([key]) => said(before, key) !== said(after, key));
  if (!changed.length) return null;
  if (changed.every(([key]) => CARD.includes(key) && said(after, key)))
    return [COMPLETE, ...changed.map(([key, label]) => `- ${label} : ${said(after, key)}`)].join("\n");
  return siteMessage(after);
}

/** Retouches faites sur l'aperçu, avant d'être enregistrées. */
export type SiteEdits = { photos: Record<string, string>; texts: Record<string, string>; style?: string; color?: string };
export const NO_EDITS: SiteEdits = { photos: {}, texts: {} };
export const countEdits = (e: SiteEdits) => Object.keys(e.photos).length + Object.keys(e.texts).length + (e.style ? 1 : 0) + (e.color ? 1 : 0);

const quoted = (x: string) => x.replace(/[\s\u00a0\u202f]+/g, " ").trim();
export function adjustMessage(e: SiteEdits): string {
  return [
    ADJUST,
    ...(e.style ? [`- Style : ${e.style}`] : []),
    ...(e.color ? [`- Couleur : ${e.color}`] : []),
    ...Object.entries(e.photos).map(([a, b]) => `- Photo : ${a} > ${b}`),
    ...Object.entries(e.texts).map(([a, b]) => `- Texte : « ${quoted(a)} » > « ${quoted(b)} »`),
  ].join("\n");
}

/** Message de l'atelier, relu pour être montré simplement dans la conversation. */
export type SiteNote =
  | { kind: "creation"; draft: SiteDraft }
  | { kind: "complement"; rows: [string, string][] }
  | { kind: "retouches"; photos: [string, string][]; texts: string[]; style?: string; color?: string };

export function siteNote(text: string): SiteNote | null {
  const draft = readSite(text);
  if (draft) return { kind: "creation", draft };
  const [first, ...lines] = text.split("\n");
  const head = flat(first ?? "");
  const rows = lines.flatMap((line): [string, string][] => {
    const m = /^\s*-\s*(.{2,60}?)[\s\u00a0\u202f]*:\s*(.+)$/.exec(line);
    return m ? [[m[1]!.trim(), m[2]!.trim()]] : [];
  });
  if (!rows.length || rows.length !== lines.filter((x) => x.trim()).length) return null;
  if (head === flat(COMPLETE)) return { kind: "complement", rows };
  if (head !== flat(ADJUST)) return null;
  const note: SiteNote = { kind: "retouches", photos: [], texts: [] };
  for (const [label, value] of rows) {
    const pair = /^(.+?)\s*>\s*(.*)$/.exec(value);
    if (label === "Photo" && pair) note.photos.push([pair[1]!, pair[2]!]);
    else if (label === "Texte") note.texts.push(/»\s*>\s*«\s*(.*?)\s*»$/.exec(value)?.[1] ?? value);
    else if (label === "Style") note.style = value;
    else if (label === "Couleur") note.color = value;
  }
  return note;
}

export type SiteOptions = {
  styles: { id: string; nom: string; description: string; fond: string; voile: string; texte: string; accent: string }[];
  couleurs: { nom: string; rgb: string }[];
  photos: number;
  images_max: number;
};
export type LibraryPhoto = { id: string; alt: string; largeur: number; hauteur: number; teinte: string; auteur: string; page: string };
export type OwnImage = { id: string; genre: "photo" | "logo"; largeur: number; hauteur: number; teinte: string };

const isOwn = (id: string) => /^p-[0-9a-f]{12}$/.test(id);
const photoPath = (id: string, width: number) => `/sites/${isOwn(id) ? "images" : "photos"}/${encodeURIComponent(id)}?largeur=${width}`;
export const photoUrl = (id: string, width: number) => API + photoPath(id, width);

/** Photo telle que l'aperçu peut la montrer : son cadre est fermé, sans réseau ni session. */
export async function photoData(id: string, width: number): Promise<string> {
  const blob = await (await raw(photoPath(id, width))).blob();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("photo"));
    reader.readAsDataURL(blob);
  });
}

const MAX_SIDE = 2000;

/** Photo réduite avant l'envoi : une photo de téléphone pèse plusieurs Mo, le site n'en garde que ce qu'il montre. */
async function lighter(file: File): Promise<Blob> {
  if (file.size < 700_000 || file.type === "image/png") return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const small = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.88));
    return small && small.size < file.size ? small : file;
  } catch {
    return file; // le serveur dira ce qui ne va pas (format de l'iPhone, fichier abîmé…)
  }
}

export const sendImage = async (file: File, logo = false) =>
  api<OwnImage>(`/sites/images${logo ? "?logo=true" : ""}`, {
    method: "POST",
    body: logo ? file : await lighter(file),
    headers: { "Content-Type": "application/octet-stream" },
  });
