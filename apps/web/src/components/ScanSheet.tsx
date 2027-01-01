// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useEffect, useRef, useState } from "react";
import { t } from "../i18n";
import { jpegPdf, preparePage, scanName, type ScanPage } from "../scan";
import { IconCamera, IconImages, IconLeft, IconRight, IconTrash, IconX } from "./icons";

const s = t.scan;
const MAX_PAGES = 40;

/** Scanner (ADR-0048) : pages photographiées ou choisies dans la galerie, assemblées en un PDF. */
export function ScanSheet({
  initial = [],
  maxSizeMb,
  onSend,
  onClose,
}: {
  initial?: Blob[];
  maxSizeMb: number;
  onSend: (file: File) => Promise<boolean>;
  onClose: () => void;
}) {
  const [pages, setPages] = useState<ScanPage[]>([]);
  const [busy, setBusy] = useState(0); // pages en préparation
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState(() => scanName());
  const [enhance, setEnhance] = useState(true);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);
  const sheet = useRef<HTMLElement>(null);
  const started = useRef(false);

  async function add(files: Iterable<Blob>) {
    const list = [...files].filter((f) => f.type.startsWith("image/"));
    if (list.length === 0) return;
    setError(null);
    setBusy((n) => n + list.length);
    for (const file of list) {
      try {
        const page = await preparePage(file, enhance);
        setPages((p) => (p.length >= MAX_PAGES ? p : [...p, page]));
      } catch {
        setError(s.unreadable);
      } finally {
        setBusy((n) => n - 1);
      }
    }
  }

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    sheet.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    if (initial.length) void add(initial);
  }, []);
  useEffect(() => () => pages.forEach((p) => URL.revokeObjectURL(p.preview)), []);

  function move(i: number, by: number) {
    setPages((p) => {
      const next = [...p];
      const j = i + by;
      if (j < 0 || j >= next.length) return p;
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
  }

  function remove(i: number) {
    setPages((p) => {
      URL.revokeObjectURL(p[i].preview);
      return p.filter((_, k) => k !== i);
    });
  }

  async function send() {
    if (pages.length === 0) return;
    const pdf = jpegPdf(pages);
    if (pdf.size > maxSizeMb * 1024 * 1024) {
      setError(s.tooLarge(maxSizeMb));
      return;
    }
    let filename = name.trim() || scanName();
    if (!/\.pdf$/i.test(filename)) filename += ".pdf";
    setSending(true);
    const ok = await onSend(new File([pdf], filename, { type: "application/pdf" }));
    setSending(false);
    if (ok) onClose();
  }

  const pick = (ref: React.RefObject<HTMLInputElement | null>) => ref.current?.click();
  const onFiles = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.currentTarget.files;
    if (files) void add(Array.from(files));
    e.currentTarget.value = "";
  };

  return (
    <section className="card scan-sheet" ref={sheet} aria-label={s.title}>
      <header className="scan-head">
        <div>
          <h2>{s.title}</h2>
          <p className="small muted">{s.intro}</p>
        </div>
        <button className="icon-btn" type="button" aria-label={s.close} title={s.close} onClick={onClose}>
          <IconX />
        </button>
      </header>
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={onFiles} aria-label={s.takePhoto} />
      <input ref={gallery} type="file" accept="image/*" multiple hidden onChange={onFiles} aria-label={s.fromGallery} />
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      <ol className="scan-pages" aria-label={s.pages(pages.length)}>
        {pages.map((p, i) => (
          <li key={p.id} className="scan-page">
            <img src={p.preview} alt={s.pageAlt(i + 1)} />
            <span className="scan-num">{i + 1}</span>
            <div className="scan-tools">
              <button type="button" aria-label={s.before(i + 1)} disabled={i === 0} onClick={() => move(i, -1)}>
                <IconLeft />
              </button>
              <button type="button" aria-label={s.remove(i + 1)} onClick={() => remove(i)}>
                <IconTrash />
              </button>
              <button type="button" aria-label={s.after(i + 1)} disabled={i === pages.length - 1} onClick={() => move(i, 1)}>
                <IconRight />
              </button>
            </div>
          </li>
        ))}
        {Array.from({ length: busy }, (_, i) => (
          <li key={`wait-${i}`} className="scan-page scan-wait" aria-label={s.preparing}>
            <span className="spinner" />
          </li>
        ))}
        {pages.length + busy < MAX_PAGES && (
          <li className="scan-add">
            <button type="button" onClick={() => pick(camera)}>
              <IconCamera />
              <span>{pages.length ? s.addPage : s.takePhoto}</span>
            </button>
          </li>
        )}
      </ol>
      <div className="scan-row">
        <button className="btn" type="button" onClick={() => pick(gallery)}>
          <IconImages /> {s.fromGallery}
        </button>
        <label className="check">
          <input type="checkbox" checked={enhance} onChange={(e) => setEnhance(e.currentTarget.checked)} />
          {s.enhance}
        </label>
      </div>
      {pages.length > 0 && (
        <div className="scan-foot">
          <div className="field">
            <label htmlFor="scan-name">{s.name}</label>
            <input className="input" id="scan-name" value={name} maxLength={200} onChange={(e) => setName(e.currentTarget.value)} />
          </div>
          <button className="btn btn-primary" type="button" disabled={sending || busy > 0} onClick={() => void send()}>
            {sending ? s.sending : s.send(pages.length)}
          </button>
        </div>
      )}
    </section>
  );
}
