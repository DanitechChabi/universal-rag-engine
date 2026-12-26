// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Messages du formulaire et des retouches d'un site (ADR-0111), relus simplement dans la conversation : des photos et
// des mots, sans identifiant ni syntaxe.
import { t } from "../i18n";
import { SITE_FIELDS, ownPhotos, photoUrl, siteNote } from "../site";
import { IconRight, IconWebPage } from "./icons";

const s = t.assistant.site;

/** Sous la réponse, le site lui-même plutôt que ses fichiers : la photo d'accueil, le nom, et un geste pour l'ouvrir. */
export function SiteCard({ content, name, onOpen }: { content: string; name: string; onOpen: () => void }) {
  const photo = /images\/([\w-]{1,80})\.webp/.exec(content.slice(content.indexOf("<main")))?.[1];
  const title = /<h1[^>]*>([^<]{2,160})</.exec(content)?.[1];
  return (
    <button type="button" className="site-card" aria-label={s.seeSite(name)} onClick={onOpen}>
      {photo && <img src={photoUrl(photo, 900)} alt="" loading="lazy" decoding="async" />}
      <span className="site-card-text">
        <small>{name}</small>
        {title && <strong>{decoded(title)}</strong>}
      </span>
      <span className="site-card-open">{s.see} <IconRight /></span>
    </button>
  );
}
const decoded = (html: string) => new DOMParser().parseFromString(html, "text/html").body.textContent ?? "";

/** Carte qui remplace le message ; ``null`` : c'est une question ordinaire, montrée telle quelle. */
export function SiteNote({ text }: { text: string }) {
  const note = siteNote(text);
  if (!note) return null;
  if (note.kind === "creation") {
    const { draft } = note;
    const photos = ownPhotos(draft.photos);
    const rows = SITE_FIELDS.filter(([key]) => draft[key] && !["name", "activity", "photos", "logo", "timezone"].includes(key));
    return (
      <div className="site-note">
        <span className="site-note-kind"><IconWebPage /> {s.noteCreation}</span>
        <strong>{draft.name || draft.activity}</strong>
        {draft.name && draft.activity && <span>{draft.activity}{draft.city ? `, ${draft.city}` : ""}</span>}
        {photos.length > 0 && (
          <span className="site-note-photos">
            {photos.slice(0, 5).map((x) => <img key={x.id} src={photoUrl(x.id, 120)} alt={x.caption} loading="lazy" />)}
            <small>{s.notePhotos(photos.length)}</small>
          </span>
        )}
        {rows.length > 0 && (
          <details>
            <summary>{s.noteAll}</summary>
            <dl>
              {rows.map(([key]) => (
                <div key={key}>
                  <dt>{s.fields[key]}</dt>
                  <dd>{draft[key]}</dd>
                </div>
              ))}
            </dl>
          </details>
        )}
      </div>
    );
  }
  if (note.kind === "complement") {
    return (
      <div className="site-note">
        <span className="site-note-kind">{s.noteComplement}</span>
        <dl>
          {note.rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }
  return (
    <div className="site-note">
      <span className="site-note-kind">{s.noteEdits}</span>
      {note.photos.map(([from, to]) => (
        <span key={from} className="site-note-photos">
          <img src={photoUrl(from, 120)} alt="" loading="lazy" />
          <IconRight />
          <img src={photoUrl(to, 120)} alt="" loading="lazy" />
          <small>{s.photoChanged}</small>
        </span>
      ))}
      {note.texts.map((x) => <span key={x}>« {x} »</span>)}
      {(note.style || note.color) && (
        <dl>
          {note.style && <div><dt>{s.fields.style}</dt><dd>{note.style}</dd></div>}
          {note.color && (
            <div>
              <dt>{s.fields.color}</dt>
              <dd>{/^rgb/.test(note.color) && <span className="swatch" style={{ backgroundColor: note.color }} aria-hidden />} {note.color}</dd>
            </div>
          )}
        </dl>
      )}
    </div>
  );
}
