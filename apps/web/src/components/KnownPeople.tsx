// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Personnes reconnues dans un service par leur adresse (ADR-0113) : l'administrateur lit la liste et confirme d'un
// geste. Rien ne s'ouvre avant ; seules les personnes affichées et cochées sont confirmées.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../api";
import { t } from "../i18n";
import { ConnectorLogo } from "./Connectors";

const p = t.connectors.people;

type Identity = {
  id: string;
  kind: string;
  login: string | null;
  email: string | null;
  display_name: string | null;
  external_id: string;
  link: { user_id: string; login: string; verified: boolean } | null;
};

export function KnownPeople({ source, onDone }: { source: { id: string; name: string; kind: string; to_confirm: number }; onDone: (text: string) => void }) {
  const qc = useQueryClient();
  const [off, setOff] = useState<string[]>([]);
  const people = useQuery({
    queryKey: ["identities", source.id, "to-confirm", source.to_confirm],
    queryFn: () => api<{ items: Identity[] }>(`/sources/${source.id}/identities`),
  });
  const items = (people.data?.items ?? []).filter((i) => i.link && !i.link.verified);
  const chosen = items.filter((i) => !off.includes(i.id));
  const confirm = useMutation({
    mutationFn: () => post<{ confirmed: number }>(`/sources/${source.id}/principal-links/confirm`, { identities: chosen.map((i) => i.id) }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ["sources"] });
      void qc.invalidateQueries({ queryKey: ["identities"] });
      onDone(p.done(r.confirmed));
    },
  });
  if (!items.length) return null;
  return (
    <section className="people-card" aria-labelledby={`people-${source.id}`}>
      <div className="people-head">
        <ConnectorLogo kind={source.kind} size="sm" />
        <div>
          <h2 id={`people-${source.id}`}>{p.title(items.length, source.name)}</h2>
          <p className="small muted">{p.intro}</p>
        </div>
      </div>
      <ul className="people-list">
        {items.map((i) => (
          <li key={i.id}>
            <label>
              <input
                type="checkbox"
                checked={!off.includes(i.id)}
                onChange={(e) => setOff((o) => (e.target.checked ? o.filter((x) => x !== i.id) : [...o, i.id]))}
              />
              <span className="people-who">
                <strong>{i.display_name || i.login || i.external_id}</strong>
                <span className="small muted">{i.email}</span>
              </span>
              <span className="small people-account">{p.account(i.link!.login)}</span>
            </label>
          </li>
        ))}
      </ul>
      {confirm.error && (
        <div className="alert alert-error" role="alert">
          {confirm.error.message || t.errors.generic}
        </div>
      )}
      <button className="btn btn-primary" type="button" disabled={!chosen.length || confirm.isPending} onClick={() => confirm.mutate()}>
        {confirm.isPending && <span className="spinner" aria-hidden />}
        {p.confirm(chosen.length)}
      </button>
    </section>
  );
}
