// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { PageHead } from "../components/PageHead";
import { MoreMenu } from "../components/MoreMenu";
import { IconEdit, IconEye, IconPlug, IconPower, IconRefresh, IconTrash } from "../components/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { API, api, del, post } from "../api";
import { formatDate, Status } from "../components/ui";
import { t } from "../i18n";
import { RightsXray } from "../components/RightsXray";
import { MyFolders } from "../components/MyFolders";
import { CATALOG, ConnectorCard, ConnectorRibbon, FreshLogo, ribbonLive } from "../components/Connectors";
import { AddressConnect, BY_ADDRESS, type AddressHandle } from "../components/AddressConnect";
import { KnownPeople } from "../components/KnownPeople";
import { SourceForm, type SourceKind } from "./SourceForm";
import { ORG_ADMIN, useAuth } from "../auth";
import { isAndroidApp } from "../android";
import { canComeBack, FOR_ALL, useOneClick, useServices } from "../oneclick";

type Source = {
  id: string;
  name: string;
  kind: string;
  status: string;
  enabled: boolean;
  last_sync_at: string | null;
  cadence_minutes: number | null;
  /** Disque débranché, dossier soudain vide : rien n'est oublié, Ragoria réessaie tout seul (ADR-0095). */
  waiting: string | null;
  documents: number;
  errors: number;
  /** Personnes reconnues par leur adresse, en attente d'un administrateur (ADR-0113). */
  to_confirm?: number;
};

const s = t.sources;

const NEW_FORMS = new Set(["new", "new-drive", "new-m365", "new-notion", "new-slack", "new-mfiles", "new-imap", "new-webdav"]);

/** Retour d'une connexion par lien (ADR-0071) : « /connecteurs?connexion=ok&service=notion&source=… ». */
type Back = { reason: string; service: string; source: string | null; channels: string | null };

function backText(b: Back): { tone: "ok" | "error" | "warn"; text: string } {
  const c = t.connectors.back;
  const kind = b.service === "google_workspace" ? "google_drive" : b.service;
  const svc = t.connectors.catalog[kind]?.name ?? "Ce service";
  // Slack : l'application ne lit que les canaux où elle est invitée ; aucun encore → le dire, avec la commande.
  if (b.service === "slack" && (b.reason === "ok" || b.reason === "updated") && b.channels === "0") {
    return { tone: "warn", text: `${b.reason === "ok" ? c.ok(svc) : c.updated(svc)} ${c.slackNone}` };
  }
  switch (b.reason) {
    case "ok":
      return { tone: "ok", text: c.ok(svc) };
    case "updated":
      return { tone: "ok", text: c.updated(svc) };
    case "expired":
      return { tone: "warn", text: c.expired };
    case "refused":
      return { tone: "warn", text: c.refused(svc) };
    case "pending":
      return { tone: "warn", text: c.pending };
    case "admin":
      return { tone: "warn", text: c.admin(svc) };
    case "scope":
      return { tone: "warn", text: c.scope(svc) };
    case "unverified":
      return { tone: "error", text: c.unverified };
    case "empty":
      return { tone: "warn", text: c.empty(svc) };
    case "nooauth":
      return { tone: "warn", text: c.mfilesNoOauth };
    case "unreachable":
      return { tone: "error", text: c.mfilesUnreachable };
    case "address":
    case "vault":
      return { tone: "error", text: c.mfilesAddress };
    case "offline":
      return { tone: "warn", text: c.mfilesOffline };
    default:
      return { tone: "error", text: c.error(svc) };
  }
}

export function Sources() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: "ok" | "error" | "warn"; text: string } | null>(null);
  const [form, setForm] = useState<"new" | "new-drive" | "new-m365" | "new-notion" | string | null>(null); // nouvelle source ou identifiant modifié
  // Ouvrir ou fermer un formulaire change toute la page : on repart du haut, là où sont le message et la nouvelle source.
  const page = useRef<HTMLDivElement>(null);
  const shownForm = useRef(form);
  useLayoutEffect(() => {
    if (shownForm.current === form) return;
    shownForm.current = form;
    page.current?.scrollIntoView({ block: "start" });
  }, [form]);
  const [start, setStart] = useState<string | undefined>(); // adresse déjà collée, reprise par le formulaire
  const address = useRef<AddressHandle>(null);
  function openForm(kind: string, value?: string) {
    setStart(value);
    setForm(CATALOG.find((e) => e.kind === kind)?.form ?? null);
  }
  const [xray, setXray] = useState<Source | null>(null); // radiographie des droits ouverte (ADR-0067)
  // « /connecteurs?ajouter=notion » (depuis Paramètres) : ouvre directement le formulaire de ce connecteur.
  const [params, setParams] = useSearchParams();
  const wanted = params.get("ajouter");
  const [back, setBack] = useState<Back | null>(null);
  const reason = params.get("connexion");
  useEffect(() => {
    if (!reason) return;
    setBack({ reason, service: params.get("service") ?? "", source: params.get("source"), channels: params.get("canaux") });
    setParams({}, { replace: true }); // l'adresse redevient propre : recharger ne rejoue pas le message
  }, [reason, params, setParams]);
  const links = useQuery({
    queryKey: ["sources-connect"],
    queryFn: () => api<{ items: { kind: string; available: boolean }[]; possible?: boolean }>("/sources/connect"),
    staleTime: 60_000,
  });
  // Application Android : la page du service s'ouvre dans le navigateur, sans le cookie de départ
  // posé dans l'application ; le retour échouerait. La connexion par lien se fait donc dans Chrome.
  const inApp = isAndroidApp();
  // M-Files : l'adresse du serveur se tape d'abord, dans le formulaire (pas de lien direct sur la carte).
  const ready = links.data?.items.filter((i) => i.available && i.kind !== "mfiles").map((i) => i.kind) ?? [];
  const linkable = new Set(inApp ? [] : ready);
  const { can } = useAuth();
  // Service sans application propre à l'organisation : celle d'Archivexa sert, sans rien à déclarer (ADR-0096).
  const services = useServices();
  const quick = useOneClick();
  const shared = new Set((canComeBack() ? services.data?.organisation : [])?.filter((x) => x.available).map((x) => x.id));
  const relayed = (kind: string) => (!linkable.has(kind) && shared.has(FOR_ALL[kind] ?? "") ? FOR_ALL[kind] : null);
  // Ni l'une ni l'autre : l'administrateur de l'organisation sait où déclarer l'application du service.
  const setup =
    !!links.data?.possible && can(...ORG_ADMIN) && links.data.items.some((i) => !i.available && i.kind !== "mfiles" && !relayed(i.kind));
  useEffect(() => {
    const entry = CATALOG.find((e) => e.kind === wanted && e.form);
    if (entry) {
      if (BY_ADDRESS.has(entry.kind)) address.current?.ask(entry.kind);
      else setForm(entry.form);
      setParams({}, { replace: true });
    }
  }, [wanted, setParams]);
  const sources = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ items: Source[]; local_roots: string[] }>("/sources"),
    refetchInterval: 5000, // l'avancement des synchronisations apparaît sans recharger
  });
  const counts: Record<string, number> = {};
  for (const src of sources.data?.items ?? []) counts[src.kind] = (counts[src.kind] ?? 0) + 1;

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["sources"] }),
      queryClient.invalidateQueries({ queryKey: ["indexing"] }),
    ]);
  const action = useMutation({
    mutationFn: async ({ src, kind }: { src: Source; kind: "sync" | "test" | "toggle" | "remove" }) => {
      if (kind === "sync") {
        const r = await post<{ already_queued: boolean }>(`/sources/${src.id}/sync`);
        return { tone: "ok" as const, text: r.already_queued ? s.syncAlready : s.syncQueued };
      }
      if (kind === "test") {
        const r = await post<{ ok: boolean; message: string }>(`/sources/${src.id}/test`);
        return { tone: r.ok ? ("ok" as const) : ("error" as const), text: `${src.name} : ${r.message}` };
      }
      if (kind === "toggle") {
        await post(`/sources/${src.id}/${src.enabled ? "disable" : "enable"}`);
        return null;
      }
      await del(`/sources/${src.id}`);
      return null;
    },
    onSuccess: (n) => {
      setNotice(n);
      void refresh();
    },
    onError: (e: Error) => setNotice({ tone: "error", text: e.message || t.errors.generic }),
  });

  // Une fois des sources reliées, ce qu'on a déjà passe avant le catalogue (sur téléphone, il fallait
  // dérouler tout le catalogue pour retrouver ses propres sources).
  const hasSources = form === null && (sources.data?.items.length ?? 0) > 0;
  // Le résultat d'un geste se voit toujours. À la toute première source, le catalogue le poussait hors de l'écran,
  // puis passait dessous une fois la liste arrivée : d'où le second passage quand la page change d'ordre.
  const said = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = said.current?.getBoundingClientRect();
    if (box && (box.top < 72 || box.bottom > window.innerHeight)) said.current!.scrollIntoView({ block: "center" });
  }, [notice, hasSources]);
  return (
    <div ref={page} className={`page sources-page${hasSources ? " has-sources" : ""}`}>
      <PageHead title={s.title} intro={s.intro} />
      {form === null && (
        <AddressConnect
          ref={address}
          linkFor={(kind) => (linkable.has(kind) ? `${API}/sources/connect/${kind}` : relayed(kind) ? "" : null)}
          onLink={(kind) => void quick.start(relayed(kind)!)}
          onForm={openForm}
          onConnected={(text) => {
            setBack(null);
            setNotice({ tone: "ok", text });
            void refresh();
          }}
        />
      )}
      {form === null &&
        can(...ORG_ADMIN) &&
        sources.data?.items
          .filter((x) => (x.to_confirm ?? 0) > 0)
          .map((x) => <KnownPeople key={x.id} source={{ ...x, to_confirm: x.to_confirm! }} onDone={(text) => setNotice({ tone: "ok", text })} />)}
      {form === null && <ConnectorRibbon counts={counts} live={ribbonLive(sources.data?.items ?? [])} />}
      {form === null && <MyFolders place="connecteurs" />}
      {form === null && (
        <section className="connector-catalog" aria-labelledby="catalog-title">
          <div className="connector-catalog-head">
            <h2 id="catalog-title">{t.connectors.catalogTitle}</h2>
            <p className="small muted">{t.connectors.catalogIntro}</p>
          </div>
          <div className="connector-grid">
            {CATALOG.map((entry, i) => (
              <ConnectorCard
                key={entry.kind}
                entry={entry}
                index={i}
                connected={counts[entry.kind] ?? 0}
                onAdd={entry.form && entry.kind !== "alfresco" ? () => openForm(entry.kind) : undefined}
                onAddress={BY_ADDRESS.has(entry.kind) ? () => address.current?.ask(entry.kind) : undefined}
                link={linkable.has(entry.kind) ? `${API}/sources/connect/${entry.kind}` : undefined}
                onLink={relayed(entry.kind) ? () => void quick.start(relayed(entry.kind)!) : undefined}
                busy={quick.pending !== null && quick.pending === relayed(entry.kind)}
              />
            ))}
          </div>
          {quick.waiting && (
            <div className="acc-wait" role="status">
              <span className="spinner" aria-hidden />
              <p className="small">{t.connectors.back.waiting}</p>
              <button className="btn btn-ghost small" type="button" onClick={quick.cancel}>
                {t.common.cancel}
              </button>
            </div>
          )}
          {quick.error && (
            <div className="alert alert-error" role="alert">
              {quick.error}
            </div>
          )}
          {inApp && ready.length > 0 && (
            <p className="small muted connect-setup">{t.connectors.inApp(`${window.location.origin}/connecteurs`)}</p>
          )}
          {setup && (
            <p className="small muted connect-setup">
              {t.connectors.setupHint}{" "}
              <Link to="/administration?onglet=connexion&reglage=connecteurs-lien">{t.connectors.setupLink}</Link>
            </p>
          )}
        </section>
      )}
      {form !== null && (
        <SourceForm
          key={form}
          sourceId={NEW_FORMS.has(form) ? null : form}
          kind={CATALOG.find((e) => e.form === form)?.kind as SourceKind | undefined}
          allowedRoots={sources.data?.local_roots ?? []}
          start={start}
          onCancel={() => setForm(null)}
          onDone={(text) => {
            setForm(null);
            setBack(null);
            setNotice({ tone: "ok", text });
            void refresh();
          }}
        />
      )}
      {back && form === null && (
        <div className={`alert alert-${backText(back).tone} connect-back`} role="status">
          <p>
            {backText(back).text}
            {back.service === "notion" && back.reason === "ok" && <> {t.connectors.back.notionClosed}</>}
            {back.service === "slack" && back.channels && back.channels !== "0" && <> {t.connectors.back.slackSome(Number(back.channels))}</>}
          </p>
          <div className="row-actions">
            {back.service === "notion" && back.source && (back.reason === "ok" || back.reason === "updated") && (
              <button className="btn small" type="button" onClick={() => setForm(back.source)}>
                {t.connectors.back.notionOpen}
              </button>
            )}
            <button className="btn btn-ghost small" type="button" onClick={() => setBack(null)}>
              {t.connectors.back.dismiss}
            </button>
          </div>
        </div>
      )}
      {notice && (
        <div ref={said} className={`alert alert-${notice.tone}`} role="status">
          {notice.text}
        </div>
      )}
      <div className="connected-head">
        <h2>{t.connectors.connectedTitle}</h2>
        <p className="small muted">{t.connectors.freshLegend}</p>
      </div>
      <div className="card table-wrap connected-table">
        <table className="table">
          <thead>
            <tr>
              <th>{s.name}</th>
              <th>{s.status}</th>
              <th className="num">{s.documents}</th>
              <th className="num">{s.errors}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {sources.data?.items.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  {s.empty}
                </td>
              </tr>
            )}
            {sources.data?.items.map((src) => (
              <tr key={src.id} className={back?.source === src.id ? "is-arrived" : undefined}>
                <td>
                  <div className="source-name">
                    <FreshLogo kind={src.kind} lastSync={src.last_sync_at} status={src.enabled ? src.status : "disabled"} cadence={src.cadence_minutes} />
                    <div>
                      <strong>{src.name}</strong>
                      <div className="small muted">{t.kinds[src.kind] ?? src.kind}</div>
                      {!src.enabled && <div className="small muted">{s.disabledNote}</div>}
                      {src.enabled && src.waiting && <div className="small source-waiting">{src.waiting}</div>}
                    </div>
                  </div>
                </td>
                <td>
                  <Status value={!src.enabled ? "disabled" : src.status === "active" && src.waiting ? "halted" : src.status} />
                  <div className="small muted sync-date" title={s.lastSync}>
                    {src.last_sync_at ? formatDate(src.last_sync_at, true) : s.never}
                  </div>
                </td>
                <td className="num">
                  <Link to={`/documents?source=${src.id}`}>{src.documents}</Link>
                </td>
                <td className="num">
                  {src.errors > 0 ? <Link to={`/documents?source=${src.id}&status=failed`}>{src.errors}</Link> : 0}
                </td>
                <td>
                  <div className="row-actions source-actions">
                    <button className="btn small" type="button" disabled={!src.enabled || action.isPending} onClick={() => action.mutate({ src, kind: "sync" })}>
                      <IconRefresh />
                      {s.sync}
                    </button>
                    <MoreMenu
                      label={src.name}
                      items={[
                        { label: s.edit, icon: <IconEdit />, onSelect: () => setForm(src.id) },
                        src.kind !== "user_upload" && { label: t.xray.open, icon: <IconEye />, onSelect: () => setXray(xray?.id === src.id ? null : src) },
                        { label: s.test, icon: <IconPlug />, disabled: action.isPending, onSelect: () => action.mutate({ src, kind: "test" }) },
                        { label: src.enabled ? s.disable : s.enable, icon: <IconPower />, disabled: action.isPending, onSelect: () => action.mutate({ src, kind: "toggle" }) },
                        {
                          label: s.remove,
                          icon: <IconTrash />,
                          danger: true,
                          disabled: action.isPending,
                          onSelect: () => window.confirm(s.confirmRemove(src.name)) && action.mutate({ src, kind: "remove" }),
                        },
                      ]}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {xray && <RightsXray key={xray.id} sourceId={xray.id} name={xray.name} onClose={() => setXray(null)} />}
    </div>
  );
}
