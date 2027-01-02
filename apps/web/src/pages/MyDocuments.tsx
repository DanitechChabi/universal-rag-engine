// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { PageHead } from "../components/PageHead";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, del, raw } from "../api";
import { androidBridge, nativeScanner, onAndroidEvent, takePendingScan } from "../android";
import { useAuth, ORG_ADMIN } from "../auth";
import { ConnectorLogo } from "../components/Connectors";
import { DesktopOnlyCard } from "../components/DesktopOnly";
import { IconCamera, IconTrash, IconUpload } from "../components/icons";
import { OpenUploads } from "../components/OpenUploads";
import { UpcomingDeadlines } from "../components/PaperCard";
import { ReadableDocuments } from "../components/ReadableDocuments";
import type { DocQuestion } from "../suggestions";
import { ScanSheet } from "../components/ScanSheet";
import { LoadError, Status } from "../components/ui";
import { t } from "../i18n";
import { PERSONAL, useServices } from "../oneclick";
import { Proposals } from "./Renaming";

const m = t.myDocuments;

export type MyDocumentsData = {
  enabled: boolean;
  available?: boolean; // faux : l'installation n'a pas de dossier de dépôt
  max_documents: number;
  max_size_mb: number;
  formats: string[];
  used: number;
  items: {
    name: string;
    size_bytes: number;
    status: string;
    detail: string | null;
    document_id?: string | null;
    progress?: number | null; // part déjà lue d'un long document
    refining?: boolean; // il répond déjà, Ragoria l'étudie encore (ADR-0145)
    questions?: DocQuestion[]; // celles auxquelles il répond, trouvées à la lecture (ADR-0148)
  }[];
  source_id: string | null;
  naming_rule: string | null;
};

export const myDocumentsQuery = {
  queryKey: ["my-documents"],
  queryFn: () => api<MyDocumentsData>("/me/documents"),
};

function size(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} Mo` : `${Math.max(1, Math.round(bytes / 1024))} Ko`;
}

/** Vos papiers sont aussi ailleurs : un geste vers vos courriels et vos fichiers en ligne. */
function Elsewhere() {
  const services = useServices();
  const ready = PERSONAL.filter((id) => services.data?.personal.some((x) => x.id === id && x.available)).slice(0, 3);
  const places = [...(ready.length > 0 ? ready : (["imap", "webdav"] as const))];
  return (
    <section className="elsewhere" aria-labelledby="elsewhere-title">
      <h2 id="elsewhere-title">{m.elsewhere}</h2>
      <ul>
        {places.map((kind) => (
          <li key={kind}>
            <Link to={`/parametres?section=connecteurs${ready.length > 0 ? "" : `&compte=${kind}`}`}>
              <ConnectorLogo kind={kind} size="sm" />
              {t.kinds[kind]}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** « Mes documents » (ADR-0038) : dépôt personnel, visible de la seule personne. */
export function MyDocuments() {
  const qc = useQueryClient();
  const { me, can } = useAuth();
  const desktopOnly = !!me?.demo && !can(...ORG_ADMIN); // démonstration publique (ADR-0047)
  const input = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [sending, setSending] = useState(false);
  const [over, setOver] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [renameNotice, setRenameNotice] = useState<{ tone: "ok" | "error" | "warn"; text: string } | null>(null);
  const docs = useQuery({
    ...myDocumentsQuery,
    // Rafraîchi tant qu'un document attend son indexation.
    refetchInterval: (q) => (q.state.data?.items.some((i) => i.status === "pending" || i.status === "processing") ? 2500 : false),
  });
  const d = docs.data;

  const [scanning, setScanning] = useState<Blob[] | null>(null); // pages à mettre dans le scanner
  const [params, setParams] = useSearchParams();

  // Fichiers reçus par « Partager vers Ragoria », après accord sur l'écran de partage (ADR-0048).
  const location = useLocation();
  const navigate = useNavigate();
  const shared = (location.state as { shared?: File[] } | null)?.shared;
  const taken = useRef<File[] | null>(null); // un partage n'est déposé qu'une fois
  useEffect(() => {
    if (!shared?.length || !d || taken.current === shared) return;
    taken.current = shared;
    navigate(location.pathname, { replace: true, state: null });
    if (d.enabled) void sendFiles(shared);
    else setNotice({ tone: "error", text: m.closed });
  }, [shared, d?.enabled]);

  // Scanner : celui de l'application Android s'il existe (bords, redressement, texte reconnu sur le
  // téléphone, ADR-0051), sinon celui de la page (ADR-0048).
  const natifScan = nativeScanner();
  function scanner() {
    setNotice(null);
    if (natifScan) androidBridge()?.scan?.();
    else setScanning([]);
  }

  /** PDF rendu par le scanner de l'application : déposé tel quel. */
  const repris = useRef(false);
  async function reprendreScan() {
    if (repris.current) return;
    repris.current = true;
    try {
      const scan = await takePendingScan();
      if (!scan) return;
      setSending(true);
      setProgress(m.scanSending);
      if (await upload(scan.file)) setNotice({ tone: "ok", text: m.scanSent(scan.file.name, scan.info.pages, scan.info.text) });
    } catch {
      setNotice({ tone: "error", text: m.scanLost });
    } finally {
      setSending(false);
      setProgress(null);
      repris.current = false;
    }
  }
  useEffect(() => {
    if (!natifScan || !d?.enabled) return;
    void reprendreScan(); // l'application a pu être fermée pendant le scan
    return onAndroidEvent((e) => {
      if (e.type === "scan" && e.event === "done") void reprendreScan();
    });
  }, [natifScan, d?.enabled]);

  // Raccourci « Scanner un document » de l'application installée (ADR-0048).
  useEffect(() => {
    if (params.get("scanner") && d?.enabled) {
      scanner();
      params.delete("scanner");
      setParams(params, { replace: true });
    }
  }, [params, d?.enabled, setParams]);

  /** Dépose un fichier ; vrai si accepté. */
  async function upload(file: File): Promise<boolean> {
    if (!d) return false;
    if (file.size > d.max_size_mb * 1024 * 1024) {
      setNotice({ tone: "error", text: `${file.name} : ${m.limits(d.formats.join(", ").toUpperCase(), d.max_size_mb)}` });
      return false;
    }
    try {
      const r = await raw(`/me/documents?name=${encodeURIComponent(file.name)}`, {
        method: "POST",
        body: file,
        headers: { "Content-Type": "application/octet-stream" },
      });
      const { name } = (await r.json()) as { name: string };
      setNotice({ tone: "ok", text: m.sent(name) });
      return true;
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof ApiError ? e.message : String(e) });
      return false;
    } finally {
      void qc.invalidateQueries({ queryKey: ["my-documents"] });
      void qc.invalidateQueries({ queryKey: ["indexing"] });
    }
  }

  /** Plusieurs fichiers : les photos vont au scanner, les documents sont déposés un par un. */
  async function sendFiles(list: File[]) {
    if (!d || list.length === 0) return;
    setNotice(null);
    const images = list.filter((f) => f.type.startsWith("image/"));
    const docsToSend = list.filter((f) => !f.type.startsWith("image/"));
    if (images.length) setScanning(images);
    const supported = docsToSend; // le format est vérifié par le serveur, message à l'appui
    if (supported.length === 0) return;
    setSending(true);
    let done = 0;
    let room = d.max_documents - d.used;
    for (const [i, file] of supported.entries()) {
      if (room <= 0) {
        setNotice({ tone: "error", text: m.stoppedFull(done) });
        break;
      }
      if (supported.length > 1) setProgress(m.sendingMany(i + 1, supported.length));
      if (await upload(file)) {
        done += 1;
        room -= 1;
      } else if (supported.length > 1) break;
    }
    setProgress(null);
    setSending(false);
    if (input.current) input.current.value = "";
    if (done > 1 && done === supported.length) setNotice({ tone: "ok", text: m.sentMany(done) });
  }

  async function remove(name: string) {
    if (!window.confirm(m.confirmDelete(name))) return;
    try {
      await del(`/me/documents/${encodeURIComponent(name)}`);
      setNotice({ tone: "ok", text: m.removed(name) });
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof ApiError ? e.message : String(e) });
    } finally {
      for (const key of ["my-documents", "indexing"]) void qc.invalidateQueries({ queryKey: [key] }); // son retrait est suivi comme une lecture
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setOver(false);
    void sendFiles(Array.from(e.dataTransfer.files));
  }

  if (!d) {
    return (
      <div className="page">
        <PageHead title={m.title} intro={m.intro} />
        {docs.isError && <LoadError onRetry={() => void docs.refetch()} />}
      </div>
    );
  }
  const full = d.used >= d.max_documents;
  const accept = d.formats.map((f) => `.${f}`).join(",");

  // Une question prête arrive écrite dans l'assistant, document joint : la personne la relit et l'envoie.
  const readable = (
    <ReadableDocuments
      place="mes-documents"
      onAsk={(draft, doc) => navigate("/", { state: { fresh: Date.now(), draft, documents: [doc] } })}
      onJoin={(doc) => navigate("/", { state: { fresh: Date.now(), documents: [doc] } })}
    />
  );
  return (
    <div className="page">
      <PageHead title={m.title} intro={d.enabled || d.used > 0 ? m.intro : m.introClosed} />
      <UpcomingDeadlines limit={5} />
      {!d.enabled && d.used === 0 ? (
        <>
          <div className="card card-pad" data-aide="ouvrir-depot">
            <OpenUploads limits={d} />
          </div>
          {readable}
        </>
      ) : (
        <>
          <section className="card card-pad stack" aria-label={m.title}>
            {notice && (
              <div className={`alert alert-${notice.tone}`} role="status">
                {notice.text}
              </div>
            )}
            {d.enabled && (
              <div
                className={`upload-zone ${over ? "over" : ""} ${full ? "full" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!full) setOver(true);
                }}
                onDragLeave={() => setOver(false)}
                onDrop={full ? (e) => e.preventDefault() : onDrop}
              >
                <p className="upload-count">
                  <strong>{m.used(d.used, d.max_documents)}</strong>
                </p>
                {full ? (
                  <p className="small muted">{m.full}</p>
                ) : (
                  <>
                    <input
                      ref={input}
                      id="upload-input"
                      type="file"
                      accept={`${accept},image/*`}
                      multiple
                      hidden
                      onChange={(e) => void sendFiles(Array.from(e.currentTarget.files ?? []))}
                    />
                    <div className="upload-actions">
                      <button className="btn btn-primary" type="button" disabled={sending || scanning !== null} onClick={scanner}>
                        <IconCamera /> {m.scan}
                      </button>
                      <button className="btn" type="button" disabled={sending} onClick={() => input.current?.click()}>
                        <IconUpload /> {sending ? (progress ?? m.sending) : m.choose}
                      </button>
                    </div>
                    <p className="small muted upload-drop">{m.drop}</p>
                    <p className="small muted">{m.limits(d.formats.join(", ").toUpperCase(), d.max_size_mb)}</p>
                  </>
                )}
              </div>
            )}
            {d.items.length === 0 ? (
              <p className="small muted">{m.empty}</p>
            ) : (
              <ul className="upload-list">
                {d.items.map((i) => (
                  <li key={i.name}>
                    <span className="upload-main">
                      <span className="upload-name" title={i.name}>
                        {i.name}
                      </span>
                      {i.status === "failed" && i.detail && (
                        <span className="upload-detail" title={i.detail}>
                          {i.detail}
                        </span>
                      )}
                    </span>
                    <span className="small muted upload-size">{size(i.size_bytes)}</span>
                    <span title={i.detail ?? undefined}>
                      <Status value={i.status} part={i.progress} />
                    </span>
                    <button className="icon-btn" type="button" aria-label={m.deleteOf(i.name)} title={m.delete} onClick={() => void remove(i.name)}>
                      <IconTrash />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {d.items.some((i) => i.status === "indexed" || i.status === "indexed_with_warning") && (
              <div>
                <Link className="btn" to="/" state={{ fresh: Date.now() }}>
                  {m.ask}
                </Link>
              </div>
            )}
            <p className="small muted">{me?.ai_mode === "local_only" ? m.privacyLocal : m.privacy}</p>
          </section>
          {scanning !== null && d.enabled && !full && (
            <ScanSheet initial={scanning} maxSizeMb={d.max_size_mb} onSend={upload} onClose={() => setScanning(null)} />
          )}
          {readable}
          <Elsewhere />
          {desktopOnly && d.naming_rule && d.items.length > 0 && (
            <DesktopOnlyCard label={t.desktopOnly.renaming} why={t.desktopOnly.renamingWhy} />
          )}
          {!desktopOnly && d.source_id && d.naming_rule && d.items.some((i) => i.status === "indexed" || i.status === "indexed_with_warning") && (
            <div className="stack">
              <p className="muted small">{m.renameIntro(d.naming_rule)}</p>
              {renameNotice && (
                <div className={`alert alert-${renameNotice.tone}`} role="status">
                  {renameNotice.text}
                </div>
              )}
              <Proposals
                single
                sources={[{ id: d.source_id, name: m.title, kind: "user_upload", rename_enabled: true, naming_rule_id: null, documents: d.used }]}
                onNotice={setRenameNotice}
                onChanged={() => void qc.invalidateQueries({ queryKey: ["my-documents"] })}
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}
