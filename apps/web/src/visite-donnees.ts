// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Données de la visite (ADR-0115) : une entreprise inventée. Personnes, dossiers et chiffres sont fictifs ;
// rien ne vient d'un serveur ni d'un client. Les dates suivent le jour de la visite.
import type { Me } from "./api";
import type { Data as AssistanceData } from "./assistance";

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;
const now = Date.now();
const ago = (ms: number) => new Date(now - ms).toISOString();
const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

const ORG = "Société Exemple";
const BASE = "https://ragoria.exemple.test";

type Person = { login: string; name: string; roles: string[]; status?: string };
const PEOPLE: Person[] = [
  { login: "a.diallo", name: "Awa Diallo", roles: ["org_admin", "user"] },
  { login: "y.kouassi", name: "Yao Kouassi", roles: ["doc_admin", "user"] },
  { login: "a.mensah", name: "Alice Mensah", roles: ["user"] },
  { login: "c.ahouansou", name: "Chloé Ahouansou", roles: ["user"] },
  { login: "d.sossou", name: "David Sossou", roles: ["user"] },
  { login: "g.adjovi", name: "Grâce Adjovi", roles: ["user"] },
  { login: "n.bello", name: "Nadia Bello", roles: ["auditor"] },
  { login: "m.tossou", name: "Marc Tossou", roles: ["user"], status: "disabled" },
];
const users = PEOPLE.map((p, i) => ({
  id: id(100 + i), login: p.login, display_name: p.name, status: p.status ?? "active", roles: p.roles, managed_by: null, sso: false,
}));
const uid = (login: string) => users.find((u) => u.login === login)!.id;

const groups = [
  { id: id(201), name: "Direction", members: ["a.diallo", "y.kouassi"] },
  { id: id(202), name: "Comptabilité", members: ["a.mensah", "y.kouassi"] },
  { id: id(203), name: "Ressources humaines", members: ["c.ahouansou"] },
  { id: id(204), name: "Commercial", members: ["d.sossou", "g.adjovi", "a.mensah"] },
].map((g) => ({ ...g, members: g.members.map(uid), managed_by: null }));

/** Heures de bureau : on remonte de jour ouvré en jour ouvré, entre 8 h et 18 h (heure du visiteur). */
function* office(step: number) {
  const at = new Date(now - 4 * MIN);
  for (;;) {
    if (at.getHours() < 8) at.setTime(new Date(at).setHours(0, 0, 0, 0) - 6 * HOUR - 7 * MIN);
    else if (at.getHours() >= 18) at.setHours(17, 53);
    else if (at.getDay() % 6 === 0) at.setTime(at.getTime() - DAY);
    else {
      yield at.toISOString();
      at.setTime(at.getTime() - step);
    }
  }
}
const take = (step: number, n: number) => {
  const clock = office(step);
  return Array.from({ length: n }, () => clock.next().value as string);
};

const YEAR = new Date(now).getFullYear();
/** Les douze derniers mois, le plus récent d'abord : « novembre 2026 ». */
const MONTHS = Array.from({ length: 12 }, (_, i) =>
  new Date(YEAR, new Date(now).getMonth() - 1 - i, 1).toLocaleDateString("fr-FR", { month: "long", year: "numeric" }),
);
const CLIENTS = ["Atlas", "Baobab", "Horizon", "Lagune", "Savane", "Zénith"];
const SUPPLIERS = ["Imprimerie du Port", "Énergie Plus", "Transports Nova"];

type Seed = { title: string; ext: string; pages: number };
const pdf = (title: string, pages = 3): Seed => ({ title, ext: "pdf", pages });
const SEEDS: Record<number, Seed[]> = {
  301: CLIENTS.flatMap((c) => [
    pdf(`Contrat de prestation - ${c}`, 12), pdf(`Avenant n° 1 - ${c}`, 2), { title: `Proposition commerciale - ${c}`, ext: "docx", pages: 8 },
    { title: `Suivi du dossier - ${c}`, ext: "xlsx", pages: 1 }, pdf(`Compte rendu de réunion - ${c}`), pdf(`Bon de commande - ${c}`, 1),
  ]),
  302: [
    ...["troisième", "deuxième", "premier"].map((x) => pdf(`Procès-verbal du conseil, ${x} trimestre`, 6)),
    { title: `Budget ${YEAR}`, ext: "xlsx", pages: 4 }, { title: `Budget ${YEAR + 1}, projet`, ext: "xlsx", pages: 4 },
    { title: "Présentation aux associés", ext: "pptx", pages: 18 }, pdf("Statuts de la société", 22), pdf("Bail du siège", 14),
    pdf("Police d'assurance des locaux", 31), { title: "Organigramme", ext: "png", pages: 1 },
  ],
  303: [
    ...MONTHS.flatMap((m) => SUPPLIERS.map((s) => pdf(`Facture ${s} - ${m}`, 1))),
    ...MONTHS.map((m) => ({ title: `Rapprochement bancaire - ${m}`, ext: "xlsx", pages: 2 })),
    pdf("Règlement intérieur", 9), pdf("Charte informatique", 5), { title: "Modèle de contrat de travail", ext: "docx", pages: 6 },
    { title: "logo", ext: "png", pages: 1 }, pdf("scan0042", 2),
  ],
  304: CLIENTS.flatMap((c) => [
    { title: `Demande de devis - ${c}`, ext: "eml", pages: 1 }, { title: `Re: échéance de paiement - ${c}`, ext: "eml", pages: 1 },
  ]),
};

const sourceSeeds = [
  { n: 301, name: "Dossiers clients", kind: "alfresco", space: 401, minutes: 12, confirm: 2 },
  { n: 302, name: "Espace Direction", kind: "webdav", space: 402, minutes: 26, confirm: 0 },
  { n: 303, name: "Serveur du bureau", kind: "local_files", space: 403, minutes: 41, confirm: 0 },
  { n: 304, name: "Boîte contact", kind: "imap", space: 401, minutes: 8, confirm: 0 },
];

const stamps = take(3 * HOUR + 11 * MIN, 60);
const documents = sourceSeeds.flatMap((s) =>
  SEEDS[s.n].map((d, i) => {
    const picture = d.ext === "png";
    const broken = d.title === "scan0042";
    const status = picture ? "excluded" : broken ? "failed" : d.title.startsWith("Police") ? "indexed_with_warning" : "indexed";
    return {
      id: id(s.n * 1000 + i), title: d.title, filename: `${d.title}.${d.ext}`, extension: d.ext, status,
      status_detail: picture ? "image sans texte lisible (photo, logo ou écriture à la main)" : broken ? "fichier protégé par un mot de passe" : null,
      acl_status: "complete", access_key_count: s.n === 302 ? 2 : 4, deny_key_count: 0, excluded: false,
      source_modified_at: stamps[i]!, source_version: "1", updated_at: stamps[i]!,
      source_id: id(s.n), source: s.name, chunk_count: status.startsWith("indexed") ? d.pages * 2 : 0, pages: d.pages,
    };
  }),
).sort((a, b) => b.updated_at.localeCompare(a.updated_at));

const count = (list: { status: string }[]) => list.reduce<Record<string, number>>((n, d) => ({ ...n, [d.status]: (n[d.status] ?? 0) + 1 }), {});
const byStatus = count(documents);
const failed = documents.filter((d) => d.status === "failed");
const indexed = documents.filter((d) => d.status.startsWith("indexed")).length;

const sources = sourceSeeds.map((s) => {
  const own = documents.filter((d) => d.source_id === id(s.n));
  return {
    id: id(s.n), name: s.name, kind: s.kind, status: "active", enabled: true, last_sync_at: ago(s.minutes * MIN), cadence_minutes: null, waiting: null,
    documents: own.length, errors: own.filter((d) => d.status === "failed").length, to_confirm: s.confirm, inherit_space_access: s.kind === "local_files",
    space_id: id(s.space), rename_enabled: s.n === 303, naming_rule_id: s.n === 303 ? id(501) : null, library: false,
  };
});

const grant = (g: number) => ({ principal_type: "group", principal_id: id(g), name: groups.find((x) => x.id === id(g))!.name });
const spaces = [
  { id: id(401), name: "Clients", description: "Contrats, commandes et échanges avec les clients", kind: "client", sources: 2, grants: [grant(201), grant(204)] },
  { id: id(402), name: "Direction", description: "Conseil, budget, assurances", kind: "equipe", sources: 1, grants: [grant(201)] },
  { id: id(403), name: "Comptabilité", description: "Factures et rapprochements", kind: "equipe", sources: 1, grants: [grant(201), grant(202)] },
];

const person = (n: number, login: string, linked: "yes" | "check" | "no") => {
  const p = PEOPLE.find((x) => x.login === login)!;
  return {
    id: id(n), kind: "user", external_id: login, display_name: p.name, login, email: `${login}@exemple.test`, memberships: 1,
    link: linked === "no" ? null : { user_id: uid(login), login, verified: linked === "yes" },
  };
};
const identities: Record<string, { items: unknown[]; to_confirm: number; unlinked_users: number }> = {
  [id(301)]: {
    items: [
      person(601, "a.diallo", "yes"), person(602, "y.kouassi", "yes"), person(603, "a.mensah", "yes"),
      person(604, "d.sossou", "check"), person(605, "g.adjovi", "check"),
      { id: id(606), kind: "group", external_id: "GROUP_commercial", display_name: "Commercial", login: null, email: null, memberships: 3, link: null },
    ],
    to_confirm: 2, unlinked_users: 0,
  },
  [id(302)]: { items: [person(611, "a.diallo", "yes"), person(612, "y.kouassi", "yes")], to_confirm: 0, unlinked_users: 0 },
};

/** Qui voit réellement quoi. Dossiers clients : quatre fichiers attendent les deux personnes encore à confirmer. */
function xray(source: (typeof sources)[number]) {
  const total = source.documents;
  const nobody = source.to_confirm ? 4 : 0;
  return {
    kind: source.kind, last_sync_at: source.last_sync_at, documents: total, people: users.filter((u) => u.status === "active").length,
    audience: { nobody, one: 0, few: total - nobody, many: 0 },
    causes: nobody ? [{ kind: "unlinked", label: "", documents: nobody }] : [],
    holders: nobody ? [{ kind: "user", name: "David Sossou", documents: 4 }, { kind: "user", name: "Grâce Adjovi", documents: 2 }] : [],
    ignored: [], entra_groups: [], partial: false,
  };
}

type Act = [action: string, login: string, target: string | null, outcome?: string];
const ACTS: Act[] = [
  ["auth.login", "a.diallo", null], ["ai.query", "a.mensah", null], ["document.open", "a.mensah", "document"], ["ai.query", "d.sossou", null],
  ["source.sync", "y.kouassi", "source"], ["document.open_denied", "g.adjovi", "document", "denied"], ["ai.query", "g.adjovi", null],
  ["auth.login", "d.sossou", null], ["task.create", "a.mensah", "task"], ["conversation.export", "d.sossou", null],
  ["identity.confirm", "a.diallo", "identity"], ["space.grants", "a.diallo", "space"], ["auth.login", "g.adjovi", null, "failure"],
  ["user.create", "a.diallo", "user"], ["backup.request", "a.diallo", null], ["ai.query", "c.ahouansou", null],
];
const audit = take(23 * MIN, 96).map((at, i) => {
  const [action, login, target, outcome] = ACTS[i % ACTS.length];
  const p = PEOPLE.find((x) => x.login === login)!;
  return {
    id: 2_000 - i, at, action, outcome: outcome ?? "success", actor: p.name, actor_login: login,
    target_type: target, target_id: null, ip: `192.0.2.${10 + (i % 8)}`, details: {},
  };
});

const fields = [
  { name: "date", kind: "date", description: "Date de la facture", date_format: "AAAA-MM-JJ" },
  { name: "type", kind: "list", description: "Nature du document", values: ["Facture", "Contrat", "Courrier"] },
  { name: "objet", kind: "text", description: "Fournisseur ou sujet", max_length: 60 },
];
const rule = { id: id(501), name: "Date, type, objet", definition: { template: "{date}_{type}_{objet}", fields }, is_default: true };
const proposal = (n: number, old_name: string, date: string, objet: string) => ({
  id: id(700 + n), old_name, proposed_name: `${date}_Facture_${objet}.pdf`, final_name: null, status: "proposed", detail: null,
  fields: [
    { name: "date", value: date, evidence: `Date : ${date.split("-").reverse().join("/")}`, status: "ok", reason: "" },
    { name: "type", value: "Facture", evidence: "FACTURE", status: "ok", reason: "" },
    { name: "objet", value: objet, evidence: objet, status: "ok", reason: "" },
  ],
});
const batch = {
  id: id(701), source_id: id(303), rule: { name: rule.name, template: rule.definition.template },
  proposals: [
    proposal(2, "scan0038.pdf", `${YEAR}-03-14`, "Imprimerie-du-Port"), proposal(3, "facture (2).pdf", `${YEAR}-04-02`, "Energie-Plus"),
    proposal(4, "IMG_2231.pdf", `${YEAR}-04-19`, "Transports-Nova"),
  ],
};

const jobs = take(17 * MIN, 14).map((at, i) => ({
  id: 900 - i, kind: i % 4 === 0 ? "sync_source" : "ingest_document", status: i === 6 ? "failed" : "succeeded", attempts: i === 6 ? 3 : 1, progress: 1,
  last_error: i === 6 ? "fichier protégé par un mot de passe" : null, created_at: at, finished_at: at,
}));
const backups = [1, 2, 3, 4, 5].map((n) => ({
  id: id(800 + n), kind: n === 3 ? "manual" : "scheduled", status: "verified", name: `ragoria-${ago(n * DAY).slice(0, 10)}.dump`,
  size_bytes: (214 - n) * 1_048_576, started_at: ago(n * DAY + 5 * HOUR), finished_at: ago(n * DAY + 5 * HOUR - 3 * MIN), error: null,
}));

const provider = (name: string, extra: object = {}) => ({
  provider: name, enabled: false, client_id: "", has_secret: false, allowed_domains: [], redirect_uri: `${BASE}/api/v1/auth/oauth/${name}/callback`,
  drive_personal: null, jit: null, drive_redirect_uri: null, ...extra,
});

const ONLINE = "IA en ligne Archivexa";
const uploads = { enabled: true, max_documents: 20, max_size_mb: 20, available: true };

/** Compte joué pendant la visite : l'administratrice de l'entreprise fictive. */
const me: Me & { web_search: boolean } = {
  user_id: uid("a.diallo"), login: "a.diallo", display_name: "Awa Diallo", organization: ORG, roles: ["org_admin", "user"], ai_mode: "hybrid", web_search: false, demo: false,
};

/** Assistance (ADR-0136) : l'écran avant l'accord, avec la fiche que l'équipe lirait. */
const assistance: AssistanceData = {
  accord: false, client: ORG, poste: "", envoye: null, echec: null, cause: null, message: null, a_retirer: false, demandes: [],
  contact: { nom: me.display_name, courriel: "contact@exemple.test" },
  apercu: {
    client: ORG,
    poste: { nom: "", forme: "serveur", version: "0.5.0", systeme: "Debian GNU/Linux 12 (bookworm)", coeurs: 8, memoire_go: 31.3, memoire_libre_go: 14.2, disque_libre_go: 169.5,
      installe: ago(153 * DAY), demarre: ago(9 * DAY) },
    pieces: [
      ...(["base", "recherche", "lecture", "ia", "ia_en_ligne", "sources", "sauvegarde", "disque", "memoire"] as const).map((piece) => ({ piece, etat: "ok" as const, code: null })),
      { piece: "ia_locale", etat: "coupe", code: null },
    ],
    documents: { lus: indexed, attente: 0, erreurs: { mot_de_passe: 1, sans_texte: 1 }, sources: Object.fromEntries(sources.map((s) => [s.kind, 1])) },
    ia: { mode: "en_ligne", modele: ONLINE, questions_7j: 96, sans_reponse_7j: 7 },
    sessions: [
      { role: "administrateur", appareil: "ordinateur", systeme: "Windows, Edge", depuis: ago(5 * DAY), vue: ago(4 * MIN) },
      { role: "utilisateur", appareil: "telephone", systeme: "Android 14, Ragoria 0.9.1", depuis: ago(12 * DAY), vue: ago(52 * MIN) },
    ],
    personnes: { comptes: users.length, actives_7j: 6 },
    licence: { numero: "EXEMPLE-2026", utilisateurs: 25, fin: ago(-212 * DAY) },
    sauvegarde: { derniere: backups[0].finished_at, etat: "ok" },
    erreurs: [{ code: "lecture.mot_de_passe", le: ago(2 * DAY), fois: 1 }],
  },
};

const FIXED: Record<string, unknown> = {
  "/auth/me": me,
  "/auth/login-page": { organization: ORG, recovery: { enabled: true, help: null }, oauth: [], sso: null, mail_reset: true },
  "/users": { items: users },
  "/groups": { items: groups },
  "/spaces": { items: spaces },
  "/sources": { items: sources, local_roots: ["/documents"] },
  "/sources/connect": {
    items: [...["notion", "microsoft365", "google_drive", "slack"].map((kind) => ({ kind, available: false })),
      { kind: "mfiles", available: true, needs_address: true, redirect_uri: `${BASE}/api/v1/sources/connect/mfiles/callback` }],
    possible: true,
  },
  "/connexion/services": { personal: [], organisation: [], reason: null },
  "/library": { available: false, documents: 0, size_bytes: 0, state: "absente", ready: 0 },
  "/conversations": { items: [] },
  "/tasks/summary": { open: 0, unseen: 0, overdue: 0 },
  "/indexing": { active: false, scanning: false, running: [], running_count: 0, queued: 0, done: documents.length, failed: failed.length },
  "/me/documents": { ...uploads, formats: ["pdf", "docx", "xlsx", "pptx", "txt"], used: 0, items: [], source_id: null, naming_rule: null },
  "/me/connections": { allowed: true, can_allow: true, max: 8, items: [] },
  "/me/preferences": { longueur: null, presentation: null, ton: null, niveau: null, agent: null },
  "/admin/dashboard": {
    sources: { active: sources.length, error: 0 },
    documents: { by_status: byStatus, total: documents.length, failed: failed.length, library: 0 },
    fragments: documents.reduce((n, d) => n + d.chunk_count, 0),
    jobs: { queued: 0, running: 0, failed_24h: 0 }, services: { postgres: "ok", qdrant: "ok" }, model: { name: ONLINE, locality: "external" }, policy: "hybrid",
    usage_30d: { answers: 412, external: 412, tokens_in: 1_318_000, tokens_out: 164_800 }, feedback_30d: { positive: 57, negative: 4 },
    activity: audit.slice(0, 12),
  },
  "/admin/entretien": {
    documents: indexed, index: { available: true, lost: 0, restoring: 0 },
    failed: { count: failed.length, items: failed.map((d) => ({ id: d.id, title: d.title, reason: d.status_detail })) },
    pending: 0, away: [], last_backup: backups[0].finished_at, disk: { free: 182e9, total: 256e9 }, database_bytes: 68_400_000,
  },
  "/admin/jobs": { items: jobs },
  "/admin/backups": { items: backups },
  "/admin/naming-rules": { items: [rule] },
  "/admin/license": {
    status: "active", license_id: "EXEMPLE-2026", license_type: "server", organization: ORG, expires_at: ago(-212 * DAY), max_users: 25, max_sources: null, features: [],
    usage: { users: users.filter((u) => u.status === "active").length, sources: sources.length },
    history: [{ license_id: "EXEMPLE-2026", license_type: "server", activated_at: ago(153 * DAY), expires_at: ago(-212 * DAY), status: "active" }], verifiable: true,
  },
  "/admin/license/shop": { enabled: false, active_users: 7, next_start: null, pending: null },
  "/admin/assistance": assistance,
  "/admin/assistance/message": { message: null, reponses: [] },
  "/admin/settings": {
    log_question_text: false, context_passages: 8, reconstruction: true, general_knowledge: true,
    installation: { context_passages: 8, retrieval_candidates: 30, rerank_candidates: 20 },
  },
  "/admin/settings/partage": { eteint: false, qui: "admins", liens: [] },
  "/admin/settings/recovery": { enabled: true, help: null },
  "/admin/settings/retention": { conversations_days: 365, audit_days: 730 },
  "/admin/settings/uploads": uploads,
  "/admin/mail": {
    enabled: true, host: "smtp.exemple.test", port: 587, security: "starttls", username: "ragoria@exemple.test", has_password: true,
    from_email: "ragoria@exemple.test", from_name: "Ragoria", active: "organisation", installation: false, available: true,
  },
  "/admin/scim": { enabled: false, base_url: `${BASE}/api/v1/scim/v2`, token: null, managed: { users: 0, groups: 0 } },
  "/admin/auth/providers": {
    items: [
      provider("google", { drive_personal: false, jit: false, drive_redirect_uri: `${BASE}/api/v1/me/google-drive/callback` }), provider("github"),
      provider("oidc", { jit: false, label: "", issuer: "", enforce: false, discovered: false }),
    ],
  },
  "/admin/connect/apps": {
    items: ["notion", "microsoft365", "google_drive", "slack"].map((kind) => ({
      kind, configured: false, origin: null, client_id: null, redirect_uri: `${BASE}/api/v1/sources/connect/${kind}/callback`,
    })),
  },
  "/admin/ai": {
    web_search: { enabled: false, available: true }, masking: { enabled: true, terms: [] }, code_model: null,
    policy: { mode: "hybrid", allow_external_questions: true, allow_external_documents: true, allow_fallback_to_external: false, notify_user_on_external: true },
    providers: [{ id: id(901), kind: "openai_compatible", name: ONLINE, endpoint: null, locality: "external", enabled: true, key_configured: true }],
    models: [{
      id: id(902), provider_id: id(901), name: ONLINE, priority: 10, max_concurrency: 4, enabled: true, available: true, last_checked_at: ago(3 * MIN),
      locality: "external", input_cost_per_mtok: null, output_cost_per_mtok: null,
    }],
    limits: [{ period: "month", max_tokens: 5_000_000, max_cost: null, alert_ratio: 0.8, disable_on_exceed: true }],
    limits_status: [{ period: "month", used_tokens: 1_482_800, used_cost: 0, max_tokens: 5_000_000, max_cost: null, ratio: 0.3, alert: false, exceeded: false }],
    usage_month: [{ model: ONLINE, locality: "external", calls: 412, tokens_in: 1_318_000, tokens_out: 164_800, cost: null }],
    supported_kinds: ["ollama", "openai_compatible", "openai", "gemini", "anthropic", "openrouter", "groq", "mistral", "bedrock"],
  },
  "/admin/ai/choice": {
    choice: "online", models: [{ name: ONLINE, provider: ONLINE, kind: "openai_compatible", locality: "external", this_computer: false }], account: null,
  },
  "/admin/ai/local": { available: false },
  "/admin/api-keys": {
    base_url: `${BASE}/api/public/v1`,
    plan: { plan: "gratuit", name: "Gratuit", monthly_requests: 100, per_minute: 5, max_keys: 2, source: "defaut" },
    usage: { used: 38, limit: 100, remaining: 62, resets_at: ago(-9 * DAY), warning: false }, active_keys: 1,
    items: [{
      id: id(950), name: "Intranet", prefix: "exemple", account: { id: uid("y.kouassi"), name: "Yao Kouassi", active: true }, spaces: [{ id: id(401), name: "Clients" }],
      scopes: [], created_at: ago(41 * DAY), created_by: "Awa Diallo", expires_at: null, last_used_at: ago(3 * HOUR), status: "active", usage_month: { questions: 31, searches: 7 },
    }],
  },
};

function documentPage(q: URLSearchParams) {
  const text = (q.get("q") ?? "").trim().toLowerCase();
  const found = documents.filter(
    (d) =>
      (!text || d.filename.toLowerCase().includes(text)) && (!q.get("source_id") || d.source_id === q.get("source_id")),
  );
  const kept = found.filter((d) => !q.get("status") || d.status === q.get("status"));
  const offset = Number(q.get("offset") ?? 0);
  return { items: kept.slice(offset, offset + Number(q.get("limit") ?? 50)), total: kept.length, by_status: count(found) };
}

function auditPage(q: URLSearchParams) {
  const kept = audit.filter(
    (e) =>
      (!q.get("action") || e.action === q.get("action")) &&
      (!q.get("outcome") || e.outcome === q.get("outcome")) &&
      (!q.get("start") || e.at >= q.get("start")!) &&
      (!q.get("end") || e.at.slice(0, 10) <= q.get("end")!.slice(0, 10)),
  );
  const offset = Number(q.get("offset") ?? 0);
  return { total: kept.length, items: kept.slice(offset, offset + Number(q.get("limit") ?? 100)), actions: [...new Set(audit.map((e) => e.action))].sort() };
}

function documentDetail(key: string) {
  const d = documents.find((x) => x.id === key);
  if (!d) return undefined;
  const source = sources.find((s) => s.id === d.source_id)!;
  return {
    ...d, mime_type: null, size_bytes: d.pages * 84_000, doc_class: null, location: `${source.name} / ${d.filename}`,
    access: { status: "complete", keys: d.access_key_count, deny_keys: 0, reason: null, synced_at: source.last_sync_at },
    versions: [{
      id: d.id, current: true, status: d.status === "failed" ? "failed" : "indexed", chunk_count: d.chunk_count, page_count: d.pages, ocr_engine: null, warnings: [],
      error: d.status === "failed" ? d.status_detail : null, created_at: d.updated_at, pipeline_version: 1,
    }],
  };
}

function sourceDetail(key: string) {
  const s = sources.find((x) => x.id === key);
  const space = spaces.find((x) => x.id === s?.space_id);
  return s && space && {
    id: s.id, name: s.name, kind: s.kind, credentials_configured: true, inherit_space_access: s.inherit_space_access,
    config: s.kind === "local_files" ? { roots: ["/documents"] } : { url: `https://${s.kind}.exemple.test`, address: "contact@exemple.test", username: "lecture-ragoria" }, space: { id: space.id, name: space.name },
    handwriting: { enabled: false, available: false, reason: null },
  };
}

/** Réponse à une lecture ; `undefined` si la visite ne connaît pas cette adresse. */
export function answer(path: string): unknown {
  const [route, search = ""] = path.split("?");
  const q = new URLSearchParams(search);
  if (route in FIXED) return FIXED[route];
  if (route === "/documents") return documentPage(q);
  if (route === "/admin/audit") return auditPage(q);
  if (route === "/renaming/batches") return { items: [{ id: batch.id, created_at: ago(2 * HOUR), applied: 0, total: batch.proposals.length }] };
  const [, family, key, detail] = route.split("/");
  if (family === "documents" && !detail) return documentDetail(key);
  if (family === "renaming" && detail === batch.id) return batch;
  if (family === "sources") {
    if (!detail) return sourceDetail(key);
    if (detail === "identities") return identities[key] ?? { items: [], to_confirm: 0, unlinked_users: 0 };
    const source = sources.find((s) => s.id === key);
    if (detail === "xray" && source) return xray(source);
  }
  return undefined;
}

/** Aperçus que les écrans demandent en POST sans rien écrire ; tout le reste est un geste, retenu. */
export function preview(path: string, body: unknown): unknown {
  if (path !== "/admin/api-keys/reach") return undefined;
  const { account_id, space_ids = [] } = (body ?? {}) as { account_id?: string | null; space_ids?: string[] };
  const seen = spaces.filter((s) => !space_ids.length || space_ids.includes(s.id));
  const total = sources.filter((s) => seen.some((x) => x.id === s.space_id)).reduce((n, s) => n + s.documents, 0);
  const account = users.find((u) => u.id === (account_id ?? me.user_id)) ?? users[0]!;
  return { account: { id: account.id, name: account.display_name }, spaces: seen.map(({ id, name }) => ({ id, name })), documents: total, ready: total, beyond_yours: 0 };
}
