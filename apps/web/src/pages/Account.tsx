// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Pièces de « Paramètres » propres au compte : application Android, Drive personnel, fenêtre Windows.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { androidAppInfo, androidBridge, CHANGE_SERVER_URL } from "../android";
import { desktop, type DesktopInfo, type DesktopOption } from "../desktop";
import { UpdateSettings } from "../components/Updates";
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
      <UpdateSettings />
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
