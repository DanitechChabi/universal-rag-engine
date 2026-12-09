import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { api, API, ApiError, del } from "../api";
import { GoogleMark } from "../components/BrandIcons";
import { formatDate } from "../components/ui";
import { useAuth } from "../auth";
import { useSpotlight } from "../components/SettingsSearch";
import { androidAppInfo, androidBridge, CHANGE_SERVER_URL } from "../android";
import { desktop, isDesktop } from "../desktop";
import { t } from "../i18n";

const m = t.account;

type Preferences = { longueur: string | null; presentation: string | null };

/** Préférences de réponse (ADR-0042) : forme des réponses de l'assistant, pour soi seul. */
function PreferencesCard() {
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ["preferences"], queryFn: () => api<Preferences>("/me/preferences") });
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  if (!prefs.data) return null;

  async function save(change: Partial<Preferences>) {
    const next = { ...prefs.data!, ...change };
    setNotice(null);
    try {
      await api("/me/preferences", {
        method: "PUT",
        body: JSON.stringify(Object.fromEntries(Object.entries(next).filter(([, v]) => v))),
      });
      qc.setQueryData(["preferences"], next);
      setNotice({ tone: "ok", text: m.prefsSaved });
    } catch (err) {
      setNotice({ tone: "error", text: err instanceof ApiError ? err.message : t.errors.generic });
    }
  }

  return (
    <section id="reglage-preferences" className="card card-pad form-grid" aria-labelledby="prefs-title">
      <h2 className="span-all" id="prefs-title">
        {m.prefsTitle}
      </h2>
      <p className="small muted span-all">{m.prefsIntro}</p>
      {notice && (
        <div className={`alert alert-${notice.tone} span-all`} role="status">
          {notice.text}
        </div>
      )}
      {(["longueur", "presentation"] as const).map((key) => (
        <div className="field" key={key}>
          <label htmlFor={`pref-${key}`}>{m.prefs[key].label}</label>
          <select
            className="input"
            id={`pref-${key}`}
            value={prefs.data![key] ?? ""}
            onChange={(e) => void save({ [key]: e.target.value || null })}
          >
            {Object.entries(m.prefs[key].options).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      ))}
    </section>
  );
}

/** Application Android (ADR-0050) : le serveur auquel elle est reliée, et le moyen d'en changer. */
function AndroidServer() {
  const bridge = androidBridge();
  if (!bridge) return null;
  const host = (() => {
    try {
      return new URL(bridge.server()).host;
    } catch {
      return window.location.host;
    }
  })();
  const info = androidAppInfo();
  return (
    <>
      <p className="small muted android-server">
        {m.androidServer(host)}{" "}
        <a href={CHANGE_SERVER_URL}>{m.androidChange}</a>
      </p>
      {info && (
        <p className="small muted android-server">
          {info.update ? <strong className="android-update">{m.androidUpdate(info.update.version)}</strong> : m.androidVersion(info.version)}{" "}
          <button type="button" className="link-btn" onClick={() => bridge.about?.()}>
            {m.androidAbout}
          </button>
        </p>
      )}
    </>
  );
}

export function Account() {
  const { me } = useAuth();
  useSpotlight();
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const next = String(f.get("new_password") ?? "");
    if (next !== String(f.get("confirm") ?? "")) {
      setMessage({ tone: "error", text: m.mismatch });
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      await api("/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password: f.get("current_password"), new_password: next }),
      });
      form.reset();
      setMessage({ tone: "ok", text: m.changed });
    } catch (err) {
      const text =
        err instanceof ApiError && err.status === 400
          ? m.wrongCurrent
          : err instanceof ApiError && err.status === 422
            ? err.message
            : err instanceof ApiError && err.status === 429
              ? t.login.tooMany
              : t.login.unavailable;
      setMessage({ tone: "error", text });
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="page">
      <h1>{m.title}</h1>
      <div className="card card-pad">
        <p>
          <strong>{me?.display_name}</strong> <span className="muted">({me?.login})</span>
        </p>
        <p className="small muted">
          {me?.organization} — {me?.roles.map((r) => t.roles[r] ?? r).join(", ")}
        </p>
        <AndroidServer />
      </div>
      <PreferencesCard />
      {isDesktop() ? <DesktopCard /> : (
      <form id="reglage-mot-de-passe" className="card card-pad form-grid" onSubmit={submit}>
        <h2 className="span-all">{m.changeTitle}</h2>
        <p className="small muted span-all">{m.changeIntro}</p>
        {message && (
          <div className={`alert alert-${message.tone} span-all`} role="status">
            {message.text}
          </div>
        )}
        <div className="field span-all">
          <label htmlFor="pw-current">{m.current}</label>
          <input className="input" id="pw-current" name="current_password" type="password" autoComplete="current-password" required />
        </div>
        <div className="field">
          <label htmlFor="pw-new">{m.next}</label>
          <input className="input" id="pw-new" name="new_password" type="password" autoComplete="new-password" required minLength={12} />
        </div>
        <div className="field">
          <label htmlFor="pw-confirm">{m.confirm}</label>
          <input className="input" id="pw-confirm" name="confirm" type="password" autoComplete="new-password" required minLength={12} />
        </div>
        <div>
          <button className="btn btn-primary" type="submit" disabled={pending}>
            {m.submit}
          </button>
        </div>
      </form>
      )}
      <PersonalDrive />
    </div>
  );
}

type DriveStatus = {
  available: boolean;
  connected: { source_id: string; email: string; status: string; last_sync_at: string | null; documents: number } | null;
};

/** Drive personnel (ADR-0032) : chacun connecte son propre Google Drive, visible de lui seul. */
function PersonalDrive() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const result = params.get("drive");
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(false); // application de bureau : connexion en cours dans le navigateur
  const drive = useQuery({
    queryKey: ["my-drive"],
    queryFn: () => api<DriveStatus>("/me/google-drive"),
    refetchInterval: (q) =>
      (waiting && !q.state.data?.connected) || (q.state.data?.connected && !q.state.data.connected.last_sync_at)
        ? 3000
        : false,
  });
  const [desktopError, setDesktopError] = useState(false);
  const d = drive.data;
  const loaded = d !== undefined;
  useEffect(() => {
    // Lien « Connecter mon Drive » de « Mes documents » (ADR-0048) : la section est amenée à l'écran.
    if (loaded && window.location.hash === "#drive") document.getElementById("drive")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [loaded]);
  if (waiting && d?.connected) setWaiting(false);
  if (!d || (!d.available && !d.connected)) return null;
  async function connectDesktop() {
    setDesktopError(false);
    try {
      const { url } = await api<{ url: string }>("/me/google-drive/connect-desktop");
      setWaiting(true);
      window.location.href = url; // ouvert dans le navigateur du système par la fenêtre Ragoria
    } catch {
      setDesktopError(true);
    }
  }
  async function disconnect() {
    if (!window.confirm(m.driveConfirm)) return;
    setBusy(true);
    try {
      await del("/me/google-drive");
    } finally {
      setBusy(false);
      void qc.invalidateQueries({ queryKey: ["my-drive"] });
    }
  }
  return (
    <section className="card card-pad stack" id="drive" data-reglage="drive" aria-label={m.driveTitle}>
      <div className="page-head">
        <h2 className="drive-title">
          <GoogleMark /> {m.driveTitle}
        </h2>
        {d.connected && <span className="badge badge-ok">{m.driveConnected}</span>}
      </div>
      {result && m.driveResults[result] && (
        <div className={`alert ${result === "ok" ? "alert-ok" : "alert-error"}`} role="status">
          {m.driveResults[result]}
        </div>
      )}
      {d.connected ? (
        <>
          <dl className="detail-grid">
            <dt>{m.driveAccount}</dt>
            <dd>{d.connected.email}</dd>
            <dt>{m.driveDocuments}</dt>
            <dd>{d.connected.last_sync_at ? d.connected.documents : m.driveSyncing}</dd>
            <dt>{m.driveLastSync}</dt>
            <dd>{d.connected.last_sync_at ? formatDate(d.connected.last_sync_at, true) : "—"}</dd>
          </dl>
          <p className="small muted">{m.drivePrivacy}</p>
          <div>
            <button className="btn btn-danger" type="button" disabled={busy} onClick={() => void disconnect()}>
              {m.driveDisconnect}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="small muted">{m.driveIntro}</p>
          <p className="small muted">{m.drivePrivacy}</p>
          {desktopError && (
            <div className="alert alert-error" role="alert">
              {m.driveResults.error}
            </div>
          )}
          {waiting ? (
            <div className="alert alert-info" role="status">
              <span className="spinner" /> {m.driveWaiting}
            </div>
          ) : null}
          <div className="row-actions start">
            {isDesktop() ? (
              <button className="btn oauth-btn" type="button" onClick={() => void connectDesktop()}>
                <GoogleMark /> {m.driveConnect}
              </button>
            ) : (
              <a className="btn oauth-btn" href={`${API}/me/google-drive/connect`}>
                <GoogleMark /> {m.driveConnect}
              </a>
            )}
            {waiting && (
              <button className="btn btn-ghost" type="button" onClick={() => setWaiting(false)}>
                {m.driveCancelWait}
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}

/** Fenêtre Ragoria pour Windows : emplacement des données, journal, version (ADR-0033). */
function DesktopCard() {
  const d = t.desktop;
  const info = useQuery({ queryKey: ["desktop-info"], queryFn: desktop.info });
  return (
    <section className="card card-pad stack" aria-label={d.cardTitle}>
      <h2>{d.cardTitle}</h2>
      <p className="small muted">{d.cardIntro}</p>
      {info.data && (
        <dl className="detail-grid">
          <dt>{d.version}</dt>
          <dd>{info.data.version}</dd>
          <dt>{d.dataDir}</dt>
          <dd className="mono">{info.data.data_dir}</dd>
          <dt>{d.autostart}</dt>
          <dd>{info.data.autostart ? d.autostartOn : d.autostartOff}</dd>
        </dl>
      )}
      <div className="row-actions start">
        <button className="btn" type="button" onClick={() => void desktop.openDataDir()}>
          {d.openData}
        </button>
        <button className="btn" type="button" onClick={() => void desktop.openLogs()}>
          {d.openLogs}
        </button>
      </div>
    </section>
  );
}
