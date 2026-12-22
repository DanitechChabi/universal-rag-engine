// Pièces de « Paramètres » propres au compte : application Android, Drive personnel, fenêtre Windows.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { api, API, del } from "../api";
import { GoogleMark } from "../components/BrandIcons";
import { ConnectorLogo } from "../components/Connectors";
import { formatDate } from "../components/ui";
import { androidAppInfo, androidBridge, CHANGE_SERVER_URL } from "../android";
import { desktop, isDesktop, type DesktopInfo, type DesktopOption } from "../desktop";
import { t } from "../i18n";

const m = t.account;

/** Application Android (ADR-0050) : le serveur auquel elle est reliée, et le moyen d'en changer. */
export function AndroidServer() {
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

type DriveStatus = {
  available: boolean;
  connected: { source_id: string; email: string; status: string; last_sync_at: string | null; documents: number } | null;
};

/** Drive personnel (ADR-0032) : chacun connecte son propre Google Drive, visible de lui seul. */
export function PersonalDrive() {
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
          <ConnectorLogo kind="google_drive" size="md" /> {m.driveTitle}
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

const OPTIONS: { name: DesktopOption; on: (i: DesktopInfo) => boolean }[] = [
  { name: "raccourci", on: (i) => i.shortcut },
  { name: "rappels", on: (i) => i.reminders },
  { name: "demarrage", on: (i) => i.autostart },
];

/** Réglages de la fenêtre Windows (ADR-0033, ADR-0095) : chacun s'applique à l'instant, sans bouton « Enregistrer ». */
export function DesktopCard() {
  const d = t.desktop;
  const qc = useQueryClient();
  const info = useQuery({ queryKey: ["desktop-info"], queryFn: desktop.info });
  const [failed, setFailed] = useState<DesktopOption | null>(null);
  const change = useMutation({
    mutationFn: ({ name, on }: { name: DesktopOption; on: boolean }) => desktop.setOption(name, on),
    onMutate: () => setFailed(null),
    onSuccess: (now) => qc.setQueryData(["desktop-info"], now),
    onError: (_e, { name }) => setFailed(name),
  });
  const i = info.data;
  return (
    <section id="reglage-fenetre" className="settings-card" aria-label={d.cardTitle}>
      <header className="settings-card-head">
        <h2>{d.cardTitle}</h2>
        <p className="small muted">{d.cardIntro}</p>
      </header>
      {i && (
        <ul className="pc-options" aria-label={d.optionsLabel}>
          {OPTIONS.map(({ name, on }) => {
            const pending = change.isPending && change.variables?.name === name;
            const checked = pending ? change.variables!.on : on(i);
            const taken = name === "raccourci" && i.shortcut && !i.shortcut_keys;
            return (
              <li key={name}>
                <label>
                  <span className="pc-option-text">
                    <strong>
                      {d.options[name].title}
                      {name === "raccourci" && i.shortcut_keys && (
                        <span className="keys">
                          {i.shortcut_keys.split(" + ").map((k) => (
                            <kbd key={k} className="kbd">
                              {k}
                            </kbd>
                          ))}
                        </span>
                      )}
                    </strong>
                    <span className="small muted">{d.options[name].hint}</span>
                    {(taken || failed === name) && <span className="small text-danger">{failed === name ? d.optionFailed : d.shortcutTaken}</span>}
                  </span>
                  <input type="checkbox" role="switch" checked={checked} disabled={pending} onChange={(e) => change.mutate({ name, on: e.target.checked })} />
                </label>
              </li>
            );
          })}
        </ul>
      )}
      <p className="small muted pc-explorer">{d.explorer}</p>
      <details className="pc-technical">
        <summary>{d.technical}</summary>
        {i && (
          <dl className="detail-grid">
            <dt>{d.version}</dt>
            <dd>{i.version}</dd>
            <dt>{d.dataDir}</dt>
            <dd className="mono">{i.data_dir}</dd>
          </dl>
        )}
        <div className="row-actions start">
          <button className="btn small" type="button" onClick={() => void desktop.openDataDir()}>
            {d.openData}
          </button>
          <button className="btn small" type="button" onClick={() => void desktop.openLogs()}>
            {d.openLogs}
          </button>
        </div>
      </details>
    </section>
  );
}
