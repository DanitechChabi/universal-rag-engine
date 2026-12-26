// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, del, post, put } from "../api";
import { formatDate } from "./ui";
import { t } from "../i18n";

/** Entreprise (ADR-0064) : annuaire OpenID Connect et provisionnement SCIM, onglet « Connexion ». */
const e = t.enterprise;

export type OidcProvider = {
  provider: "oidc";
  enabled: boolean;
  client_id: string;
  has_secret: boolean;
  allowed_domains: string[];
  redirect_uri: string;
  label: string;
  issuer: string;
  jit: boolean;
  enforce: boolean;
  discovered: boolean;
};

type Scim = {
  enabled: boolean;
  base_url: string;
  token: { prefix: string; created_at: string; last_used_at: string | null; created_by: string | null } | null;
  managed: { users: number; groups: number };
};

function useNotice() {
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const view = notice && (
    <div className={`alert alert-${notice.tone}`} role="status">
      {notice.text}
    </div>
  );
  return {
    view,
    ok: (text: string) => setNotice({ tone: "ok", text }),
    error: (err: Error) => setNotice({ tone: "error", text: err.message }),
    clear: () => setNotice(null),
  };
}

/** Valeur à recopier dans l'annuaire, avec un bouton « Copier » qui confirme sur place. */
export function CopyField({ label, value, testId }: { label: string; value: string; testId?: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Presse-papiers refusé (page non sécurisée) : la valeur reste sélectionnable à la main.
    }
  }
  return (
    <div className="field">
      <span>{label}</span>
      <div className="copy-field">
        <code className="mono" data-testid={testId}>
          {value}
        </code>
        <button className={`btn btn-ghost small${copied ? " is-copied" : ""}`} type="button" onClick={copy} aria-live="polite">
          {copied ? e.copied : e.copy}
        </button>
      </div>
    </div>
  );
}

export function EnterpriseSso({ provider: p }: { provider: OidcProvider }) {
  const notice = useNotice();
  const qc = useQueryClient();
  const [issuer, setIssuer] = useState(p.issuer);
  const [jit, setJit] = useState(p.jit);
  const [enabled, setEnabled] = useState(p.enabled);
  const [check, setCheck] = useState<{ tone: "ok" | "error"; text: string } | null>(
    p.discovered && p.issuer ? { tone: "ok", text: e.verified } : null,
  );
  const verify = useMutation({
    mutationFn: () => post<{ issuer: string }>("/admin/auth/providers/oidc/discover", { issuer }),
    onSuccess: (r) => {
      setIssuer(r.issuer);
      setCheck({ tone: "ok", text: e.verified });
    },
    onError: (err: Error) => setCheck({ tone: "error", text: err.message }),
  });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/auth/providers/oidc", body),
    onSuccess: () => {
      notice.ok(e.saved);
      void qc.invalidateQueries({ queryKey: ["oauth-providers"] });
    },
    onError: notice.error,
  });
  function submit(ev: FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    const f = new FormData(ev.currentTarget);
    const secret = String(f.get("client_secret") ?? "").trim();
    notice.clear();
    save.mutate({
      enabled,
      label: String(f.get("label") ?? ""),
      issuer,
      client_id: String(f.get("client_id") ?? ""),
      ...(secret ? { client_secret: secret } : {}),
      allowed_domains: String(f.get("allowed_domains") ?? "")
        .split(/[\s,;]+/)
        .filter(Boolean),
      jit,
      enforce: enabled && f.get("enforce") === "on",
    });
    // Le secret ne reste pas dans le champ une fois envoyé.
    const field = ev.currentTarget.elements.namedItem("client_secret");
    if (field instanceof HTMLInputElement) field.value = "";
  }
  return (
    <section id="reglage-sso" className="card card-pad stack enterprise-card" aria-labelledby="sso-title">
      <div className="page-head">
        <h2 id="sso-title">{e.ssoTitle}</h2>
        <span className={`badge ${p.enabled ? "badge-ok" : ""}`}>{p.enabled ? e.on : e.off}</span>
      </div>
      <p className="small muted">{e.ssoIntro}</p>
      <ol className="enterprise-steps">
        {e.steps.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </ol>
      <CopyField label={e.redirect} value={p.redirect_uri} testId="sso-redirect" />
      {notice.view}
      <form className="form-grid" onSubmit={submit}>
        <label className="field">
          <span>{e.label}</span>
          <input className="input" name="label" defaultValue={p.label} maxLength={60} placeholder="Microsoft" />
          <span className="small muted">{e.labelHint}</span>
        </label>
        <div className="field">
          <label htmlFor="sso-issuer">{e.issuer}</label>
          <div className="input-with-action">
            <input
              className="input"
              id="sso-issuer"
              name="issuer"
              value={issuer}
              onChange={(ev) => {
                setIssuer(ev.target.value);
                setCheck(null);
              }}
              maxLength={500}
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              placeholder="https://login.microsoftonline.com/…/v2.0"
            />
            <button
              className="btn btn-ghost"
              type="button"
              disabled={verify.isPending || issuer.trim().length < 8}
              onClick={() => verify.mutate()}
            >
              {verify.isPending ? e.verifying : e.verify}
            </button>
          </div>
          {check ? (
            <span className={`small check-result ${check.tone}`} role="status" data-testid="sso-check">
              {check.text}
            </span>
          ) : (
            <span className="small muted">{e.issuerHint}</span>
          )}
        </div>
        <label className="field">
          <span>{e.clientId}</span>
          <input className="input" name="client_id" defaultValue={p.client_id} maxLength={300} autoComplete="off" spellCheck={false} />
        </label>
        <label className="field">
          <span>{e.secret}</span>
          <input
            className="input"
            name="client_secret"
            type="password"
            autoComplete="new-password"
            maxLength={500}
            placeholder={p.has_secret ? e.secretKept : ""}
          />
        </label>
        <label className="field span-all">
          <span>{e.domains}</span>
          <input className="input" name="allowed_domains" defaultValue={p.allowed_domains.join(", ")} placeholder="cabinet.exemple.org" />
          <span className="small muted">{e.domainsHint}</span>
        </label>
        <div className="span-all enterprise-options">
          <label className="check">
            <input type="checkbox" checked={enabled} onChange={(ev) => setEnabled(ev.target.checked)} /> {e.enable}
          </label>
          <label className="check-block">
            <span className="check">
              <input type="checkbox" checked={jit} onChange={(ev) => setJit(ev.target.checked)} /> {e.jit}
            </span>
            <span className="small muted">{e.jitHint}</span>
          </label>
          <label className={`check-block${enabled ? "" : " is-disabled"}`}>
            <span className="check">
              <input type="checkbox" name="enforce" defaultChecked={p.enforce} disabled={!enabled} /> {e.enforce}
            </span>
            <span className="small muted">{e.enforceHint}</span>
          </label>
        </div>
        <div className="row-actions start span-all">
          <button className="btn btn-primary" type="submit" disabled={save.isPending}>
            {e.save}
          </button>
        </div>
      </form>
    </section>
  );
}

export function ScimCard() {
  const notice = useNotice();
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["scim"], queryFn: () => api<Scim>("/admin/scim") });
  const [fresh, setFresh] = useState<string | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["scim"] });
  const generate = useMutation({
    mutationFn: () => post<{ token: string }>("/admin/scim/token"),
    onSuccess: (r) => {
      notice.clear();
      setFresh(r.token);
      void refresh();
    },
    onError: notice.error,
  });
  const revoke = useMutation({
    mutationFn: () => del("/admin/scim/token"),
    onSuccess: () => {
      setFresh(null);
      notice.ok(e.revoked);
      void refresh();
    },
    onError: notice.error,
  });
  const s = status.data;
  if (!s) return null;
  const when = (d: string) => formatDate(d, true);
  return (
    <section id="reglage-scim" className="card card-pad stack enterprise-card" aria-labelledby="scim-title">
      <div className="page-head">
        <h2 id="scim-title">{e.scimTitle}</h2>
        <span className={`badge ${s.enabled ? "badge-ok" : ""}`}>{s.enabled ? e.on : e.off}</span>
      </div>
      <p className="small muted">{e.scimIntro}</p>
      {notice.view}
      <CopyField label={e.baseUrl} value={s.base_url} testId="scim-base" />
      {fresh && (
        <div className="secret-reveal" role="status" data-testid="scim-token">
          <p className="secret-reveal-title">{e.tokenShown}</p>
          <CopyField label={e.token} value={fresh} />
          <div className="row-actions start">
            <button className="btn btn-primary small" type="button" onClick={() => setFresh(null)}>
              {e.done}
            </button>
          </div>
        </div>
      )}
      <div className="field">
        <span>{e.token}</span>
        {s.token ? (
          <div className="scim-token-info">
            <span className="mono">{e.tokenInfo(s.token.prefix, when(s.token.created_at), s.token.created_by)}</span>
            <span className="small muted">{e.lastUsed(s.token.last_used_at ? when(s.token.last_used_at) : null)}</span>
          </div>
        ) : (
          <span className="small muted">{e.tokenNone}</span>
        )}
      </div>
      {(s.managed.users > 0 || s.managed.groups > 0) && <p className="small">{e.managed(s.managed.users, s.managed.groups)}</p>}
      <div className="row-actions start">
        <button
          className={`btn ${s.token ? "btn-ghost" : "btn-primary"}`}
          type="button"
          disabled={generate.isPending}
          onClick={() => (!s.token || window.confirm(e.replaceConfirm)) && generate.mutate()}
        >
          {s.token ? e.replace : e.generate}
        </button>
        {s.token && (
          <button
            className="btn btn-ghost btn-danger"
            type="button"
            disabled={revoke.isPending}
            onClick={() => window.confirm(e.revokeConfirm) && revoke.mutate()}
          >
            {e.revoke}
          </button>
        )}
      </div>
    </section>
  );
}
