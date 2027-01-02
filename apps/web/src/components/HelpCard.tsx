// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Aide sur Ragoria (ADR-0055) : fiches rédigées à l'avance, montrées sous la réponse quand la
// question porte sur l'utilisation de Ragoria. Rien n'est généré ni envoyé : tout est ici.
import { Link } from "react-router";
import { useAuth } from "../auth";
import { isDesktop } from "../desktop";
import { showsFor } from "../guide";
import { helpFor } from "../help";
import { t } from "../i18n";
import { openHelp } from "./Help";
import { IconHere } from "./icons";

export function HelpCard({ question }: { question: string }) {
  const { me } = useAuth();
  const entries = helpFor(question, me?.roles ?? [], isDesktop());
  if (entries.length === 0) return null;
  return (
    <section className="help-card" aria-label="Aide sur Ragoria">
      <p className="help-kicker">Aide Ragoria · rédigée par l'équipe, pas par l'IA</p>
      {entries.map((e) => (
        <div className="help-entry" key={e.id}>
          <h3>{e.title}</h3>
          <ol>
            {e.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
          {showsFor(e.id, me?.roles ?? []).length > 0 && (
            <button type="button" className="btn small" onClick={() => openHelp(e.id, true)}>
              <IconHere /> {t.aide.show}
            </button>
          )}
          {e.link && (
            <Link className="btn btn-ghost small" to={e.link.to}>
              {e.link.label}
            </Link>
          )}
        </div>
      ))}
    </section>
  );
}
