// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api, post } from "../api";
import { t } from "../i18n";
import { formatDate } from "./ui";

/**
 * Radiographie des droits d'une source (ADR-0067) : qui, dans Ragoria, voit réellement chaque
 * document, pourquoi les autres restent invisibles, et le geste qui corrige. Lecture seule, hormis
 * « Relier » un groupe SharePoint, choisi dans l'annuaire lu (jamais un identifiant à taper).
 */

type Audience = { nobody: number; one: number; few: number; many: number };
type Xray = {
  kind: string;
  last_sync_at: string | null;
  documents: number;
  people: number;
  audience: Audience;
  causes: { kind: "uncertain" | "closed" | "unlinked" | "empty_space"; label: string; documents: number }[];
  holders: { kind: "user" | "group" | "space"; name: string; documents: number }[];
  ignored: {
    kind: "sharepoint_group" | "link" | "unknown";
    label: string;
    documents: number;
    group?: string;
    suggestion?: { id: string; name: string } | null;
  }[];
  entra_groups: { id: string; name: string }[];
  partial: boolean;
};

const x = t.xray;
const BANDS: (keyof Audience)[] = ["nobody", "one", "few", "many"];

const sentence = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);

export function RightsXray({ sourceId, name, onClose }: { sourceId: string; name: string; onClose: () => void }) {
  const xray = useQuery({
    queryKey: ["xray", sourceId],
    queryFn: () => api<Xray>(`/sources/${sourceId}/xray`),
    refetchInterval: 4000, // une synchronisation en cours se lit en direct : les bandes glissent
  });
  const ref = useRef<HTMLElement>(null);
  const d = xray.data;
  const read = !!d;
  useEffect(() => {
    ref.current?.focus({ preventScroll: true });
  }, []);
  // Amené en haut de l'écran, puis encore une fois quand son contenu lui a donné sa hauteur. Le corps entre accolades :
  // les navigateurs récents renvoient une promesse, que React prendrait pour un nettoyage.
  useEffect(() => {
    ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [read]);

  return (
    <section className="card card-pad xray" aria-label={x.title(name)} ref={ref} tabIndex={-1}>
      <header className="xray-head">
        <div>
          <h2>{x.title(name)}</h2>
          <p className="small muted">{x.intro}</p>
        </div>
        <button className="btn btn-ghost small" type="button" onClick={onClose}>
          {x.close}
        </button>
      </header>
      {xray.isPending && <div className="xray-film is-loading" aria-hidden="true" />}
      {xray.error && (
        <div className="alert alert-error" role="alert">
          {(xray.error as Error).message}
        </div>
      )}
      {d && d.documents === 0 && <p className="muted">{x.empty}</p>}
      {d && d.documents > 0 && <Plate d={d} sourceId={sourceId} />}
    </section>
  );
}

function Plate({ d, sourceId }: { d: Xray; sourceId: string }) {
  const hidden = d.audience.nobody;
  return (
    <>
      <p className="xray-verdict">
        {hidden === 0 ? x.allVisible(d.documents) : x.verdict(d.documents, hidden)}
        <span className="small muted"> · {x.people(d.people)}</span>
      </p>
      <div className="xray-film" role="img" aria-label={BANDS.map((b) => `${x.band[b]} : ${d.audience[b]}`).join(", ")}>
        {BANDS.map((b, i) =>
          d.audience[b] > 0 ? (
            <span
              key={b}
              className={`xray-seg xray-${b}`}
              style={{ flexGrow: d.audience[b], animationDelay: `${0.55 + i * 0.08}s` }}
              title={`${x.band[b]} : ${d.audience[b]}`}
            />
          ) : null,
        )}
        <span className="xray-scan" aria-hidden="true" />
      </div>
      <ul className="xray-legend small">
        {BANDS.map((b) => (
          <li key={b}>
            <i className={`xray-dot xray-${b}`} aria-hidden="true" />
            {x.band[b]} <strong>{d.audience[b]}</strong>
          </li>
        ))}
      </ul>

      {d.causes.length > 0 && (
        <div className="xray-block">
          <h3>{x.whyTitle(hidden)}</h3>
          <ul className="xray-list">
            {d.causes.map((c) => (
              <li key={c.kind + c.label}>
                <span className="xray-count">{c.documents}</span>
                <div>
                  <strong>{c.kind === "unlinked" ? x.unlinked : sentence(c.label)}</strong>
                  <p className="small muted">{x.causeHelp[c.kind]}</p>
                  {c.kind === "empty_space" && (
                    <Link className="btn small" to="/administration?onglet=espaces">
                      {x.grantSpace}
                    </Link>
                  )}
                  {c.kind === "unlinked" && d.holders.length > 0 && (
                    <>
                      <ul className="xray-chips">
                        {d.holders.map((h) => (
                          <li key={h.kind + h.name} className="chip" title={x.holderKind[h.kind]}>
                            <span aria-hidden="true">{h.kind === "user" ? "◦" : h.kind === "group" ? "◎" : "▢"}</span> {h.name}
                            <span className="muted"> · {h.documents}</span>
                          </li>
                        ))}
                      </ul>
                      <Link className="btn small" to="/administration?onglet=correspondances">
                        {x.linkAccounts}
                      </Link>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {d.ignored.length > 0 && (
        <div className="xray-block">
          <h3>{x.ignoredTitle}</h3>
          <p className="small muted">{x.ignoredIntro}</p>
          <ul className="xray-list">
            {d.ignored.map((i) => (
              <li key={i.kind + i.label}>
                <span className="xray-count">{i.documents}</span>
                <div>
                  <strong>{i.label}</strong>
                  <p className="small muted">{i.kind === "sharepoint_group" ? x.spHelp : i.kind === "link" ? x.linkHelp : x.unknownHelp}</p>
                  {i.kind === "sharepoint_group" && i.group && d.entra_groups.length > 0 && (
                    <GroupLink sourceId={sourceId} group={i.group} suggestion={i.suggestion ?? null} options={d.entra_groups} />
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="small muted xray-foot">
        {d.last_sync_at ? x.foot(formatDate(d.last_sync_at, true)) : x.footNever}
        {d.partial && ` ${x.partial}`}
      </p>
    </>
  );
}

function GroupLink({
  sourceId,
  group,
  suggestion,
  options,
}: {
  sourceId: string;
  group: string;
  suggestion: { id: string; name: string } | null;
  options: { id: string; name: string }[];
}) {
  const queryClient = useQueryClient();
  const [choice, setChoice] = useState(suggestion?.id ?? "");
  const link = useMutation({
    mutationFn: () => post(`/sources/${sourceId}/site-groups`, { sharepoint_group: group, entra_group_id: choice }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["sources"] }),
  });
  const id = `xg-${group.replace(/\W+/g, "-")}`;
  if (link.isSuccess)
    return (
      <p className="xray-done small" role="status">
        {x.linked(group, options.find((o) => o.id === choice)?.name ?? choice)}
      </p>
    );
  return (
    <div className="xray-link">
      {suggestion && (
        <p className="small xray-suggest">
          <span aria-hidden="true">✦</span> {x.suggestion(suggestion.name)}
        </p>
      )}
      <div className="xray-link-row">
        <label className="visually-hidden" htmlFor={id}>
          {x.chooseGroup(group)}
        </label>
        <select className="input" id={id} value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="">{x.choose}</option>
          {options.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </select>
        <button className="btn btn-primary small" type="button" disabled={!choice || link.isPending} onClick={() => link.mutate()}>
          {x.link}
        </button>
      </div>
      {link.error && (
        <p className="small text-danger" role="alert">
          {(link.error as Error).message}
        </p>
      )}
    </div>
  );
}
