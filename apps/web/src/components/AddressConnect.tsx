// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Collez l'adresse que vous ouvrez tous les jours » (ADR-0113) : Ragoria reconnaît le logiciel et sa version sans
// compte, puis ne demande que ce qui manque. Un seul champ pour la GED, le nuage, la boîte mail et les dossiers.
import { useMutation } from "@tanstack/react-query";
import { Fragment, useEffect, useImperativeHandle, useRef, useState, type FormEvent, type ReactNode, type Ref } from "react";
import { Link } from "react-router";
import { API, post } from "../api";
import { useApproval, type ApprovalFlow } from "../approval";
import { ORG_ADMIN, useAuth } from "../auth";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { ConnectorLogo } from "./Connectors";

const a = t.connectors.address;

export type Found = {
  kind: string | null;
  how?: "password" | "approval" | "agreement" | "personal" | "mail" | "folder";
  address?: string;
  version?: string;
  product?: string;
  /** Le mot de passe voyagerait sans chiffrement (réseau interne seulement, sinon refusé). */
  clear?: boolean;
  /** Coffre M-Files relié au compte de l'entreprise : connexion par lien possible. */
  sso?: boolean;
  vault?: string;
  blocked?: string | null;
  help_url?: string | null;
  reason?: "unknown" | "unreachable" | "local" | "address" | "certificate";
  host?: string;
  /** Adresse du réseau interne ; sinon le serveur est sur Internet et l'empreinte se vérifie avant d'accepter. */
  local?: boolean;
  certificate?: Certificate;
  /** Empreinte du certificat que la personne vient d'accepter : jointe à chaque demande vers ce serveur. */
  trust?: string;
};
export type Certificate = { why: "unknown" | "name" | "expired"; fingerprint: string; names: string[]; issuer: string; until: string | null };
type Vault = { guid: string; name: string };
type Connected = { id: string; created: boolean; name: string; message: string; linked?: boolean };

/** Connecteurs dont l'adresse suffit pour commencer : leur carte du catalogue mène au champ. */
export const BY_ADDRESS = new Set(["alfresco", "mfiles", "webdav"]);
export type AddressHandle = { ask: (kind?: string) => void };

const external = () => (isDesktop() ? {} : { target: "_blank", rel: "noreferrer" });
const nameOf = (kind: string) => (kind === "imap" ? a.mailbox : kind === "local_files" ? a.folder.name : (t.connectors.catalog[kind]?.name ?? t.kinds[kind] ?? kind));

function Failure({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      {error instanceof Error && error.message ? error.message : t.errors.generic}
    </div>
  );
}

function Busy({ on, children }: { on: boolean; children: ReactNode }) {
  return (
    <>
      {on && <span className="spinner" aria-hidden />}
      {children}
    </>
  );
}

/** Alfresco et M-Files : le compte de tous les jours, et c'est tout. Le coffre M-Files se choisit dans une liste. */
function AccountForm({ found, onDone }: { found: Found; onDone: (r: Connected) => void }) {
  const kind = found.kind as "alfresco" | "mfiles";
  const name = nameOf(kind);
  const [vaults, setVaults] = useState<Vault[] | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const connect = useMutation({
    mutationFn: (vault: string) => {
      const f = new FormData(form.current!);
      return post<Connected | { choose: Vault[] }>(`/sources/connect/${kind}`, {
        address: found.address,
        username: String(f.get("username") ?? "").trim(),
        password: String(f.get("password") ?? ""),
        folder: String(f.get("folder") ?? "").trim(),
        vault,
        trust: found.trust ?? "",
        mine: Boolean(f.get("mine")),
      });
    },
    onSuccess: (r) => ("choose" in r ? setVaults(r.choose) : onDone(r)),
  });
  const sso = `${API}/sources/connect/mfiles?${new URLSearchParams({ address: found.address ?? "", vault: found.vault ?? "" })}`;
  return (
    <form
      ref={form}
      className="address-form"
      aria-label={a.connect(name)}
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        connect.mutate("");
      }}
    >
      {found.sso && (
        <div className="address-sso">
          <a className="btn btn-primary" href={sso}>
            {a.sso}
          </a>
          <p className="small muted">{a.ssoOr}</p>
        </div>
      )}
      <p className="small muted">{a.intro[kind]}</p>
      <div className="address-fields">
        <div className="field">
          <label htmlFor="ac-user">{a.username}</label>
          <input className="input" id="ac-user" name="username" required maxLength={320} autoComplete="off" autoCapitalize="none" spellCheck={false} autoFocus={!found.sso} onChange={() => setVaults(null)} />
        </div>
        <div className="field">
          <label htmlFor="ac-password">{a.password}</label>
          <input className="input" id="ac-password" name="password" type="password" required maxLength={1024} autoComplete="new-password" onChange={() => setVaults(null)} />
        </div>
      </div>
      <label className="check">
        <input type="checkbox" name="mine" defaultChecked /> {a.mine}
      </label>
      {kind === "alfresco" && (
        <details className="acc-more">
          <summary>{a.onlyFolder}</summary>
          <div className="field">
            <label htmlFor="ac-folder">{a.folderPath}</label>
            <input className="input" id="ac-folder" name="folder" maxLength={500} spellCheck={false} placeholder="Sites/juridique/documentLibrary/Contrats" />
            <span className="small muted">{a.folderHelp}</span>
          </div>
        </details>
      )}
      {found.clear && <p className="small address-clear">{a.clear}</p>}
      <Failure error={connect.error} />
      {vaults ? (
        <fieldset className="address-vaults">
          <legend>{a.choose}</legend>
          {vaults.map((v) => (
            <button key={v.guid} className="btn" type="button" disabled={connect.isPending} onClick={() => connect.mutate(v.guid)}>
              <Busy on={connect.isPending && connect.variables === v.guid}>{v.name || v.guid}</Busy>
            </button>
          ))}
        </fieldset>
      ) : (
        <button className={`btn ${found.sso ? "" : "btn-primary"}`} type="submit" disabled={connect.isPending}>
          <Busy on={connect.isPending}>{connect.isPending ? a.connecting : a.connect(name)}</Busy>
        </button>
      )}
      <p className="small muted">{a.kept(name)}</p>
      {kind === "mfiles" && <p className="small muted">{a.mfilesNote}</p>}
    </form>
  );
}

/** Certificat signé par l'entreprise (ADR-0114) : montré, jamais accepté tout seul. */
function DoubtfulCertificate({ found, busy, onAccept }: { found: Found; busy: boolean; onAccept: (fingerprint: string) => void }) {
  const c = found.certificate!;
  const k = a.certificate;
  const pairs = c.fingerprint.toUpperCase().match(/.{2}/g) ?? [];
  return (
    <section className="address-found address-cert" aria-label={k.region}>
      <h3>{k.title(found.host ?? "")}</h3>
      <p className="small">{k.why[c.why](c.names.join(", "), found.host ?? "")}</p>
      <dl className="cert-facts">
        {c.names.length > 0 && (
          <div>
            <dt>{k.names}</dt>
            <dd>{c.names.join(", ")}</dd>
          </div>
        )}
        <div>
          <dt>{k.issuer}</dt>
          <dd>{c.issuer || k.self}</dd>
        </div>
        {c.until && (
          <div>
            <dt>{k.until}</dt>
            <dd>{new Date(`${c.until}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}</dd>
          </div>
        )}
        <div>
          <dt>{k.print}</dt>
          <dd className="cert-print">
            {pairs.map((p, i) => (
              <Fragment key={i}>
                {i > 0 && (
                  <>
                    :<wbr />
                  </>
                )}
                {p}
              </Fragment>
            ))}
          </dd>
        </div>
      </dl>
      {!found.local && <p className="small address-clear">{k.online}</p>}
      <button className="btn btn-primary" type="button" disabled={busy} onClick={() => onAccept(c.fingerprint)}>
        <Busy on={busy}>{k.accept}</Busy>
      </button>
      <p className="small muted">{k.only}</p>
    </section>
  );
}

/** Nextcloud : la demande part dès que l'adresse est reconnue, il ne reste qu'un bouton. */
function Approval({ found, onDone }: { found: Found; onDone: (r: Connected) => void }) {
  const [flow, setFlow] = useState<ApprovalFlow | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const start = useMutation({
    mutationFn: () => post<ApprovalFlow>("/sources/connect/nextcloud/start", { address: found.address, trust: found.trust ?? "" }),
    onMutate: () => setFailure(null),
    onSuccess: setFlow,
    onError: setFailure,
  });
  const asked = useRef(false);
  useEffect(() => {
    if (asked.current) return;
    asked.current = true;
    start.mutate();
  }, [start]);
  useApproval<Connected & { state: "waiting" | "connected" }>("/sources/connect/nextcloud/wait", flow, onDone, (e) => {
    setFailure(e);
    setFlow(null);
  });
  return (
    <div className="address-form">
      <p className="small muted">{a.intro.webdav}</p>
      <Failure error={failure} />
      {flow ? (
        <>
          <a className="btn btn-primary" href={flow.login_url} {...external()}>
            {a.approve}
          </a>
          <p className="small acc-waiting" role="status">
            <span className="spinner" aria-hidden /> {a.waiting}
          </p>
        </>
      ) : (
        <button className="btn btn-primary" type="button" disabled={start.isPending} onClick={() => start.mutate()}>
          <Busy on={start.isPending}>{start.isPending ? a.preparing : a.again}</Busy>
        </button>
      )}
    </div>
  );
}

export function AddressConnect({
  ref,
  linkFor,
  onLink,
  onForm,
  onConnected,
}: {
  ref?: Ref<AddressHandle>;
  /** Connexion par lien d'un service en ligne : adresse directe, ou relais (chaîne vide), ou rien. */
  linkFor: (kind: string) => string | null;
  onLink: (kind: string) => void;
  onForm: (kind: string, address?: string) => void;
  onConnected: (text: string) => void;
}) {
  const { can } = useAuth();
  const [value, setValue] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [wanted, setWanted] = useState<string | undefined>();
  const input = useRef<HTMLInputElement>(null);
  const card = useRef<HTMLElement>(null);
  const look = useMutation({ mutationFn: (ask: { address: string; trust?: string }) => post<Found>("/sources/discover", ask), onSuccess: setFound });
  const folder = useMutation({
    mutationFn: (path: string) => post("/desktop/folders", { paths: [path] }),
    onSuccess: () => finish(a.folder.done),
  });
  function reset(keep = "") {
    setFound(null);
    setValue(keep);
    look.reset();
    folder.reset();
  }
  function finish(text: string) {
    reset();
    setWanted(undefined);
    onConnected(text);
  }
  useImperativeHandle(ref, () => ({
    ask: (kind) => {
      reset();
      setWanted(kind);
      card.current?.scrollIntoView({ block: "center", behavior: "smooth" });
      input.current?.focus({ preventScroll: true });
    },
  }));
  const connected = (r: Connected) =>
    finish([r.created ? a.done(r.name) : a.renewed(r.name), r.linked ? a.doneMine : "", found?.how === "password" ? a.donePeople : a.doneTeam].filter(Boolean).join(" "));
  const kind = found?.kind ?? null;
  const link = kind ? linkFor(kind) : null;
  const version = found?.version ? ` ${found.version}` : "";

  return (
    <section ref={card} className="address-card" aria-label={a.region}>
      <form
        className="address-ask"
        onSubmit={(e) => {
          e.preventDefault();
          setFound(null);
          if (value.trim().length > 1) look.mutate({ address: value.trim() });
        }}
      >
        <label className="address-title" htmlFor="address-input">
          {wanted ? a.titleFor(nameOf(wanted)) : a.title}
        </label>
        <div className="address-line">
          <input
            ref={input}
            id="address-input"
            className="input"
            value={value}
            maxLength={2000}
            spellCheck={false}
            autoComplete="off"
            autoCapitalize="none"
            placeholder={a.examples[wanted ?? ""] ?? a.example}
            onChange={(e) => {
              setValue(e.target.value);
              setFound(null);
            }}
          />
          <button className="btn btn-primary" type="submit" disabled={look.isPending || value.trim().length < 2}>
            <Busy on={look.isPending}>{look.isPending ? a.looking : a.look}</Busy>
          </button>
        </div>
        {!found && !look.isPending && <p className="small muted">{a.help}</p>}
      </form>
      <Failure error={look.error} />
      {found?.certificate && !kind && <DoubtfulCertificate found={found} busy={look.isPending} onAccept={(trust) => look.mutate({ address: value.trim(), trust })} />}
      {found && !kind && !found.certificate && (
        <p className="alert alert-warn" role="status">
          {a.nothing[found.reason ?? "unknown"]!(found.host ?? "")}
        </p>
      )}
      {found && kind && (
        <div className="address-found" key={`${kind}-${found.address}`}>
          <div className="address-product" role="status">
            <ConnectorLogo kind={kind} />
            <div>
              <strong>{a.recognized(`${kind === "webdav" ? (found.product ?? nameOf(kind)) : nameOf(kind)}${version}`)}</strong>
              <div className="small muted address-where">{found.address}</div>
            </div>
          </div>
          {found.how === "password" && <AccountForm found={found} onDone={connected} />}
          {found.how === "approval" && <Approval found={found} onDone={connected} />}
          {found.how === "agreement" && (
            <div className="address-form">
              <p className="small muted">{link === null ? a.agreementForm(nameOf(kind)) : a.agreement(nameOf(kind))}</p>
              {link ? (
                <a className="btn btn-primary" href={link}>
                  {a.agree}
                </a>
              ) : link === "" ? (
                <button className="btn btn-primary" type="button" onClick={() => onLink(kind)}>
                  {a.agree}
                </button>
              ) : (
                <button className="btn btn-primary" type="button" onClick={() => onForm(kind)}>
                  {a.openForm}
                </button>
              )}
            </div>
          )}
          {found.how === "personal" && (
            <div className="address-form">
              <p className="small muted">{a.personal(nameOf(kind))}</p>
              <Link className="btn btn-primary" to="/parametres?section=connecteurs">
                {a.openMine}
              </Link>
            </div>
          )}
          {found.how === "mail" && (
            <div className="address-form">
              {found.blocked ? (
                <p className="small muted">
                  {found.blocked}
                  {found.help_url && (
                    <>
                      {" "}
                      <a href={found.help_url} {...external()}>
                        {t.accounts.mail.why}
                      </a>
                    </>
                  )}
                </p>
              ) : (
                <p className="small muted">{a.mail}</p>
              )}
              <div className="row-actions start">
                {!found.blocked && (
                  <button className="btn btn-primary" type="button" onClick={() => onForm("imap", found.address)}>
                    {a.mailTeam}
                  </button>
                )}
                <Link className={`btn ${found.blocked ? "btn-primary" : ""}`} to="/parametres?section=connecteurs">
                  {a.mailMine}
                </Link>
              </div>
            </div>
          )}
          {found.how === "folder" && (
            <div className="address-form">
              <p className="small muted">{isDesktop() ? a.folder.intro : a.folder.introServer}</p>
              <Failure error={folder.error} />
              {isDesktop() && can(...ORG_ADMIN) ? (
                <button className="btn btn-primary" type="button" disabled={folder.isPending} onClick={() => folder.mutate(found.address!)}>
                  <Busy on={folder.isPending}>{a.folder.read}</Busy>
                </button>
              ) : (
                <button className="btn btn-primary" type="button" onClick={() => onForm("local_files", found.address)}>
                  {a.openForm}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
