// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { t } from "../i18n";
import { useInstallOffer } from "../pwa";
import { IconPhone, IconShareIos, IconX } from "./icons";

const p = t.pwa;

/** Invitation discrète à installer Ragoria sur le téléphone (ADR-0048). */
export function InstallBanner() {
  const offer = useInstallOffer();
  if (!offer) return null;
  return (
    <aside className="install-banner" role="region" aria-label={p.title}>
      <span className="install-ico" aria-hidden>
        <IconPhone />
      </span>
      <div className="install-text">
        <strong>{p.title}</strong>
        {offer.kind === "android" ? (
          <span>{p.android}</span>
        ) : (
          <span>
            {p.iosBefore}
            <span className="install-share" aria-label={p.iosShare}>
              <IconShareIos />
            </span>
            {p.iosAfter}
          </span>
        )}
      </div>
      {offer.kind === "android" && (
        <button className="btn btn-primary small" type="button" onClick={() => void offer.install()}>
          {p.install}
        </button>
      )}
      <button className="icon-btn" type="button" aria-label={p.later} title={p.later} onClick={offer.dismiss}>
        <IconX />
      </button>
    </aside>
  );
}
