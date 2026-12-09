import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type DragEvent } from "react";
import { Link } from "react-router";
import { api, ApiError, del, raw } from "../api";
import { useAuth, ORG_ADMIN } from "../auth";
import { DesktopOnlyCard } from "../components/DesktopOnly";
import { IconTrash } from "../components/icons";
import { Status } from "../components/ui";
import { t } from "../i18n";
import { Proposals } from "./Renaming";

const m = t.myDocuments;

export type MyDocumentsData = {
  enabled: boolean;
  max_documents: number;
  max_size_mb: number;
  formats: string[];
  used: number;
  items: { name: string; size_bytes: number; status: string; detail: string | null; document_id?: string | null }[];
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

/** « Mes documents » (ADR-0038) : dépôt personnel, visible de la seule personne. */
export function MyDocuments() {
  const qc = useQueryClient();
  const { me, can } = useAuth();
  const desktopOnly = !!me?.demo && !can(...ORG_ADMIN); // démonstration publique (ADR-0047)
  const input = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [sending, setSending] = useState(false);
  const [over, setOver] = useState(false);
  const [renameNotice, setRenameNotice] = useState<{ tone: "ok" | "error" | "warn"; text: string } | null>(null);
  const docs = useQuery({
    ...myDocumentsQuery,
    // Rafraîchi tant qu'un document attend son indexation.
    refetchInterval: (q) => (q.state.data?.items.some((i) => i.status === "pending" || i.status === "processing") ? 2500 : false),
  });
  const d = docs.data;

  async function send(file: File | undefined) {
    if (!file || !d) return;
    setNotice(null);
    if (file.size > d.max_size_mb * 1024 * 1024) {
      setNotice({ tone: "error", text: `${file.name} : ${m.limits(d.formats.join(", ").toUpperCase(), d.max_size_mb)}` });
      return;
    }
    setSending(true);
    try {
      const r = await raw(`/me/documents?name=${encodeURIComponent(file.name)}`, {
        method: "POST",
        body: file,
        headers: { "Content-Type": "application/octet-stream" },
      });
      const { name } = (await r.json()) as { name: string };
      setNotice({ tone: "ok", text: m.sent(name) });
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof ApiError ? e.message : String(e) });
    } finally {
      setSending(false);
      if (input.current) input.current.value = "";
      void qc.invalidateQueries({ queryKey: ["my-documents"] });
      void qc.invalidateQueries({ queryKey: ["indexing"] });
    }
  }

  async function remove(name: string) {
    if (!window.confirm(m.confirmDelete(name))) return;
    try {
      await del(`/me/documents/${encodeURIComponent(name)}`);
      setNotice({ tone: "ok", text: m.removed(name) });
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof ApiError ? e.message : String(e) });
    } finally {
      void qc.invalidateQueries({ queryKey: ["my-documents"] });
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setOver(false);
    void send(e.dataTransfer.files[0]);
  }

  if (!d) return <div className="page"><h1>{m.title}</h1></div>;
  const full = d.used >= d.max_documents;
  const accept = d.formats.map((f) => `.${f}`).join(",");

  return (
    <div className="page">
      <h1>{m.title}</h1>
      {!d.enabled && d.used === 0 ? (
        <div className="card card-pad">
          <p className="muted">{m.closed}</p>
        </div>
      ) : (
        <>
          <section className="card card-pad stack" aria-label={m.title}>
            <p className="muted">{m.intro}</p>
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
                      accept={accept}
                      hidden
                      onChange={(e) => void send(e.currentTarget.files?.[0])}
                    />
                    <button className="btn btn-primary" type="button" disabled={sending} onClick={() => input.current?.click()}>
                      {sending ? m.sending : m.choose}
                    </button>
                    <p className="small muted">{m.drop}</p>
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
                      <Status value={i.status} />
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
            <p className="small muted">{m.privacy}</p>
          </section>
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
