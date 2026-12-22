import { PageHead } from "../components/PageHead";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { ConnectorLogo } from "../components/Connectors";
import { IconFile, IconImages, IconQuestion } from "../components/icons";
import { isAndroidApp } from "../android";
import { t } from "../i18n";

const s = t.share;
const CACHE = "ragoria-partage"; // rempli par le service worker (public/sw.js)

type Meta = {
  title: string;
  text: string;
  url: string;
  files: { id: string; name: string; type: string; size: number }[];
};

const ANDROID = "/__android/partage/"; // servi par l'application Android (ADR-0050), jamais par le serveur

async function readAndroidShare(): Promise<{ meta: Meta; files: File[] } | null> {
  const r = await fetch(`${ANDROID}meta`, { cache: "no-store" });
  if (!r.ok) return null;
  const meta = (await r.json()) as Meta;
  const files: File[] = [];
  for (const f of meta.files) {
    if (!f.id.startsWith(ANDROID)) continue;
    const b = await fetch(f.id, { cache: "no-store" });
    if (b.ok) files.push(new File([await b.blob()], f.name, { type: f.type }));
  }
  return { meta, files };
}

async function readShare(): Promise<{ meta: Meta; files: File[] } | null> {
  if (isAndroidApp()) return readAndroidShare();
  if (!("caches" in window)) return null;
  const cache = await caches.open(CACHE);
  const raw = await cache.match("/partage/meta");
  if (!raw) return null;
  const meta = (await raw.json()) as Meta;
  const files: File[] = [];
  for (const f of meta.files) {
    const r = await cache.match(f.id);
    if (r) files.push(new File([await r.blob()], f.name, { type: f.type }));
  }
  return { meta, files };
}

async function clearShare() {
  if (isAndroidApp()) await fetch(`${ANDROID}vider`, { cache: "no-store" }).catch(() => undefined);
  else if ("caches" in window) await caches.delete(CACHE);
}

/** Discussion exportée depuis WhatsApp (ADR-0093) : le nom du fichier le dit, dans toutes les langues. */
export const isChatExport = (f: { name: string }) => /(^|[\s_])whatsapp[\s_]|^_chat/i.test(f.name) && /\.(txt|zip)$/i.test(f.name);

/** « Partager vers Ragoria » (ADR-0048) : ce que l'utilisateur a partagé, et ce qu'il veut en faire. */
export function Share() {
  const navigate = useNavigate();
  const [state, setState] = useState<{ meta: Meta; files: File[] } | null | undefined>(undefined);
  useEffect(() => {
    readShare()
      .then(setState)
      .catch(() => setState(null));
  }, []);

  if (state === undefined) return <div className="page" />;
  if (state === null || (!state.files.length && !state.meta.text && !state.meta.url)) {
    return (
      <div className="page">
        <PageHead title={s.title} />
        <div className="card card-pad stack">
          <p className="muted">{new URLSearchParams(window.location.search).get("erreur") ? s.error : s.nothing}</p>
          <div>
            <Link className="btn" to="/">
              {s.home}
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const { meta } = state;
  const chat = state.files.find(isChatExport);
  // Android joint aussi les dernières photos à une discussion : seuls le texte et les fichiers comptent.
  const files = chat ? state.files.filter((f) => !/^(image|video|audio)\//.test(f.type)) : state.files;
  const text = [meta.title && meta.title !== meta.text ? meta.title : "", meta.text, meta.url && !meta.text.includes(meta.url) ? meta.url : ""]
    .filter(Boolean)
    .join("\n")
    .trim();
  const images = files.filter((f) => f.type.startsWith("image/"));

  async function ask() {
    await clearShare();
    navigate("/", { state: { fresh: Date.now(), draft: text } });
  }
  async function keep() {
    await clearShare();
    navigate("/mes-documents", { state: { shared: files } });
  }
  async function cancel() {
    await clearShare();
    navigate("/");
  }

  return (
    <div className="page">
      <PageHead title={s.title} />
      <section className="card card-pad stack share-card">
        {files.length > 0 && (
          <>
            {chat ? (
              <div className="share-chat">
                <ConnectorLogo kind="whatsapp" size="md" />
                <div>
                  <strong>{s.chat}</strong>
                  <p className="small muted">{s.chatIntro}</p>
                </div>
              </div>
            ) : (
              <p className="muted">{s.filesIntro(files.length)}</p>
            )}
            <ul className="share-files">
              {files.map((f) => (
                <li key={f.name}>
                  <span className="share-ico" aria-hidden>
                    {f.type.startsWith("image/") ? <IconImages /> : <IconFile />}
                  </span>
                  <span className="share-name">{f.name}</span>
                </li>
              ))}
            </ul>
            <button className="btn btn-primary" type="button" onClick={() => void keep()}>
              {chat ? s.addChat : images.length === files.length ? s.scanImages(images.length) : s.addFiles(files.length)}
            </button>
            {images.length > 0 && images.length === files.length && <p className="small muted">{s.imagesHelp}</p>}
          </>
        )}
        {text && !chat && (
          <>
            <blockquote className="share-text">{text}</blockquote>
            <button className={`btn ${files.length ? "" : "btn-primary"}`} type="button" onClick={() => void ask()}>
              <IconQuestion /> {s.ask}
            </button>
          </>
        )}
        <button className="btn btn-ghost" type="button" onClick={() => void cancel()}>
          {s.cancel}
        </button>
      </section>
    </div>
  );
}
