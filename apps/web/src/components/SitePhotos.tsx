// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Photos d'un site (ADR-0111) : celles de la personne, envoyées réduites et sans position GPS, puis la photothèque
// livrée avec Ragoria. Aucune recherche ne part sur Internet.
import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "../api";
import { t } from "../i18n";
import { photoUrl, sendImage, type LibraryPhoto, type OwnImage } from "../site";
import { Panel, usePanelClose } from "./Panel";
import { IconImages, IconSearch, IconUpload } from "./icons";

const s = t.assistant.site;
const ACCEPT = "image/jpeg,image/png,image/webp,image/avif,image/gif,.heic";

export const useOwnImages = (enabled = true) =>
  useQuery({ queryKey: ["site-images"], queryFn: () => api<{ images: OwnImage[] }>("/sites/images"), enabled, staleTime: 60_000 });

export const useLibrary = (subject: string, limit: number, enabled = true) =>
  useQuery({
    queryKey: ["site-photos", subject, limit],
    queryFn: () => api<{ photos: LibraryPhoto[]; total: number }>(`/sites/photos?limite=${limit}&sujet=${encodeURIComponent(subject.slice(0, 600))}`),
    enabled,
    staleTime: Infinity,
    placeholderData: (before) => before,
  });

/** Bouton d'envoi : plusieurs photos à la fois, ou un seul logo ; dit pourquoi une image est refusée. */
export function AddImages({ logo = false, label, className = "btn btn-ghost", onSent }: { logo?: boolean; label: string; className?: string; onSent: (images: OwnImage[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(files: File[]) {
    if (!files.length) return;
    setBusy(true);
    setError(null);
    const sent: OwnImage[] = [];
    for (const file of files) {
      try {
        sent.push(await sendImage(file, logo));
      } catch (e) {
        setError(e instanceof ApiError ? e.message : s.sendFailed);
      }
    }
    setBusy(false);
    void client.invalidateQueries({ queryKey: ["site-images"] });
    if (sent.length) onSent(sent);
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple={!logo}
        hidden
        aria-label={label}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          e.target.value = "";
          void send(files);
        }}
      />
      <button type="button" className={className} disabled={busy} aria-busy={busy} onClick={() => input.current?.click()}>
        <IconUpload /> {busy ? s.sending : label}
      </button>
      {error && (
        <p className="field-error small" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

/** Une photo de la page à remplacer : les siennes d'abord, puis celles qui vont avec le sujet. */
export function PhotoPicker({ subject, current, onPick, onClose }: { subject: string; current?: string; onPick: (id: string, alt: string) => void; onClose: () => void }) {
  const { closing, requestClose } = usePanelClose(onClose);
  const [typed, setTyped] = useState("");
  const [asked, setAsked] = useState("");
  const own = useOwnImages();
  const [all, setAll] = useState(false);
  const found = useLibrary(all ? "" : asked || subject, all ? 300 : 12);
  const mine = (own.data?.images ?? []).filter((x) => x.genre === "photo");
  const pick = (id: string, alt: string) => {
    onPick(id, alt);
    requestClose(true);
  };
  return (
    <Panel
      label={s.choosePhoto}
      className="photo-picker"
      icon={<span className="panel-kind"><IconImages /></span>}
      title={s.choosePhoto}
      closing={closing}
      onRequestClose={() => requestClose(true)}
    >
      <section className="photo-group">
        <h3>{s.yours}</h3>
        <AddImages label={s.addPhotos} className="btn small" onSent={(images) => (images.length === 1 ? pick(images[0]!.id, s.yours) : undefined)} />
        {mine.length > 0 && (
          <ul className="photo-grid">
            {mine.map((x) => (
              <PhotoChoice key={x.id} id={x.id} alt={s.yours} tint={x.teinte} pressed={x.id === current} onPick={() => pick(x.id, s.yours)} />
            ))}
          </ul>
        )}
      </section>
      <section className="photo-group">
        <h3>{s.free}</h3>
        <form
          className="photo-search"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            setAll(false);
            setAsked(typed.trim());
          }}
        >
          <input
            className="input"
            type="search"
            enterKeyHint="search"
            value={typed}
            maxLength={120}
            placeholder={s.searchExample}
            aria-label={s.search}
            onChange={(e) => {
              setTyped(e.target.value);
              if (!e.target.value) setAsked("");
            }}
          />
          <button type="submit" className="btn" aria-label={s.search}>
            <IconSearch />
          </button>
        </form>
        {found.data && !found.data.photos.length && <p className="muted small">{s.none}</p>}
        <ul className="photo-grid">
          {(found.data?.photos ?? []).map((x) => (
            <PhotoChoice key={x.id} id={x.id} alt={x.alt} tint={x.teinte} by={x.auteur} pressed={x.id === current} onPick={() => pick(x.id, x.alt)} />
          ))}
        </ul>
        {!all && found.data && found.data.total > found.data.photos.length && (
          <button type="button" className="btn small" onClick={() => setAll(true)}>
            {s.allPhotos(found.data.total)}
          </button>
        )}
      </section>
    </Panel>
  );
}

function PhotoChoice({ id, alt, tint, by, pressed, onPick }: { id: string; alt: string; tint: string; by?: string; pressed: boolean; onPick: () => void }) {
  return (
    <li>
      <button type="button" aria-pressed={pressed} title={by ? `${alt}. ${s.photoBy(by)}` : alt} onClick={onPick}>
        <img src={photoUrl(id, 360)} alt={alt} loading="lazy" decoding="async" style={{ backgroundColor: tint }} />
      </button>
    </li>
  );
}
