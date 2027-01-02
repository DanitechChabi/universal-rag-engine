// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { BrandWordmark, ThemedLogo } from "../components/ThemedLogo";
import { isDesktop } from "../desktop";
import { AnswerSkeleton } from "../components/Loaders";
import { ThinkingIndicator } from "../components/Thinking";
import { stageOf, type ProgressStep } from "../progress";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type CSSProperties, type FocusEvent, type KeyboardEvent } from "react";
import { Link, useLocation, useSearchParams } from "react-router";
import { api, ApiError, API, raw, RELAY, Unauthenticated } from "../api";
import { myDocumentsQuery, type MyDocumentsData } from "./MyDocuments";
import { DOC_ADMIN, useAuth } from "../auth";
import { agentsQuery, mySpacesQuery, pickableSpaces, scopeLabel, type Agent, type AgentChip, type MySpace } from "../agents";
import { AgentAvatar } from "../components/AgentAvatar";
import { openHref, streamChat, type Analysis, type Citation, type LivrableSummary, type ModelInfo, type VersionRef, type VersionsSummary } from "../chat";
import { MaskedNote, type MaskReport } from "../components/Masking";
import { PageProof } from "../components/PageProof";
import { TableExcerpt } from "../components/TableExcerpt";
import { proofPassages } from "../pageProof";
import { citedPages, highlightProof, reflow, tableProof } from "../proof";
import { citedDocuments, keepsAsking, suggestions, unasked, type DocQuestion, type SuggestedDoc, type Suggestion } from "../suggestions";
import { ecouter, ecouterNatif, lecturePossible, lire, lireStop, micPossible, transcrire, voixSurAppareil, type Arret, type Disponibilite } from "../voice";
import {
  IconAlert,
  IconBot,
  IconFolder,
  IconPlus,
  SPACE_ICONS,
  IconAnchor,
  IconCheck,
  IconChevron,
  IconCopy,
  IconSuggest,
  IconShare,
  IconDownload,
  IconEye,
  IconFile,
  IconLock,
  IconModel,
  IconOpen,
  IconChat,
  IconEdit,
  IconClip,
  IconGlobe,
  IconRefresh,
  IconMic,
  IconSend,
  IconShield,
  IconStop,
  IconThumbDown,
  IconThumbUp,
  IconX,
  IconDeep,
  IconHistory,
  IconCamera,
  IconListen,
  IconUpload,
  IconWebPage,
} from "../components/icons";
import { PaperAlert, PaperCard, UpcomingDeadlines } from "../components/PaperCard";
import { ScanSheet } from "../components/ScanSheet";
import { SiteForm } from "../components/SiteForm";
import { SiteCard, SiteNote } from "../components/SiteNote";
import { readSite, siteNote, type SiteDraft } from "../site";
import { OpenUploads } from "../components/OpenUploads";
import { GettingStarted } from "../components/GettingStarted";
import { LocalAiOffer } from "../components/LocalAiOffer";
import { MyFolders, useFirstFolders } from "../components/MyFolders";
import { Tour, tourSeen } from "../components/Tour";
import { Questions, ReadableDocuments, ready } from "../components/ReadableDocuments";
import { ProductionPreview, RUNNABLE_CODE } from "../components/ProductionPreview";
import { ShareLink } from "../components/ShareLink";
import { WorkshopNotes } from "../components/Workshop";
import { Calculation } from "../components/Calculation";
import { MODES, MODE_ICONS, PRODUCTIONS, isAgentMode, isMode, isProduction, productionFiles, type Mode, type Production, type Task } from "../components/modes";
import { HelpCard } from "../components/HelpCard";
import { indexingQuery } from "../components/Indexing";
import { ActionsCard } from "../components/ActionsCard";
import { t } from "../i18n";
import { french, plainSpaces } from "../typography";
import { type QuotaIA, texteQuota, tonQuota } from "../quota";
import { copyText, Markdown, plainText } from "../markdown";
import { androidBridge, isAndroidApp, nativeScanner, nativeVoice, onAndroidEvent, takePendingScan } from "../android";
import { canShare, shareText } from "../pwa";
import { calcClaims, calcText, type CalcSummary } from "../calcul";
import { useToast } from "../toast";

// « Prendre en photo » : seulement là où un appareil photo se tient dans la main (pas sur un ordinateur de bureau).
const canPhotograph = typeof window !== "undefined" && (window.matchMedia?.("(pointer: coarse)").matches ?? false);

type Turn = {
  key: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  insufficient?: boolean;
  model?: ModelInfo;
  locality?: string | null;
  masking?: MaskReport; // données masquées avant l'IA en ligne (ADR-0117)
  rewritten?: string | null;
  periods?: string[];
  status: "streaming" | "done" | "stopped" | "error";
  error?: string;
  aiDown?: boolean; // aucune IA n'a pu répondre : l'application Windows propose celle de l'ordinateur
  messageId?: string;
  unread?: number;
  refining?: number;
  incomplete?: boolean; // génération arrêtée par la limite de longueur (« done ».reponse_incomplete)
  reworked?: boolean;
  candidates?: number | null;
  feedback?: number | null;
  task?: string | null;
  files?: string[];
  // Recherche web (ADR-0056) : phase en cours, réponse tirée du web, ou recherche sans résultat utile.
  webPhase?: "searching" | "answer";
  webQuery?: { text: string; asked: boolean };
  web?: boolean;
  // Discussion libre (ADR-0058) : réponse générale, documents cités seulement s'ils en parlent.
  discussion?: boolean;
  webIssue?: "indisponible" | "aucun_resultat";
  // Avis du serveur avant la réponse (ADR-0060) : agent indisponible, périmètre vide.
  notices?: { code: string; message: string }[];
  // Recherche approfondie (ADR-0061) : plan (null tant qu'il se prépare), recherches, rédaction.
  deep?: DeepState;
  // Comparaison de versions (ADR-0061) : relevé établi par le serveur.
  versions?: VersionsSummary;
  // Actions suggérées déjà gardées avec la réponse (ADR-0062).
  actionsCount?: number;
  // Étape en cours annoncée par le serveur pendant l'attente (ADR-0080).
  progress?: ProgressStep;
  // Production (ADR-0086) : forme reconnue par le serveur, fichiers proposés sous la réponse.
  livrable?: Production;
  // Atelier de code (ADR-0100) : origine des informations, exemples consultés, défauts restants.
  made?: LivrableSummary;
  // Réponse de connaissance générale, les documents n'en parlant pas (ADR-0089).
  general?: boolean;
  // « Comprendre un papier » (ADR-0090) : papiers dont le relevé s'affiche avec l'explication.
  papers?: string[];
  // Opérations refaites par le serveur, et réponse qu'aucun passage ne confirme (ADR-0103).
  calcul?: CalcSummary;
  unproven?: boolean;
};

type DeepState = { plan: string[] | null; searches: { question: string; trouves: number; done: boolean }[]; writing?: boolean };

/** Démarche gardée avec une réponse (messages.analysis) → état affiché à la réouverture. */
function fromAnalysis(analysis: Analysis | null | undefined): Partial<Turn> {
  if (!analysis) return {};
  if (analysis.type === "versions") return { task: "versions", versions: analysis };
  if (analysis.type === "livrable") return isProduction(analysis.forme) ? { task: analysis.forme, livrable: analysis.forme, made: analysis } : {};
  if (analysis.type === "generale") return { general: true };
  if (analysis.type === "papier") return { task: "papier", papers: analysis.documents };
  if (analysis.type === "calcul") return { calcul: analysis };
  if (analysis.type === "sans_source") return { unproven: true };
  if (analysis.type !== "approfondie") return {}; // démarche d'une version plus récente du serveur
  const searches = analysis.questions.map((q) => ({ ...q, done: true }));
  return { task: "approfondie", deep: { plan: searches.slice(1).map((q) => q.question), searches, writing: true } };
}

const WEB_KEY = "ragoria.recherche-web";
/** Titre d'une conversation qui commence, avant celui du serveur. */
function titleOf(first = "") {
  const site = readSite(first);
  return site ? a.site.conversation(site.name || site.activity || "") : first;
}

const EXAMPLES_KEY = "ragoria.exemples-code";
function readChoice(key: string, byDefault: boolean): boolean {
  try {
    const kept = localStorage.getItem(key);
    return kept === null ? byDefault : kept === "1";
  } catch {
    return byDefault;
  }
}
function keepChoice(key: string, on: boolean) {
  try {
    localStorage.setItem(key, on ? "1" : "0");
  } catch {
    // non retenu : le choix vaut pour cette visite
  }
}
/** Modes de l'atelier de code (ADR-0100). */
const isWorkshop = (m: string | null | undefined): m is "site" | "code" => m === "site" || m === "code";

/** Pièce jointe de la question (ADR-0041) : déposée dans « Mes documents », puis indexée. */
type Attachment = {
  name: string;
  documentId: string | null;
  status: "sending" | "indexing" | "ready" | "failed";
  error?: string;
  part?: number | null;
  /** Ce qu'on peut demander à ce document tout juste lu (ADR-0148), tant qu'aucune question n'est posée. */
  questions?: DocQuestion[];
};
const MAX_ATTACHMENTS = 5;
/** Fichiers à joindre et documents déjà lus, reçus avec une nouvelle conversation. */
type Arrival = { attach?: File[]; documents?: { id: string; name: string }[] };
const INDEXED = new Set(["indexed", "indexed_with_warning"]);
const WAITING = new Set(["pending", "processing"]);
const ATTACH_SILENT_MAX = 10; // relèves sans réponse, trois secondes chacune, avant de dire que Ragoria ne répond plus
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

type ConversationDetail = {
  id: string;
  title: string | null;
  agent?: AgentChip | null;
  messages: Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    insufficient: boolean;
    masked?: boolean;
    locality: string | null;
    ai_masking?: MaskReport["nombre"] | null;
    feedback?: number | null;
    citations: Citation[];
    web?: boolean;
    attachments?: { document_id: string; title: string | null; accessible: boolean }[];
    analysis?: Analysis | null;
    actions?: unknown[] | null;
  }>;
};

const a = t.assistant;
const g = t.agents;

export function Assistant() {
  const { me } = useAuth();
  // Visite guidée (ADR-0078) : proposée d'elle-même à la première venue (pas sous un navigateur piloté
  // par les tests), relançable depuis l'accueil.
  const [touring, setTouring] = useState(false);
  const queryClient = useQueryClient();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const conversationId = params.get("c");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [title, setTitle] = useState<string | null>(null);
  const [selected, setSelected] = useState<{ turn: string; rank: number | null } | null>(null);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<Mode>("question");
  // Créer un site (ADR-0111) : formulaire ouvert (rempli ou non), et résultat à montrer dès qu'il est prêt.
  const [siteForm, setSiteForm] = useState<SiteDraft | null>(null);
  const [revealing, setRevealing] = useState(false);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const uploads = useQuery({ ...myDocumentsQuery, staleTime: 60_000 });
  const canAttach = !!uploads.data?.enabled;
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const streaming = turns.some((x) => x.status === "streaming");
  // Conversation dont le fil est affiché (chargée, ou créée par la question en cours) : rien à recharger
  // tant que l'adresse la désigne ; toute autre conversation (historique, bouton Retour) est rechargée.
  const shown = useRef<string | null>(null);
  const streamingRef = useRef(false);
  streamingRef.current = streaming;
  // Conversation courante lue par la boucle vocale, qui enchaîne les questions sans nouveau rendu.
  const convRef = useRef(conversationId);
  convRef.current = conversationId;

  // Agent (ADR-0060) : choisi pour une nouvelle conversation (« ?agent= »), puis retenu par la conversation.
  const agentsList = useQuery({ ...agentsQuery, staleTime: 30_000 });
  // Sans « ?agent= », l'agent par défaut choisi dans Paramètres → Personnalisation (ADR-0069) ;
  // « ?agent=aucun » : l'utilisateur l'a retiré pour cette conversation.
  const prefs = useQuery({ queryKey: ["preferences"], queryFn: () => api<{ agent: string | null }>("/me/preferences"), staleTime: 60_000 });
  const agentParam = conversationId ? null : (params.get("agent") ?? prefs.data?.agent ?? null);
  const pickedAgent: Agent | null = (agentParam && agentsList.data?.items.find((x) => x.id === agentParam)) || null;
  const [convAgent, setConvAgent] = useState<AgentChip | null>(null);
  const agentChip: AgentChip | null = conversationId ? convAgent : pickedAgent;
  const activeAgent: Agent | null = (agentChip && agentsList.data?.items.find((x) => x.id === agentChip.id)) || null;
  // Espace (« Dans : ») : restreint la question ; le serveur le croise avec le périmètre de l'agent.
  const spacesList = useQuery({ ...mySpacesQuery, enabled: !!me });
  const spaces = pickableSpaces(spacesList.data?.items ?? [], activeAgent?.scope ?? null);
  const [spaceId, setSpaceId] = useState<string | null>(null);
  const space = spaces.find((x) => x.id === spaceId) ?? null;
  const agentScoped = !!activeAgent && activeAgent.scope.spaces.length + activeAgent.scope.sources.length > 0;

  const usable = useQuery({
    queryKey: ["models"],
    queryFn: () =>
      api<{
        items: { id: string; name: string; locality: "local" | "external" }[];
        external_blocked_by_limit: boolean;
        notify_on_external: boolean;
        web_search?: boolean;
        code_model?: { id: string; name: string; locality: "local" | "external" } | null;
      }>("/models"),
    staleTime: 30_000,
  });
  // Questions d'IA en ligne restantes aujourd'hui (passerelle Archivexa) ; mises à jour à chaque réponse.
  const quotaIA = useQuery({
    queryKey: ["chat-quota"],
    queryFn: () => api<{ quota: QuotaIA | null }>("/chat/quota"),
    staleTime: 60_000,
    retry: false,
  });
  const [modelId, setModelId] = useState<string>("");
  // Recherche web (ADR-0056) : proposée si l'organisation l'a activée ; choix de l'utilisateur, coupé par défaut.
  const webAvailable = !!(usable.data?.web_search ?? me?.web_search);
  const [webOn, setWebOn] = useState<boolean>(() => readChoice(WEB_KEY, false));
  function toggleWeb() {
    setWebOn(!webOn);
    keepChoice(WEB_KEY, !webOn);
  }
  // Exemples d'Internet pour écrire du code (ADR-0100) : allumés d'office, si l'organisation permet la recherche web.
  const [examplesOn, setExamplesOn] = useState<boolean>(() => readChoice(EXAMPLES_KEY, true));
  function toggleExamples() {
    setExamplesOn(!examplesOn);
    keepChoice(EXAMPLES_KEY, !examplesOn);
  }
  const models = usable.data?.items ?? [];
  // En mode Code ou Site, c'est l'IA choisie pour le code qui répond (ADR-0100) : elle est nommée ici.
  const writer = isWorkshop(mode) ? (usable.data?.code_model ?? null) : null;
  const chosen = writer ?? models.find((x) => x.id === modelId) ?? models[0];
  // Avertissement d'envoi externe (ADR-0035) : montré une fois par modèle et par navigateur, jusqu'à « Compris » ;
  // ensuite le point orange du modèle et la mention sous chaque réponse continuent de le signaler.
  const [understood, setUnderstood] = useState<string[]>(readUnderstood);
  function acknowledge(name: string) {
    const next = [...new Set([...understood, name])];
    setUnderstood(next);
    try {
      localStorage.setItem(UNDERSTOOD_KEY, JSON.stringify(next));
    } catch {
      // non retenu : l'avertissement reviendra à la prochaine visite
    }
  }

  // « Nouvelle conversation » (colonne latérale, raccourci) : remise à zéro explicite.
  const fresh = (location.state as { fresh?: number } | null)?.fresh;
  // Texte partagé depuis une autre application (ADR-0048) : proposé comme question, jamais envoyé seul.
  const draft = (location.state as { draft?: string } | null)?.draft;
  useEffect(() => {
    if (!fresh) return;
    abortRef.current?.abort();
    arreterVocal();
    shown.current = null;
    convRef.current = null;
    setLoadError(null);
    setTurns([]);
    setTitle(null);
    setSelected(null);
    setMode("question");
    setAttachments([]);
    setConvAgent(null);
    setSpaceId(null);
    if (draft) setQuestion(plainSpaces(draft));
    arriving.current = location.state as Arrival;
    inputRef.current?.focus();
  }, [fresh]);
  // « Demander à Ragoria » depuis l'Explorateur de Windows (ADR-0095) : les fichiers arrivent déjà joints ; un
  // document que Ragoria lit déjà est interrogé tel quel, sans copie.
  const arriving = useRef<Arrival | null>(null);
  useEffect(() => {
    const got = arriving.current;
    if (!got || !uploads.data) return;
    arriving.current = null;
    if (got.documents?.length) setAttachments(got.documents.map((d) => ({ name: d.name, documentId: d.id, status: "ready" })));
    got.attach?.forEach((f) => void attachRef.current(f));
  }, [fresh, !!uploads.data]);
  // Raccourci clavier de la fenêtre : prêt à écrire, sans quitter la conversation en cours.
  const focusAt = (location.state as { focus?: number } | null)?.focus;
  useEffect(() => {
    if (focusAt) inputRef.current?.focus();
  }, [focusAt]);

  // Agent choisi : son mode, son modèle et sa recherche web s'appliquent à la nouvelle conversation ;
  // revenir à l'assistant général rend les préférences de l'utilisateur.
  const pickedId = pickedAgent?.id ?? null;
  useEffect(() => {
    if (!pickedAgent) {
      if (!convRef.current) setWebOn(readChoice(WEB_KEY, false));
      return;
    }
    setMode(isAgentMode(pickedAgent.default_task) ? pickedAgent.default_task : "question");
    setModelId(pickedAgent.model_id && models.some((x) => x.id === pickedAgent.model_id) ? pickedAgent.model_id : "");
    setWebOn(pickedAgent.web);
    setSpaceId(null);
    if (!question) inputRef.current?.focus();
  }, [pickedId, fresh]);

  function chooseAgent(id: string | null) {
    if (streaming) return;
    if (id) setParams({ agent: id });
    else {
      setParams(prefs.data?.agent ? { agent: "aucun" } : {});
      setMode("question");
      setModelId("");
    }
  }

  const [loadError, setLoadError] = useState<string | null>(null);
  function clearThread() {
    setTurns([]);
    setTitle(null);
    setSelected(null);
    setAttachments([]);
    setConvAgent(null);
    setSpaceId(null);
  }
  useEffect(() => {
    if (conversationId === shown.current) return;
    if (!conversationId) {
      // Retour à l'accueil (bouton Retour, lien) : le fil précédent n'est plus celui de l'adresse.
      if (streamingRef.current) return;
      shown.current = null;
      clearThread();
      return;
    }
    let cancelled = false;
    abortRef.current?.abort();
    setLoadError(null);
    api<ConversationDetail>(`/conversations/${conversationId}`)
      .then((detail) => {
        if (cancelled) return;
        shown.current = conversationId;
        setTitle(detail.title);
        setConvAgent(detail.agent ?? null);
        setSpaceId(null);
        setTurns(
          detail.messages.map((m) => ({
            key: m.id,
            role: m.role,
            content: m.content,
            messageId: m.id,
            citations: m.citations,
            insufficient: m.insufficient || m.masked,
            locality: m.locality,
            masking: m.ai_masking && !m.masked ? { nombre: m.ai_masking } : undefined,
            feedback: m.feedback ?? null,
            web: m.web ?? false,
            files: (m.attachments ?? []).map((x) => x.title ?? a.attachRestricted),
            status: "done",
            actionsCount: m.actions?.length ?? 0,
            ...(m.role === "assistant" ? fromAnalysis(m.analysis) : {}),
          })),
        );
        setSelected(null);
        // Les documents joints à la dernière question restent joints (ADR-0041), s'ils sont encore accessibles.
        const lastAsked = [...detail.messages].reverse().find((x) => x.role === "user");
        setAttachments(
          (lastAsked?.attachments ?? [])
            .filter((x) => x.accessible && x.title)
            .map((x) => ({ name: x.title!, documentId: x.document_id, status: "ready" as const })),
        );
      })
      .catch((err) => {
        if (cancelled || err instanceof Unauthenticated) return;
        // Conversation supprimée, ou connexion perdue : on le dit, et l'écran ne garde pas l'ancien fil.
        shown.current = null;
        clearThread();
        setLoadError(err instanceof ApiError && err.status === 404 ? a.conversationGone : a.conversationOffline);
        setParams({}, { replace: true });
      });
    return () => {
      cancelled = true;
    };
  }, [conversationId, setParams]);

  // Défilement : suit la réponse tant que l'utilisateur est en bas de la conversation.
  const pinned = useRef(true);
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (el && pinned.current) el.scrollTop = el.scrollHeight;
  }, [turns]);

  // Raccourcis : Échap arrête la réponse en cours (sinon ferme les sources), « / » va à la saisie,
  // « ? » affiche l'aide des raccourcis.
  const [help, setHelp] = useState(false);
  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      const target = e.target as HTMLElement;
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || target.isContentEditable;
      if (e.key === "Escape") {
        // Échap ferme d'abord ce qui est ouvert (aide, menu, visite, renommage) : il n'arrête la réponse
        // que depuis la conversation elle-même, jamais en fermant autre chose.
        const elsewhere =
          e.defaultPrevented ||
          !!target.closest("dialog, [role='dialog'], [role='menu'], nav, aside, .tour") ||
          !!document.querySelector("dialog[open], [role='dialog'], [role='menu']") ||
          (typing && target !== inputRef.current);
        if (!elsewhere) {
          if (streamingRef.current) abortRef.current?.abort();
          else setSelected(null);
        }
        setHelp(false);
      }
      if (e.key === "/" && !typing) {
        e.preventDefault();
        inputRef.current?.focus();
      }
      if (e.key === "?" && !typing) {
        e.preventDefault();
        setHelp((x) => !x);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }, [question]);

  function patch(key: string, change: Partial<Turn> | ((t: Turn) => Partial<Turn>)) {
    setTurns((all) => all.map((x) => (x.key === key ? { ...x, ...(typeof change === "function" ? change(x) : change) } : x)));
  }

  /** Erreur d'une question, dite comme l'utilisateur la vit (réseau, session, droits, serveur occupé…). */
  function askError(err: unknown, started: boolean): string {
    if (err instanceof Unauthenticated) return a.sessionExpired;
    if (err instanceof ApiError) {
      if (err.status === 403) return err.code === RELAY ? err.message : t.errors.forbidden;
      if (err.status === 404) return a.conversationGone;
      if (err.status === 429 || err.status === 503) return a.busy;
      return err.message || a.unavailable;
    }
    if (typeof navigator !== "undefined" && !navigator.onLine) return a.offline;
    // Coupure du réseau pendant la réponse (fetch ou lecture du flux rejetés).
    if (err instanceof TypeError) return started ? a.interrupted + " " + a.offline : a.offline;
    return a.unavailable;
  }

  /** Pose la question (tapée, ou dictée : `dictee`) ; renvoie le texte final de la réponse. */
  async function ask(e?: FormEvent, dictee?: string, forcedTask?: string | null, forcedDocs?: SuggestedDoc[]): Promise<string | null> {
    e?.preventDefault();
    const text = plainSpaces(dictee ?? question).trim();
    if (!text || (streaming && dictee === undefined) || (attachBusy && !forcedDocs)) return null;
    if (dictee === undefined && needsPaper) return null; // rien à expliquer sans papier
    const key = crypto.randomUUID();
    const task = forcedTask !== undefined ? forcedTask : mode === "question" ? null : mode;
    let final: string | null = null;
    const conversation = convRef.current;
    const askedAgent = conversation ? null : pickedAgent;
    // Suggestion « Pour aller plus loin » : ses documents remplacent les pièces jointes, sans les effacer.
    const joined = forcedDocs
      ? forcedDocs.map((d) => ({ name: d.name, documentId: d.id }))
      : attachments.filter((x) => x.status === "ready" && x.documentId);
    if (dictee === undefined) setQuestion("");
    setAttachments((all) => (all.some((x) => x.questions) ? all.map((x) => ({ ...x, questions: undefined })) : all));
    // Pas de recherche web pour une analyse ni avec des documents joints : la question porte sur eux.
    const web = webAvailable && webOn && !task && joined.length === 0;
    // Du code peut être demandé sans choisir le mode : le bouton « Web » décide alors.
    const examples = webAvailable && (isWorkshop(task) ? examplesOn : webOn);
    pinned.current = true;
    setTurns((all) => [
      ...all,
      { key: `q-${key}`, role: "user", content: text, citations: [], status: "done", task, files: joined.map((x) => x.name) },
      {
        key,
        role: "assistant",
        content: "",
        citations: [],
        status: "streaming",
        candidates: null,
        task,
        ...(task === "approfondie" ? { deep: { plan: null, searches: [] } } : {}),
        // Le relevé du papier ne dépend pas de l'IA : il s'affiche sans attendre l'explication.
        ...(task === "papier" ? { papers: joined.map((x) => x.documentId!) } : {}),
      },
    ]);
    setSelected(null);
    // Le papier expliqué reste joint ; la suite (« et si je ne paie pas ? ») est une question ordinaire.
    if (task === "papier" && mode === "papier") setMode("question");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamChat(
        text,
        conversation,
        controller.signal,
        (ev) => {
          switch (ev.name) {
            case "meta":
              patch(key, {
                messageId: ev.data.message_id,
                model: ev.data.model,
                locality: ev.data.model?.locality ?? null,
                rewritten: ev.data.question_reformulee,
                periods: ev.data.periodes ?? [],
                reworked: ev.data.reprise ?? false,
                ...(ev.data.web ? { web: true, webPhase: "answer" as const } : {}),
                ...(ev.data.discussion ? { discussion: true } : {}),
                ...(isProduction(ev.data.livrable) ? { livrable: ev.data.livrable, task: ev.data.livrable } : {}),
              });
              if (!conversation) {
                if (askedAgent) setConvAgent({ id: askedAgent.id, name: askedAgent.name, icon: askedAgent.icon, color: askedAgent.color });
                shown.current = ev.data.conversation_id;
                convRef.current = ev.data.conversation_id;
                setParams({ c: ev.data.conversation_id }, { replace: true });
              }
              break;
            case "notice":
              patch(key, (x) => ({ notices: [...(x.notices ?? []), ev.data] }));
              if (ev.data.code === "agent.unavailable") setConvAgent(null);
              break;
            case "sources":
              patch(key, { candidates: ev.data.candidates });
              break;
            case "token":
              patch(key, (x) => ({ content: x.content + ev.data.text }));
              break;
            case "citations":
              patch(key, { citations: ev.data.items });
              break;
            case "etape": {
              const step = ev.data;
              patch(key, (x) => {
                const deep: DeepState = x.deep ?? { plan: null, searches: [] };
                if (step.phase === "plan")
                  return {
                    deep: {
                      plan: step.questions,
                      searches: [text, ...step.questions].map((q) => ({ question: q, trouves: 0, done: false })),
                    },
                  };
                if (step.phase === "recherche") {
                  const searches = [...deep.searches];
                  while (searches.length < step.total) searches.push({ question: "", trouves: 0, done: false });
                  searches[step.index - 1] = { question: step.question, trouves: step.trouves, done: true };
                  return { deep: { ...deep, searches } };
                }
                return { deep: { ...deep, writing: true } };
              });
              break;
            }
            case "versions":
              patch(key, { versions: ev.data });
              break;
            case "calcul":
              patch(key, { calcul: ev.data });
              break;
            case "generale":
              patch(key, { general: true, content: "", citations: [], calcul: undefined });
              break;
            case "progression":
              patch(key, { progress: ev.data });
              break;
            case "web":
              // La réponse sur les documents (insuffisante) laisse la place à celle tirée du web.
              if (ev.data.etape === "recherche")
                patch(key, {
                  content: "",
                  citations: [],
                  calcul: undefined,
                  webPhase: "searching",
                  webQuery: ev.data.requete ? { text: String(ev.data.requete), asked: !!ev.data.demandee } : undefined,
                });
              else if (ev.data.etape === "reponse")
                patch(key, (x) => ({
                  content: "",
                  web: true,
                  webPhase: "answer",
                  model: ev.data.model ?? x.model,
                  locality: ev.data.model?.locality ?? x.locality,
                }));
              else patch(key, { content: "", webPhase: undefined, webIssue: ev.data.etape });
              break;
            case "done":
              if (ev.data.quota_ia) queryClient.setQueryData(["chat-quota"], { quota: ev.data.quota_ia });
              final = ev.data.insufficient && !ev.data.generale ? a.insufficientTitle : ev.data.answer;
              // Texte validé par le serveur : citations vérifiées, liens et images retirés.
              patch(key, {
                content: ev.data.answer,
                insufficient: ev.data.insufficient,
                general: !!ev.data.generale,
                unread: ev.data.documents_non_lus ?? 0,
                refining: ev.data.documents_a_affiner ?? 0,
                incomplete: !!ev.data.reponse_incomplete,
                masking: ev.data.masque_ia,
                webPhase: undefined,
                ...(ev.data.analyse?.type === "livrable" ? { made: ev.data.analyse } : {}),
                // Un refus ou une réponse du web remplace le calcul commencé.
                calcul: ev.data.analyse?.type === "calcul" ? ev.data.analyse : undefined,
                unproven: ev.data.analyse?.type === "sans_source",
                status: "done",
              });
              break;
            case "error":
              if (ev.data.quota_ia) queryClient.setQueryData(["chat-quota"], { quota: ev.data.quota_ia });
              patch(key, {
                status: "error",
                aiDown: !["versions.unavailable", "search.busy", "server.error"].includes(ev.data.code ?? ""),
                // La passerelle Archivexa donne la raison en clair (quota du jour, essai terminé…) : on l'affiche.
                error:
                  ev.data.code === "versions.unavailable"
                    ? ev.data.detail
                    : ev.data.code === "ai.policy"
                    ? isDesktop() ? t.desktop.noModel : a.noModel
                    : ev.data.code === "search.busy"
                      ? a.busy
                      : ev.data.code === "server.error"
                        ? a.serverError
                      : ev.data.message
                        ? isDesktop() ? ev.data.message : `${ev.data.message} ${a.unavailableHint}`
                        : isDesktop()
                          ? t.desktop.noModel
                          : a.unavailable,
              });
              break;
          }
        },
        modelId || null,
        task,
        joined.map((x) => x.documentId!),
        web,
        // Les documents joints l'emportent sur l'espace choisi : la question porte sur eux.
        { agentId: askedAgent?.id ?? null, spaceIds: space && joined.length === 0 ? [space.id] : [], examples },
      );
      patch(key, (x) => (x.status === "streaming" ? { status: "error", error: a.interrupted } : {}));
    } catch (err) {
      if (controller.signal.aborted) patch(key, { status: "stopped" });
      else
        patch(key, (x) => ({
          status: "error",
          error: askError(err, x.content.length > 0),
        }));
    } finally {
      abortRef.current = null;
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    }
    return final;
  }

  /**
   * « Réessayer » (même question) ou « Modifier » (question remise dans la zone de saisie), comme dans
   * Claude : la dernière question et sa réponse sont retirées de la conversation côté serveur, pour
   * que la suite reparte de l'historique antérieur.
   */
  const [rewindError, setRewindError] = useState<string | null>(null);
  const rewinding = useRef(false); // un seul retrait à la fois : deux gestes rapprochés laissaient deux questions sur le serveur
  async function rewind(edit: boolean, at?: number) {
    if (streaming || rewinding.current) return;
    const lastIndex = turns.map((x) => x.role).lastIndexOf("user");
    const last = at ?? lastIndex;
    if (last < 0 || turns[last]?.role !== "user") return;
    const asked = turns[last];
    // Question antérieure : désignée par sa réponse enregistrée ; les échanges suivants sont retirés.
    const answerId = last < lastIndex ? turns[last + 1]?.messageId : undefined;
    if (last < lastIndex) {
      if (!answerId) return;
      const later = turns.slice(last + 2).filter((x) => x.role === "user").length;
      if (!window.confirm(a.confirmEditEarlier(later))) return;
    }
    setRewindError(null);
    const conversation = convRef.current;
    if (conversation) {
      rewinding.current = true;
      setTurns((all) => all.slice(0, last + 1)); // l'ancienne réponse part au clic : on ne peut plus agir dessus
      try {
        await api(`/conversations/${conversation}/rewind`, {
          method: "POST",
          ...(answerId ? { body: JSON.stringify({ answer_id: answerId }) } : {}),
        });
      } catch (err) {
        // 404 : la question n'avait pas été enregistrée (erreur avant l'envoi) ; rien à retirer.
        if (!(err instanceof ApiError && err.status === 404)) {
          if (convRef.current === conversation) {
            setTurns(turns);
            setRewindError(a.actionFailed);
          }
          return;
        }
      } finally {
        rewinding.current = false;
      }
      if (convRef.current !== conversation) return; // la personne a ouvert une autre conversation entre-temps
    }
    setTurns((all) => all.slice(0, last));
    setSelected(null);
    if (edit) {
      setQuestion(asked.content);
      setMode(isMode(asked.task) ? asked.task : "question");
      requestAnimationFrame(() => {
        const el = inputRef.current;
        if (el) {
          el.focus();
          el.setSelectionRange(el.value.length, el.value.length);
        }
      });
    } else {
      void ask(undefined, asked.content, asked.task ?? null);
    }
  }
  const lastUser = turns.map((x) => x.role).lastIndexOf("user");

  // Conversation vocale mains libres (ADR-0036) : écoute → transcription → question → lecture → écoute…
  const av = t.voice;
  // Application Android (ADR-0051) : reconnaissance et lecture sur le téléphone, sans l'API.
  const natif = nativeVoice();
  const dictee = useQuery({
    queryKey: ["transcribe"],
    queryFn: () => api<Disponibilite>("/transcribe"),
    enabled: micPossible() && !natif,
    staleTime: 60_000,
  });
  const [vocal, setVocal] = useState<null | "info" | "preparation" | "ecoute" | "transcription" | "reponse" | "lecture">(null);
  const [niveau, setNiveau] = useState(0);
  const [partiel, setPartiel] = useState("");
  const [vocalErreur, setVocalErreur] = useState<string | null>(null);
  const voix = useRef<{ actif: boolean; ecoute: Arret | null }>({ actif: false, ecoute: null });

  function arreterVocal() {
    voix.current.actif = false;
    voix.current.ecoute?.annuler();
    voix.current.ecoute = null;
    lireStop();
    setVocal(null);
    setNiveau(0);
    setPartiel("");
  }
  useEffect(() => () => arreterVocal(), []);

  function demarrerVocal() {
    setVocalErreur(null);
    let vu = false;
    try {
      vu = localStorage.getItem("ragoria.voix.info") === "1";
    } catch {
      // stockage indisponible : l'information est simplement réaffichée
    }
    if (vu) void boucleVocale();
    else setVocal("info");
  }

  function accepterInfo() {
    try {
      localStorage.setItem("ragoria.voix.info", "1");
    } catch {
      // idem
    }
    void boucleVocale();
  }

  async function boucleVocale() {
    if (voix.current.actif) return;
    voix.current.actif = true;
    abortRef.current?.abort();
    while (voix.current.actif) {
      setVocal("ecoute");
      setPartiel("");
      let texte: string | null;
      if (natif) {
        const e = ecouterNatif({ niveau: setNiveau, partiel: setPartiel, preparation: (p) => setVocal(p ? "preparation" : "ecoute") });
        voix.current.ecoute = e;
        try {
          texte = await e.resultat;
        } catch (err) {
          voix.current.ecoute = null;
          setVocalErreur(err instanceof Error && err.message ? err.message : av.micRefused);
          break;
        }
        voix.current.ecoute = null;
        setNiveau(0);
        if (!voix.current.actif) break;
        if (!texte) {
          setVocalErreur(av.nothingHeard);
          break;
        }
      } else {
        let ecoute: Awaited<ReturnType<typeof ecouter>>;
        try {
          ecoute = await ecouter(setNiveau);
        } catch {
          setVocalErreur(av.micRefused);
          break;
        }
        voix.current.ecoute = ecoute;
        const son = await ecoute.resultat;
        voix.current.ecoute = null;
        setNiveau(0);
        if (!voix.current.actif) break;
        if (!son) {
          setVocalErreur(av.nothingHeard);
          break;
        }
        setVocal("transcription");
        try {
          texte = await transcrire(son);
        } catch (err) {
          setVocalErreur(err instanceof ApiError ? err.message : av.failed);
          break;
        }
      }
      if (!voix.current.actif) break;
      if (!texte) continue;
      setVocal("reponse");
      // La conversation vocale est une discussion (ADR-0058) : on parle avec Ragoria, pas seulement à ses documents.
      const reponse = await ask(undefined, texte, "discussion");
      if (!voix.current.actif || !reponse) break;
      setVocal("lecture");
      await lire(reponse);
    }
    arreterVocal();
  }

  const micDispo = natif || (micPossible() && dictee.data);
  const micActif = natif || !!dictee.data?.available;
  const vocalBar = vocal && (
    <div className={`voice-bar ${vocal}`} role="status" aria-live="polite">
      {vocal === "info" ? (
        <>
          <p className="voice-info">{natif ? av.infoNative : av.info}</p>
          <div className="voice-actions">
            <button type="button" className="btn btn-ghost" onClick={() => setVocal(null)}>
              {av.cancel}
            </button>
            <button type="button" className="btn btn-primary" onClick={accepterInfo}>
              {av.start}
            </button>
          </div>
        </>
      ) : (
        <>
          <span className="voice-wave" aria-hidden style={{ ["--niveau" as string]: niveau }}>
            <i />
            <i />
            <i />
            <i />
            <i />
          </span>
          <span className="voice-text">
            <span className="voice-state">{av.states[vocal]}</span>
            {vocal === "ecoute" && partiel && <span className="voice-partial">« {partiel} »</span>}
          </span>
          <div className="voice-actions">
            {vocal === "ecoute" && (
              <button type="button" className="btn btn-ghost" onClick={() => voix.current.ecoute?.terminer()}>
                {av.done}
              </button>
            )}
            {vocal === "lecture" && (
              <button type="button" className="btn btn-ghost" onClick={lireStop}>
                {av.interrupt}
              </button>
            )}
            <button type="button" className="btn btn-ghost" onClick={arreterVocal}>
              {av.end}
            </button>
          </div>
        </>
      )}
    </div>
  );

  /**
   * Joindre un document (ADR-0041) : il est déposé dans « Mes documents » (privé, plafonné), puis la
   * question ne cherche que dans les documents joints. Un document de même nom déjà déposé est réutilisé.
   */
  function patchAttachment(name: string, change: Partial<Attachment>) {
    setAttachments((all) => all.map((x) => (x.name === name ? { ...x, ...change } : x)));
  }

  // « Comprendre un papier » : le papier ajouté est expliqué dès qu'il est lu, sans rien taper. Un appareil
  // photo : celui du scanner de l'application Android s'il existe, sinon celui de la page (plusieurs pages).
  const [scanning, setScanning] = useState(false);
  const paperWaiting = useRef(false);
  const scanWaiting = useRef(false);
  function photograph() {
    if (nativeScanner()) {
      scanWaiting.current = true;
      androidBridge()?.scan?.();
    } else setScanning(true);
  }
  const attachedRef = useRef(attachments);
  attachedRef.current = attachments;
  const attachRef = useRef(attach);
  attachRef.current = attach;
  useEffect(
    () =>
      onAndroidEvent((e) => {
        if (e.type !== "scan" || !scanWaiting.current) return;
        scanWaiting.current = false;
        if (e.event === "done") void takePendingScan().then((scan) => attachRef.current(scan?.file), () => setRewindError(t.myDocuments.scanLost));
      }),
    [],
  );
  useEffect(() => {
    if (mode !== "papier" || !paperWaiting.current || !attachments.length || streaming) return;
    if (attachments.some((x) => x.status !== "ready")) return;
    paperWaiting.current = false;
    void ask(undefined, question.trim() || t.papers.ask, "papier");
    setQuestion("");
  }, [attachments, mode, streaming]);

  async function attach(file: File | undefined) {
    if (!file || !uploads.data) return;
    if (mode === "papier") paperWaiting.current = true;
    if (attachments.length >= MAX_ATTACHMENTS) return;
    let name = file.name;
    if (attachments.some((x) => x.name === name)) return;
    setAttachments((all) => [...all, { name, documentId: null, status: "sending" }]);
    try {
      const r = await raw(`/me/documents?name=${encodeURIComponent(file.name)}`, {
        method: "POST",
        body: file,
        headers: { "Content-Type": "application/octet-stream" },
      });
      const sent = ((await r.json()) as { name: string }).name;
      if (sent !== name) {
        setAttachments((all) => all.map((x) => (x.name === name ? { ...x, name: sent } : x)));
        name = sent;
      }
    } catch (err) {
      // Déjà déposé sous ce nom : on interroge ce document-là.
      if (!(err instanceof ApiError && err.code === "uploads.exists")) {
        patchAttachment(name, { status: "failed", error: err instanceof ApiError ? err.message : a.attachFailed });
        return;
      }
    }
    patchAttachment(name, { status: "indexing" });
    // Un long scan prend le temps qu'il faut : la personne voit où il en est, et peut le retirer.
    for (let silent = 0; silent < ATTACH_SILENT_MAX; ) {
      let data: MyDocumentsData;
      try {
        data = await api<MyDocumentsData>("/me/documents");
        silent = 0;
      } catch {
        silent += 1; // réseau coupé un instant : la lecture continue sans nous
        await pause(3000);
        continue;
      }
      const item = data.items.find((x) => x.name === name);
      if (item && !WAITING.has(item.status) && !INDEXED.has(item.status)) {
        patchAttachment(name, { status: "failed", error: item.detail ?? a.attachFailed });
        void queryClient.invalidateQueries({ queryKey: ["my-documents"] });
        return;
      }
      if (item && INDEXED.has(item.status) && item.document_id) {
        patchAttachment(name, { status: "ready", documentId: item.document_id, questions: ready(item.questions ?? []) });
        for (const key of ["my-documents", "readable"]) void queryClient.invalidateQueries({ queryKey: [key] });
        return;
      }
      patchAttachment(name, { part: item?.progress });
      await pause(1200);
      if (!attachedRef.current.some((x) => x.name === name)) return; // retiré par la personne
    }
    patchAttachment(name, { status: "failed", error: a.attachLost });
  }

  const attachBusy = attachments.some((x) => x.status === "sending" || x.status === "indexing");
  // Un document vient d'être lu et rien n'est encore écrit : ce qu'on peut lui demander, à portée de doigt.
  const askable =
    mode === "question" && !question.trim() && !streaming && !attachBusy
      ? [...attachments].reverse().find((x) => x.status === "ready" && x.documentId && x.questions)
      : undefined;

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void ask();
    }
    // Flèche haut dans une zone vide : reprendre la dernière question pour la modifier.
    if (e.key === "ArrowUp" && !question && !streaming && lastUser >= 0) {
      e.preventDefault();
      void rewind(true);
    }
  }

  function chooseMode(m: Mode, example = false) {
    setMode(m);
    // « Comprendre un papier » alors que le papier est déjà là : inutile de le redemander.
    if (m === "papier" && attachments.length) paperWaiting.current = true;
    if (example && m !== "papier" && !question.trim()) setQuestion(plainSpaces(a.examples[m]));
    inputRef.current?.focus();
  }

  const current = turns.find((x) => x.key === selected?.turn);
  const empty = turns.length === 0;
  // Première ouverture sur un ordinateur : la question des dossiers passe avant tout le reste, et reste affichée le
  // temps de dire que la lecture commence.
  const folders = useFirstFolders();
  const [firstFolders, setFirstFolders] = useState(false);
  useEffect(() => {
    if (folders.show) setFirstFolders(true);
  }, [folders.show]);
  // Première réponse d'une personne (ADR-0131) : une bulle montre le numéro qui ouvre la preuve. Rien ne se pose sur
  // l'accueil, qui dit déjà quoi faire ; la visite complète reste à un clic, en bas de la page.
  const firstProof =
    !!me && !navigator.webdriver && !tourSeen(me.user_id) &&
    turns.some((x) => x.role === "assistant" && x.status === "done" && !x.insufficient && x.citations.length > 0);
  const [proving, setProving] = useState(false);
  useEffect(() => {
    if (!firstProof) {
      setProving(false);
      return;
    }
    const timer = window.setTimeout(() => setProving(true), 900);
    return () => window.clearTimeout(timer);
  }, [firstProof]);

  const sitePanel = mode === "site" && !pickedAgent && (
    <section className="site-invite" aria-label={a.site.title}>
      <span className="site-invite-ico" aria-hidden><IconWebPage /></span>
      <div>
        <h2>{a.site.invite}</h2>
        <p>{a.site.inviteHint}</p>
      </div>
      <button type="button" className="btn btn-primary" onClick={() => setSiteForm({})}>
        {a.site.open}
      </button>
      <p className="muted small">{a.site.inviteDocs}</p>
    </section>
  );
  const needsPaper = mode === "papier" && attachments.length === 0;
  const paperPanel = needsPaper && uploads.data && (
    <section className="paper-add" aria-label={t.papers.add}>
      <h2>{t.papers.add}</h2>
      <p className="small">{t.papers.addHint}</p>
      {canAttach ? (
        <div className="upload-actions">
          {(isAndroidApp() || canPhotograph) && (
            <button type="button" className="btn btn-primary" onClick={photograph}>
              <IconCamera /> {t.papers.photo}
            </button>
          )}
          <button type="button" className={`btn ${isAndroidApp() || canPhotograph ? "" : "btn-primary"}`} onClick={() => fileRef.current?.click()}>
            <IconUpload /> {t.papers.file}
          </button>
        </div>
      ) : (
        <OpenUploads limits={uploads.data} />
      )}
    </section>
  );

  const composer = (
    <form
      className="composer"
      onSubmit={ask}
    >
      {paperPanel}
      {sitePanel}
      <div className="composer-box">
        {attachments.length > 0 && (
          <ul className="attachments" aria-label={a.attachments}>
            {attachments.map((x) => (
              <li key={x.name} className={`attachment attachment-${x.status}`} title={x.error ?? x.name}>
                {x.status === "sending" || x.status === "indexing" ? <span className="spinner" /> : x.status === "failed" ? <IconAlert /> : <IconFile />}
                <span className="attachment-name">{x.name}</span>
                <span className="attachment-state">{x.status === "indexing" && x.part ? a.attachPart(Math.round(x.part * 100)) : a.attachState[x.status]}</span>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={a.removeAttachment(x.name)}
                  title={a.removeAttachment(x.name)}
                  onClick={() => setAttachments((all) => all.filter((y) => y.name !== x.name))}
                >
                  <IconX />
                </button>
              </li>
            ))}
          </ul>
        )}
        {askable && (
          <div className="attached-ask">
            <p>{attachments.length > 1 ? a.askAttachedOne(askable.name) : a.askAttached}</p>
            <Questions
              className="attached-questions"
              title={askable.name}
              items={askable.questions!}
              onAsk={(q) => void ask(undefined, q, null, [{ id: askable.documentId!, name: askable.name }])}
            />
          </div>
        )}
        <label htmlFor="question" className="visually-hidden">
          {a.placeholder}
        </label>
        <textarea
          id="question"
          ref={inputRef}
          rows={1}
          maxLength={4000}
          placeholder={mode === "question" ? a.placeholder : mode === "papier" ? t.papers.ask : `${a.modes[mode].label} — ${a.examples[mode]}`}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={onKey}
          autoFocus
        />
        <div className="composer-bar">
          {canAttach && (
            <>
              <input
                ref={fileRef}
                type="file"
                hidden
                multiple
                accept={[...uploads.data!.formats, "zip"].map((f) => `.${f}`).join(",")}
                onChange={(e) => {
                  Array.from(e.currentTarget.files ?? []).forEach((f) => void attach(f));
                  e.currentTarget.value = "";
                }}
              />
              <button
                type="button"
                className="mic-btn"
                data-tour="attach"
                onClick={() => fileRef.current?.click()}
                disabled={attachments.length >= MAX_ATTACHMENTS}
                aria-label={a.attach}
                title={a.attachTitle}
              >
                <IconClip />
              </button>
            </>
          )}
          <ModePicker mode={mode} onChange={(m) => chooseMode(m)} />
          {/* Un agent limité à un seul espace n'a rien à proposer de plus : la puce disparaît. */}
          {spaces.length > (agentScoped ? 1 : 0) && (
            <SpacePicker
              spaces={spaces}
              value={space}
              onChange={(id) => {
                setSpaceId(id);
                inputRef.current?.focus();
              }}
              agentScoped={agentScoped}
              disabled={attachments.length > 0}
            />
          )}
          {webAvailable && mode === "question" && (
            <button
              type="button"
              className={`web-toggle ${webOn ? "is-on" : ""}`}
              data-aide="web"
              aria-pressed={webOn}
              onClick={toggleWeb}
              title={webOn ? a.webOn : a.webOff}
            >
              <IconGlobe />
              <span>{a.web}</span>
            </button>
          )}
          {webAvailable && isWorkshop(mode) && (
            <button
              type="button"
              className={`web-toggle ${examplesOn ? "is-on" : ""}`}
              aria-pressed={examplesOn}
              onClick={toggleExamples}
              title={examplesOn ? a.workshop.examplesOn : a.workshop.examplesOff}
            >
              <IconGlobe />
              <span>{a.workshop.examplesShort}</span>
            </button>
          )}
          {writer ? (
            <span className="model-tag" title={a.workshop.writer(writer.name)}>
              <span className="dot" style={{ color: writer.locality === "external" ? "var(--warn)" : "var(--ok)" }} />
              <span>{writer.name}</span>
            </span>
          ) : models.length > 1 ? (
            <label className="model-pick" title={`${a.model} : ${chosen?.name ?? ""}`}>
              <IconModel />
              <span className="dot" style={{ color: chosen?.locality === "external" ? "var(--warn)" : "var(--ok)" }} />
              <span className="visually-hidden">{a.model}</span>
              <select aria-label={a.model} value={modelId} onChange={(e) => setModelId(e.target.value)}>
                <option value="">{a.autoModel(models[0]?.name ?? "")}</option>
                {models.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name} ({x.locality === "local" ? a.local : a.external})
                  </option>
                ))}
              </select>
            </label>
          ) : chosen ? (
            <span className="model-tag" title={`${a.model} : ${chosen.name}`}>
              <span className="dot" style={{ color: chosen.locality === "external" ? "var(--warn)" : "var(--ok)" }} />
              <span>{chosen.name}</span>
            </span>
          ) : null}
          {micDispo && !vocal && (
            <button
              className="mic-btn"
              type="button"
              data-tour="voice"
              onClick={demarrerVocal}
              disabled={!micActif}
              aria-label={av.button}
              title={micActif ? av.button : (dictee.data?.reason ?? av.button)}
            >
              <IconMic />
            </button>
          )}
          {streaming ? (
            <button className="send-btn stop" type="button" onClick={() => abortRef.current?.abort()} aria-label={a.stop} title={a.stop}>
              <IconStop />
            </button>
          ) : (
            <button className="send-btn" type="submit" disabled={!question.trim() || attachBusy || needsPaper} aria-label={a.send} title={needsPaper ? t.papers.needed : attachBusy ? a.attachWait : a.send}>
              <IconSend />
            </button>
          )}
        </div>
      </div>
      {vocalBar}
      {vocalErreur && !vocal && (
        <div className="alert alert-warn small composer-warning" role="alert">
          {vocalErreur}
        </div>
      )}
      {chosen?.locality === "external" && usable.data?.notify_on_external && !understood.includes(chosen.name) && (
        <div className="alert alert-warn small composer-warning" role="note">
          <span>{a.externalWarning(chosen.name)}</span>
          <button type="button" className="warning-ok" onClick={() => acknowledge(chosen.name)}>
            {a.understood}
          </button>
        </div>
      )}
      {usable.data?.external_blocked_by_limit && <div className="alert alert-warn small composer-warning">{a.limitReached}</div>}
      {quotaIA.data?.quota && chosen?.locality !== "local" && (
        <p className={`quota-ia quota-${tonQuota(quotaIA.data.quota)}`} aria-live="polite">
          {texteQuota(quotaIA.data.quota)}
        </p>
      )}
      {!empty && (
        <p className="composer-note">
          {mode === "discussion" ? a.noteDiscussion : webAvailable && webOn && mode === "question" ? a.noteWeb : a.note}
        </p>
      )}
    </form>
  );

  return (
    <div
      className={`assistant ${current ? "with-sources" : ""}`}
      // Un fichier se dépose n'importe où sur la page, pas seulement dans la zone de saisie.
      onDragOver={(e) => {
        if (!uploads.data || !e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setDragging(false)}
      onDrop={(e) => {
        if (!uploads.data || !e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setDragging(false);
        // Dépôt fermé : le panneau dit comment l'ouvrir, ou à qui s'adresser.
        if (canAttach) Array.from(e.dataTransfer.files).forEach((f) => void attach(f));
        else setMode("papier");
      }}
    >
      {dragging && (
        <div className="drop-over" aria-hidden>
          <span>
            <IconUpload />
            <strong>{a.dropHere}</strong>
            <span>{a.dropHint}</span>
          </span>
        </div>
      )}
      <Tour
        open={touring || proving}
        proof={!touring}
        onClose={() => {
          setTouring(false);
          setProving(false);
        }}
        onAsk={(q) => void ask(undefined, q)}
      />
      <section className="thread" aria-label={a.conversation}>
        {empty ? (
          <div className="welcome">
            {loadError && (
              <div className="alert alert-error small" role="alert">
                {loadError}
              </div>
            )}
            {(agentsList.data?.items.length ?? 0) > 0 && (
              <div className="welcome-agent">
                <AgentPicker agents={agentsList.data!.items} value={pickedAgent} onChange={chooseAgent} />
              </div>
            )}
            {pickedAgent ? (
              // Accueil propre à l'agent ; la clé rejoue l'apparition (fondu) à chaque changement d'agent.
              <div key={pickedAgent.id} className={`welcome-head agent-welcome tint-${pickedAgent.color}`}>
                <AgentAvatar icon={pickedAgent.icon} color={pickedAgent.color} size="xl" />
                <h1 className="welcome-title">{pickedAgent.name}</h1>
                <p className="welcome-sub">{pickedAgent.description || a.welcomeSub(me?.organization ?? "")}</p>
                <p className="agent-welcome-scope">
                  <IconFolder /> {scopeLabel(pickedAgent.scope)}
                </p>
              </div>
            ) : (
              <div key="general" className="welcome-head">
                <BrandWordmark alt="Ragoria" className="welcome-wordmark" />
                <h1 className="welcome-title">{a.greeting(me?.display_name ?? "")}</h1>
                <p className="welcome-sub">{a.welcomeSub(me?.organization ?? "")}</p>
              </div>
            )}
            {composer}
            {pickedAgent && pickedAgent.starters.length > 0 && (
              <div key={`s-${pickedAgent.id}`} className="agent-starter-list">
                {pickedAgent.starters.map((q) => (
                  <button
                    key={french(q)}
                    type="button"
                    className="agent-starter"
                    onClick={() => {
                      setQuestion(plainSpaces(q));
                      inputRef.current?.focus();
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
            {!pickedAgent && isWorkshop(mode) && (
              <div key={`idees-${mode}`} className="agent-starter-list" role="group" aria-label={a.workshop.ideasTitle}>
                {a.workshop.ideas[mode].map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="agent-starter"
                    onClick={() => {
                      setQuestion(plainSpaces(q));
                      inputRef.current?.focus();
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
            {firstFolders && <MyFolders place="accueil" />}
            {!pickedAgent && !isWorkshop(mode) && (
              <ReadableDocuments
                place="accueil"
                onAsk={(q, doc, task) => void ask(undefined, q, task ?? null, [doc])}
                onJoin={(doc) => {
                  setMode("question");
                  setAttachments([{ name: doc.name, documentId: doc.id, status: "ready" }]);
                  inputRef.current?.focus();
                }}
              />
            )}
            {!pickedAgent && <Gestures mode={mode} onPick={(m) => (m === "site" ? setSiteForm({}) : chooseMode(m))} />}
            {!pickedAgent && <UpcomingDeadlines />}
            {!pickedAgent && !firstFolders && <GettingStarted onAsk={() => inputRef.current?.focus()} />}
            {!pickedAgent && (
              <p className="welcome-tour">
                <button type="button" className="link-btn" onClick={() => setTouring(true)}>
                  {t.tour.launch}
                </button>
              </p>
            )}
            {pickedAgent && !pickedAgent.starters.length && <Starters mode={mode} onPick={(m) => chooseMode(m, true)} />}
            {!pickedAgent && (
              <details className="all-modes">
                <summary>{a.gestures.more}</summary>
                <Starters mode={mode} onPick={(m) => chooseMode(m, true)} />
              </details>
            )}
            <div className="trust">
              {[IconAnchor, IconLock, IconShield].map((Icon, i) => (
                <span key={i}>
                  <Icon /> {a.trust[i]}
                </span>
              ))}
            </div>
          </div>
        ) : (
          <>
            <div className="thread-head">
              {agentChip && (
                <span className={`thread-agent tint-${agentChip.color}`} title={g.agentOf(agentChip.name)}>
                  <AgentAvatar icon={agentChip.icon} color={agentChip.color} size="xs" />
                  <span>{agentChip.name}</span>
                </span>
              )}
              <span className="thread-title">{title ?? titleOf(turns[0]?.content)}</span>
              {agentChip && activeAgent && (
                <Link
                  className="icon-btn thread-new"
                  to={`/?agent=${agentChip.id}`}
                  state={{ fresh: Date.now() }}
                  title={g.newWith(agentChip.name)}
                  aria-label={g.newWith(agentChip.name)}
                >
                  <IconPlus />
                </Link>
              )}
            </div>
            {/* Lecteurs d'écran : l'état seulement (le texte qui arrive mot à mot serait relu en boucle). */}
            <div className="visually-hidden" role="status" aria-live="polite">
              {streaming ? a.searching : turns.length > 0 && turns[turns.length - 1]!.status === "done" ? a.answerReady : ""}
            </div>
            <div
              className="messages"
              ref={scrollRef}
              onScroll={(e) => {
                const el = e.currentTarget;
                pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
              }}
            >
              <div className="messages-inner">
                {turns.map((turn, i) =>
                  turn.role === "user" ? (
                    <div key={turn.key} className="msg-user-row">
                      <div className="msg msg-user">
                        {turn.task && a.modes[turn.task] && !siteNote(turn.content) && (
                          <div className="msg-note">
                            {MODE_ICONS[turn.task as Task]} {a.modes[turn.task]!.label}
                          </div>
                        )}
                        {turn.files && turn.files.length > 0 && (
                          <div className="msg-files">
                            {turn.files.map((f) => (
                              <span key={f} className="doc-chip">
                                <IconFile /> <span>{f}</span>
                              </span>
                            ))}
                          </div>
                        )}
                        {siteNote(turn.content) ? <SiteNote text={turn.content} /> : turn.content}
                      </div>
                      {!streaming && (i === lastUser || !!turns[i + 1]?.messageId) && (
                        <button
                          type="button"
                          className="icon-btn msg-edit"
                          onClick={() => {
                            const site = readSite(turn.content);
                            // Le site a pu être complété depuis : on repart de sa description à jour.
                            const now = turns.filter((x) => x.made?.site?.description).at(-1)?.made?.site?.description;
                            if (site) setSiteForm(now ?? site);
                            else void rewind(true, i);
                          }}
                          title={a.editQuestion} aria-label={a.editQuestion}>
                          <IconEdit />
                        </button>
                      )}
                    </div>
                  ) : (
                    <Fragment key={turn.key}>
                    {turn.notices?.map((n) => (
                      <p key={n.code} className="turn-notice" role="note">
                        <IconAlert /> {n.message}
                      </p>
                    ))}
                    <Answer
                      turn={turn}
                      question={turns[i - 1]?.role === "user" ? turn.rewritten || turns[i - 1]!.content : undefined}
                      conversationId={conversationId}
                      active={selected?.turn === turn.key}
                      onCite={(rank) => setSelected({ turn: turn.key, rank })}
                      onSources={() => setSelected({ turn: turn.key, rank: null })}
                      onFeedback={(value) => patch(turn.key, { feedback: value })}
                      onAsk={i === turns.length - 1 && !streaming ? (q) => void ask(undefined, q, null) : undefined}
                      onFollow={
                        i === turns.length - 1 && !streaming
                          ? (q) => {
                              setRevealing(true);
                              void ask(undefined, q, null);
                            }
                          : undefined
                      }
                      onDescribe={() => setSiteForm({})}
                      reveal={revealing && i === turns.length - 1 && !streaming}
                      onRevealed={() => setRevealing(false)}
                      onRetry={i === turns.length - 1 && i > lastUser && lastUser >= 0 && !streaming ? () => void rewind(false) : undefined}
                    />
                    {turn.status === "done" && turns[i - 1]?.role === "user" && <HelpCard question={turns[i - 1]!.content} />}
                    </Fragment>
                  ),
                )}
                {!streaming && turns.length > 0 && turns[turns.length - 1]!.role === "assistant" && (
                  <FollowUps
                    turn={turns[turns.length - 1]!}
                    asked={turns.filter((x) => x.role === "user").map((x) => x.content)}
                    onPick={(s) => void ask(undefined, s.question, s.task, s.docs)}
                  />
                )}
                {rewindError && (
                  <div className="alert alert-error small" role="alert">
                    {rewindError}
                  </div>
                )}
              </div>
            </div>
            <div className="composer-dock">{composer}</div>
          </>
        )}
      </section>

      {current && (
        <Evidence
          turn={current}
          rank={selected?.rank ?? null}
          onClose={() => setSelected(null)}
          onCompare={
            streaming
              ? undefined
              : (c) => void ask(undefined, a.versionsUi.compareQuestion(c.title ?? ""), "versions", [{ id: c.document_id, name: c.title ?? "" }])
          }
        />
      )}
      {siteForm && (
        <SiteForm
          initial={Object.keys(siteForm).length ? siteForm : undefined}
          onSend={(message) => {
            setRevealing(true);
            void ask(undefined, message, "site");
          }}
          onClose={() => setSiteForm(null)}
        />
      )}
      {help && <ShortcutsHelp onClose={() => setHelp(false)} />}
      {scanning && uploads.data && (
        <div className="scan-over" role="dialog" aria-modal="true" aria-label={t.papers.photo}>
          <ScanSheet
            maxSizeMb={uploads.data.max_size_mb}
            onSend={async (file) => {
              void attach(file);
              return true;
            }}
            onClose={() => setScanning(false)}
          />
        </div>
      )}
    </div>
  );
}

const GESTURES = ["papier", "redaction", "synthese", "discussion", "site"] as const;

/** Accueil : les gestes les plus utiles, en grand et en mots de tous les jours. */
function Gestures({ mode, onPick }: { mode: Mode; onPick: (m: Mode) => void }) {
  return (
    <section className="gestures" aria-label={a.gestures.title}>
      {GESTURES.map((m) => (
        <button key={m} type="button" className={`gesture gesture-${m}`} aria-pressed={mode === m} onClick={() => onPick(mode === m ? "question" : m)}>
          <span className="gesture-ico" aria-hidden>
            {MODE_ICONS[m]}
          </span>
          <span className="gesture-text">
            <strong>{a.gestures[m].label}</strong>
            <span>{a.gestures[m].hint}</span>
          </span>
        </button>
      ))}
    </section>
  );
}

function Starters({ mode, onPick }: { mode: Mode; onPick: (m: Mode) => void }) {
  return (
    <div className="starters">
      {([...MODES.slice(1), ...PRODUCTIONS] as Mode[]).map((m) => (
        <button key={m} type="button" className="starter" aria-pressed={mode === m} title={a.modes[m].hint} onClick={() => onPick(m)}>
          {MODE_ICONS[m]}
          {a.modes[m].label}
        </button>
      ))}
    </div>
  );
}

/**
 * « Que faire ? » sous une réponse que les documents ne permettent pas de donner : des gestes concrets,
 * selon ce que la recherche a trouvé et le rôle de la personne. Ne dit jamais qu'un document existe
 * ailleurs sans accès : seulement que c'est possible, comme partout dans Ragoria.
 */
function InsufficientHelp({ candidates }: { candidates: number | null }) {
  const { can } = useAuth();
  const docAdmin = can(...DOC_ADMIN);
  const uploads = useQuery({ ...myDocumentsQuery, enabled: !docAdmin, staleTime: 60_000 });
  const h = a.help;
  const tips: { key: string; text: string; to?: string; link?: string }[] = [
    { key: "words", text: candidates ? h.preciser : h.mots },
  ];
  if (docAdmin) tips.push({ key: "admin", text: h.admin, to: "/connecteurs", link: h.adminLink });
  else {
    tips.push({ key: "ask", text: h.demander });
    if (uploads.data?.enabled) tips.push({ key: "upload", text: h.deposer, to: "/mes-documents", link: h.deposerLink });
  }
  return (
    <div className="insufficient-help" role="note" aria-label={h.title}>
      <p className="insufficient-help-title">{candidates ? h.someFound(candidates) : h.nothingFound}</p>
      <ul>
        {tips.map((tip) => (
          <li key={tip.key}>
            {tip.text}
            {tip.to && (
              <>
                {" "}
                <Link to={tip.to}>{tip.link}</Link>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** « Pour aller plus loin » : ce que le document cité dit encore (ADR-0148), puis ses analyses (voir suggestions.ts). */
function FollowUps({ turn, asked, onPick }: { turn: Turn; asked: string[]; onPick: (s: Suggestion) => void }) {
  const done = turn.status === "done" && !turn.insufficient;
  const docs = citedDocuments(turn.citations);
  const only = done && !turn.made && keepsAsking(turn.task) && docs.length === 1 ? docs[0]! : null;
  const own = useQuery({
    queryKey: ["document-questions", only?.id],
    queryFn: () => api<{ items: DocQuestion[] }>(`/documents/${only!.id}/questions`),
    enabled: !!only,
    staleTime: 300_000,
    retry: false,
  });
  if (!done || (only && own.isPending)) return null; // tout arrive ensemble : rien ne bouge sous le doigt
  const next = only ? unasked(own.data?.items ?? [], asked).slice(0, 2) : [];
  const items: Suggestion[] = [
    ...next.map((q) => ({ task: null, label: french(q.text), question: q.text, docs: [only!], place: q.place })),
    ...suggestions(turn.citations, turn.task, next.length > 0 ? 2 : 3, !!turn.made?.site),
  ];
  if (items.length === 0) return null;
  return (
    <nav className="follow-ups" aria-label={a.followUps}>
      <span className="follow-ups-title">{a.followUps}</span>
      {items.map((s) => (
        <button key={s.label} type="button" className="follow-up" onClick={() => onPick(s)} title={s.question}>
          {MODE_ICONS[(s.task ?? "question") as Task]}
          <span>{s.label}</span>
          {s.place && <em>{s.place}</em>}
        </button>
      ))}
    </nav>
  );
}

function ShortcutsHelp({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog ref={ref} className="shortcuts" aria-labelledby="shortcuts-title" onClose={onClose} onClick={(e) => e.target === ref.current && onClose()}>
      <h2 id="shortcuts-title">{a.shortcuts.title}</h2>
      <dl>
        {a.shortcuts.items.map(([keys, label]) => (
          <div key={label}>
            <dt>
              {keys.split(" + ").map((k, i) => (
                <span key={k}>
                  {i > 0 && " + "}
                  <kbd>{k}</kbd>
                </span>
              ))}
            </dt>
            <dd>{label}</dd>
          </div>
        ))}
      </dl>
      <button type="button" className="btn" onClick={onClose} autoFocus>
        {a.close}
      </button>
    </dialog>
  );
}

const UNDERSTOOD_KEY = "ragoria-avertissement-externe";

function readUnderstood(): string[] {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(UNDERSTOOD_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/**
 * Menu déroulant de la barre de saisie : s'ouvre du côté où il tient (vers le bas sur l'accueil, vers le
 * haut sous une conversation) et défile s'il reste trop haut pour l'écran ; jamais coupé par la fenêtre.
 */
function useMenu(minHeight = 260) {
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<{ up: boolean; max: number; left?: number; width?: number } | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  function toggle() {
    const r = wrap.current?.getBoundingClientRect();
    if (r && !open) {
      const below = window.innerHeight - r.bottom - 16;
      const above = r.top - 16;
      const prefersDown = !!wrap.current?.closest(".welcome");
      const up = prefersDown ? below < minHeight && above > below : !(above < minHeight && below > above);
      // Écran étroit : le menu prend la largeur de l'écran (marges de 12 px) au lieu de partir de la puce
      // et de déborder à droite.
      const narrow = window.innerWidth <= 640;
      setPlace({
        up,
        max: Math.max(180, up ? above : below),
        ...(narrow ? { left: 12 - r.left, width: window.innerWidth - 24 } : {}),
      });
    }
    setOpen(!open);
  }
  const across: CSSProperties =
    place?.left !== undefined ? { left: place.left, width: place.width, minWidth: 0, right: "auto" } : {};
  const style: CSSProperties | undefined = place
    ? place.up
      ? { bottom: "calc(100% + 8px)", top: "auto", maxHeight: place.max, overflowY: "auto", ...across }
      : { top: "calc(100% + 8px)", bottom: "auto", maxHeight: place.max, overflowY: "auto", ...across }
    : undefined;
  const wrapProps = {
    ref: wrap,
    className: "menu-wrap",
    onBlur: (e: FocusEvent<HTMLDivElement>) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false),
    onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => {
      if (e.key === "Escape" && open) {
        e.stopPropagation();
        setOpen(false);
        (e.currentTarget.querySelector("button") as HTMLButtonElement | null)?.focus();
      }
    },
  };
  return { open, setOpen, toggle, style, wrapProps };
}

function ModePicker({ mode, onChange }: { mode: Mode; onChange: (m: Mode) => void }) {
  const menu = useMenu();
  return (
    <div {...menu.wrapProps}>
      <button
        type="button"
        className="mode-chip"
        data-tour="modes"
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-pressed={mode !== "question"}
        aria-label={`${a.modeLabel} : ${a.modes[mode].label}`}
        onClick={menu.toggle}
      >
        {MODE_ICONS[mode]}
        <span>{a.modes[mode].label}</span>
        <IconChevron />
      </button>
      {menu.open && (
        <div className="menu menu-modes" role="menu" aria-label={a.modeLabel} style={menu.style}>
          {([...MODES, ...PRODUCTIONS] as Mode[]).map((m) => (
            <Fragment key={m}>
              {m === PRODUCTIONS[0] && (
                <div className="menu-group" role="presentation">
                  {a.produceGroup}
                </div>
              )}
              <button
                type="button"
                role="menuitemradio"
                aria-checked={mode === m}
                onClick={() => {
                  onChange(m);
                  menu.setOpen(false);
                }}
              >
                {MODE_ICONS[m]}
                <span className="menu-text">
                  <strong>{a.modes[m].label}</strong>
                  <span>{a.modes[m].hint}</span>
                </span>
                {mode === m && <IconCheck />}
              </button>
            </Fragment>
          ))}
        </div>
      )}
    </div>
  );
}

/** « Dans : » — limiter la question à un espace (ADR-0060). Désactivé quand des documents sont joints. */
function SpacePicker({
  spaces,
  value,
  onChange,
  agentScoped,
  disabled,
}: {
  spaces: MySpace[];
  value: MySpace | null;
  onChange: (id: string | null) => void;
  agentScoped: boolean;
  disabled: boolean;
}) {
  const menu = useMenu();
  const all = agentScoped ? g.agentScope : g.allDocuments;
  const Icon = value ? (SPACE_ICONS[value.kind] ?? IconFolder) : IconFolder;
  return (
    <div {...menu.wrapProps}>
      <button
        type="button"
        className="mode-chip space-chip"
        data-tour="spaces"
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-pressed={!!value}
        aria-label={g.inLabel(value?.name ?? all)}
        title={disabled ? g.inDisabled : g.inLabel(value?.name ?? all)}
        disabled={disabled}
        onClick={menu.toggle}
      >
        <Icon />
        <span className="space-chip-name">{value?.name ?? all}</span>
        <IconChevron />
      </button>
      {menu.open && (
        <div className="menu menu-modes menu-spaces" role="menu" aria-label={g.inHint} style={menu.style}>
          <p className="menu-title">{g.inHint}</p>
          {[null, ...spaces].map((sp) => {
            const SpIcon = sp ? (SPACE_ICONS[sp.kind] ?? IconFolder) : IconFolder;
            const on = (value?.id ?? null) === (sp?.id ?? null);
            return (
              <button
                key={sp?.id ?? "all"}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                onClick={() => {
                  onChange(sp?.id ?? null);
                  menu.setOpen(false);
                }}
              >
                <SpIcon />
                <span className="menu-text">
                  <strong>{sp?.name ?? all}</strong>
                  <span>{sp ? sp.description || g.spaceHints[sp.kind] : agentScoped ? g.agentScopeHint : g.allHint}</span>
                </span>
                {on && <IconCheck />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** Choix de l'agent sur l'accueil (ADR-0060) : l'assistant général, puis les agents visibles. */
function AgentPicker({ agents, value, onChange }: { agents: Agent[]; value: Agent | null; onChange: (id: string | null) => void }) {
  const menu = useMenu(320);
  return (
    <div {...menu.wrapProps}>
      <button
        type="button"
        className={`agent-pill ${value ? `tint-${value.color} is-agent` : ""}`}
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-label={`${g.choose} : ${value?.name ?? g.general}`}
        onClick={menu.toggle}
      >
        {value ? <AgentAvatar icon={value.icon} color={value.color} size="xs" /> : <span className="agent-pill-general"><IconBot /></span>}
        <span>{value?.name ?? g.general}</span>
        <IconChevron />
      </button>
      {menu.open && (
        <div className="menu menu-modes menu-agents" role="menu" aria-label={g.choose} style={menu.style}>
          {[null, ...agents].map((ag) => {
            const on = (value?.id ?? null) === (ag?.id ?? null);
            return (
              <button
                key={ag?.id ?? "general"}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                onClick={() => {
                  onChange(ag?.id ?? null);
                  menu.setOpen(false);
                }}
              >
                {ag ? <AgentAvatar icon={ag.icon} color={ag.color} size="sm" /> : <span className="agent-avatar agent-avatar-sm agent-avatar-general"><IconBot /></span>}
                <span className="menu-text">
                  <strong>{ag?.name ?? g.general}</strong>
                  <span>{ag ? ag.description || scopeLabel(ag.scope) : g.generalHint}</span>
                </span>
                {on && <IconCheck />}
              </button>
            );
          })}
          <Link className="menu-foot" to="/agents" onClick={() => menu.setOpen(false)}>
            <IconPlus />
            {g.manage}
          </Link>
        </div>
      )}
    </div>
  );
}

function extension(title: string | null): string | null {
  const m = title?.match(/\.([a-z0-9]{2,4})$/i);
  return m ? m[1].toLowerCase() : null;
}

function Evidence({
  turn,
  rank,
  onClose,
  onCompare,
}: {
  turn: Turn;
  rank: number | null;
  onClose: () => void;
  onCompare?: (c: Citation) => void;
}) {
  // Un seul bouton « Comparer » par document, sur sa première citation.
  const firstOfDoc = new Set<number>();
  const seenDocs = new Set<string>();
  for (const c of [...turn.citations].sort((x, y) => x.rank - y.rank))
    if (!seenDocs.has(c.document_id)) {
      seenDocs.add(c.document_id);
      firstOfDoc.add(c.rank);
    }
  useEffect(() => {
    if (rank != null) document.getElementById(`source-${rank}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [rank]);
  // La page de la source touchée ; d'une source unique, sans rien toucher.
  const shown = rank ?? (turn.citations.length === 1 ? turn.citations[0]!.rank : null);
  return (
    <aside className="sources" aria-label={a.sources}>
      <div className="sources-head">
        <h2>
          <IconAnchor /> {a.evidence}
        </h2>
        <button className="icon-btn" type="button" onClick={onClose} aria-label={a.close} title={a.close}>
          <IconX />
        </button>
      </div>
      <p className="sources-intro">{turn.web ? a.webIntro : a.evidenceIntro}</p>
      {turn.citations.length === 0 && <p className="small muted">{a.noSources}</p>}
      {turn.citations.map((c) => (
        <article key={c.rank} className={`source ${rank === c.rank ? "source-active" : ""}`} id={`source-${c.rank}`}>
          <div className="source-title">
            <span className="cite cite-static">{c.rank}</span>
            <strong>{c.title ?? a.restricted}</strong>
          </div>
          {c.version_tag && (
            <span className={`source-kind version-tag version-tag-${c.version_tag}`}>
              <IconHistory /> {c.version_tag === "ancienne" ? a.versionsUi.tagOld : a.versionsUi.tagNew}
            </span>
          )}
          {c.web && (
            <span className="source-kind">
              <IconGlobe /> {a.webSource}
            </span>
          )}
          {(c.pages || c.source || c.modified) && (
            <div className="source-meta">
              {c.source && <span>{c.source}</span>}
              {c.pages && (
                <span>
                  {c.pages}
                  {c.inferred ? ` · ${a.inferred}` : ""}
                </span>
              )}
              {c.modified && <span>{new Date(c.modified).toLocaleDateString("fr-FR")}</span>}
            </div>
          )}
          {c.warning && (
            <p className="source-warning small" role="note">
              {a.warning(c.warning)}
            </p>
          )}
          {!!c.also_in?.length && (
            <p className="source-twins small">
              {a.alsoIn(c.also_in.length)}{" "}
              {c.also_in.map((d, i) => (
                <span key={d.document_id}>
                  {i > 0 && ", "}
                  <a href={openHref(API, d.document_id, null)} target="_blank" rel="noopener noreferrer">
                    {d.title}
                  </a>
                </span>
              ))}
            </p>
          )}
          {shown === c.rank && c.page_image && !c.version_tag && <SourcePage citation={c} answer={turn.content} calcul={turn.calcul} />}
          {c.excerpt && <Excerpt text={legible(c)} answer={turn.content} rank={c.rank} calcul={turn.calcul} />}
          <div className="source-actions">
            {c.web && c.url ? (
              <a className="btn btn-ghost small" href={c.url} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer">
                <IconOpen /> {a.openPage}
              </a>
            ) : (
              c.title && (
                <a className="btn btn-ghost small" href={openHref(API, c.document_id, c.pages)} target="_blank" rel="noopener noreferrer">
                  <IconOpen /> {a.open}
                </a>
              )
            )}
            {onCompare && !c.web && c.title && (c.versions ?? 1) > 1 && turn.task !== "versions" && firstOfDoc.has(c.rank) && (
              <button type="button" className="btn btn-ghost small" onClick={() => onCompare(c)}>
                <IconHistory /> {a.versionsUi.compare}
              </button>
            )}
          </div>
        </article>
      ))}
    </aside>
  );
}

/** L'extrait tel qu'il se lit : d'un PDF ou d'un scan, sans les coupures du bord de la feuille. Un Word ou un code gardent leurs lignes. */
const legible = (c: Citation): string => (c.pages?.startsWith("page") ? reflow(c.excerpt ?? "") : (c.excerpt ?? ""));

/** La vraie page de la source, avec la phrase surlignée dans l'extrait (ADR-0133). */
function SourcePage({ citation, answer, calcul }: { citation: Citation; answer: string; calcul?: CalcSummary }) {
  const passages = useMemo(
    () => proofPassages(legible(citation), answer, citation.rank, calcClaims(calcul, citation.rank)),
    [citation, answer, calcul],
  );
  return <PageProof citation={citation} passages={passages} />;
}

/** L'extrait de la source, la phrase qui appuie la réponse surlignée et amenée sous les yeux. */
function Excerpt({ text, answer, rank, calcul }: { text: string; answer: string; rank: number; calcul?: CalcSummary }) {
  const box = useRef<HTMLQuoteElement>(null);
  const table = useMemo(() => tableProof(text, answer, rank, calcClaims(calcul, rank)), [text, answer, rank, calcul]);
  const pieces = useMemo(() => highlightProof(text, answer, rank, calcClaims(calcul, rank)), [text, answer, rank, calcul]);
  useEffect(() => {
    const mark = box.current?.querySelector<HTMLElement>("mark, tr.proof");
    if (box.current && mark) box.current.scrollTop = mark.offsetTop - box.current.offsetTop - 44;
  }, [pieces]);
  if (table) return <TableExcerpt table={table} ref={box} />;
  return (
    <blockquote className="excerpt" ref={box} tabIndex={0}>
      {pieces.map((p, i) => (p.hit ? <mark key={i} title={a.proof}>{p.text}</mark> : p.text))}
    </blockquote>
  );
}

function CitePreview({ citation, answer, calcul }: { citation: Citation; answer: string; calcul?: CalcSummary }) {
  const proof = useMemo(() => {
    const excerpt = legible(citation);
    const more = calcClaims(calcul, citation.rank);
    const table = tableProof(excerpt, answer, citation.rank, more);
    if (table) return table.rows.find((r) => r.hit)?.cells.filter(Boolean).join(" · ");
    const hits = highlightProof(excerpt, answer, citation.rank, more).filter((p) => p.hit).map((p) => p.text);
    return hits.slice(0, 2).join(" … ") || undefined; // une bulle : deux phrases au plus, le panneau montre le reste
  }, [citation, answer, calcul]);
  return (
    <span className="cite-pop" role="tooltip">
      <strong>{citation.title ?? a.restricted}</strong>
      {citation.web && citation.source && <span className="muted">{`${a.webSource} · ${citation.source}`}</span>}
      {citation.pages && <span className="muted">{citation.pages}</span>}
      {citation.excerpt && <span className="cite-pop-excerpt">{proof ? <mark>{proof}</mark> : legible(citation)}</span>}
    </span>
  );
}

/** La réponse est peut-être dans un document encore à étudier. Sur batterie, attendre ne suffirait pas (ADR-0151). */
function RefiningNote({ n }: { n: number }) {
  const { data } = useQuery({ ...indexingQuery, enabled: false });
  return <div className="msg-note" role="note">{(data?.battery ? a.refiningOnBattery : a.refining)(n)}</div>;
}

function Answer({
  turn,
  question,
  conversationId,
  active,
  onCite,
  onSources,
  onFeedback,
  onRetry,
  onAsk,
  onFollow,
  onDescribe,
  reveal,
  onRevealed,
}: {
  turn: Turn;
  /** Question à laquelle répond ce tour (réécrite par le serveur dans une suite). */
  question?: string;
  conversationId: string | null;
  active: boolean;
  onCite: (rank: number) => void;
  onSources: () => void;
  onFeedback: (value: number | null) => void;
  onRetry?: () => void;
  /** Suite demandée d'un bouton (corriger, retirer) : dernière réponse seulement. */
  onAsk?: (question: string) => void;
  /** La même suite, demandée depuis l'aperçu : il se rouvre sur le nouveau résultat. */
  onFollow?: (question: string) => void;
  /** Site : formulaire proposé quand les documents ne suffisent pas. */
  onDescribe?: () => void;
  /** Résultat à montrer dès qu'il est prêt (site demandé par le formulaire, retouche enregistrée). */
  reveal?: boolean;
  onRevealed?: () => void;
}) {
  const [toast, setToast] = useToast(1800);
  // Aperçu au survol, propre à chaque renvoi : un même numéro cité deux fois n'ouvre qu'un aperçu.
  const [hover, setHover] = useState<string | null>(null);
  // S'ouvre du côté où il tient : sous une réponse courte, le menu vers le haut perdait ses premières lignes.
  const menu = useMenu(250);
  const [previewing, setPreviewing] = useState(false);
  const [sharing, setSharing] = useState(false);
  // Actions suggérées (ADR-0062) : ouvertes à la demande, jamais créées sans validation.
  const [actions, setActions] = useState(false);
  const byRank = new Map(turn.citations.map((c) => [c.rank, c]));
  const local = (turn.model?.locality ?? turn.locality) !== "external";
  // « IA en ligne Archivexa » se suffit : pas de « IA en ligne · IA en ligne Archivexa ».
  const aiKind = local ? a.local : a.external;
  const aiName = turn.model?.name;
  const documents = [...new Map(turn.citations.filter((c) => c.title).map((c) => [c.web ? c.url : c.document_id, c])).values()];
  const webOnly = documents.length > 0 && documents.every((c) => c.web);
  const done = turn.status === "done";
  const described = done && !turn.insufficient && turn.made?.site;
  const showable = done && !!turn.livrable && !!turn.messageId && !turn.insufficient;
  useEffect(() => {
    if (!reveal) return;
    onRevealed?.();
    if (showable && RUNNABLE_CODE.test(turn.content)) setPreviewing(true);
  }, [reveal, showable]);
  // Lecture à voix haute, pour qui lit difficilement ou a les mains prises.
  const [reading, setReading] = useState(false);
  const readingRef = useRef(false);
  readingRef.current = reading;
  useEffect(() => () => void (readingRef.current && lireStop()), []);
  async function listen() {
    if (reading) return lireStop();
    // Le texte lu ne quitte jamais l'appareil : sans voix installée, on le dit plutôt que de l'envoyer ailleurs.
    if (!(await voixSurAppareil())) return setToast(a.listenNoVoice);
    setReading(true);
    await lire(turn.content);
    setReading(false);
  }

  async function copy() {
    setToast((await copyText(plainText(turn.content))) ? a.copied : a.copyFailed);
  }

  // Feuille de partage du téléphone (ADR-0048) : la réponse et ses sources, en texte lisible.
  async function share() {
    const body = plainText(turn.content);
    const sources = documents.map((c) => (c.web ? `• ${c.title} — ${c.url}` : `• ${c.title}`)).join("\n");
    const parts = [body, turn.calcul && `${a.calcul.title}\n${calcText(turn.calcul)}`, sources && `${a.shareSources}\n${sources}`];
    const result = await shareText(a.shareTitle, parts.filter(Boolean).join("\n\n"));
    if (result === "unsupported") await copy();
  }

  async function rate(value: number) {
    if (!turn.messageId) return;
    const next = turn.feedback === value ? 0 : value;
    try {
      await api(`/messages/${turn.messageId}/feedback`, { method: "POST", body: JSON.stringify({ value: next }) });
      onFeedback(next || null);
      if (next) setToast(a.thanks);
    } catch {
      setToast(a.actionFailed);
    }
  }

  const cite = (rank: number, key: string) => {
    const c = byRank.get(rank);
    // Pendant la réponse, les sources ne sont pas encore connues : un repère discret garde la place du
    // renvoi (le texte ne saute pas quand elles arrivent). Une fois la réponse finie, un renvoi inconnu disparaît.
    if (!c)
      return turn.status === "streaming" ? (
        <sup key={key} className="cite cite-pending" aria-hidden>
          {rank}
        </sup>
      ) : null;
    return (
      <span key={key} className="cite-wrap" onMouseEnter={() => setHover(key)} onMouseLeave={() => setHover(null)}>
        <button
          type="button"
          className="cite"
          onClick={() => {
            setHover(null); // le panneau des sources s'ouvre : l'aperçu ne reste pas par-dessus
            onCite(rank);
          }}
          onFocus={() => setHover(key)}
          onBlur={() => setHover(null)}
          aria-label={`${a.source} ${rank}${c.title ? ` : ${c.title}` : ""}`}
        >
          {rank}
        </button>
        {hover === key && <CitePreview citation={c} answer={turn.content} calcul={turn.calcul} />}
      </span>
    );
  };

  const searching = turn.status === "streaming" && !turn.content;
  return (
    <div className={`answer-row ${active ? "msg-active" : ""}`}>
      <ThemedLogo className="answer-avatar" thinking={turn.status === "streaming"} />
      <div className={`msg msg-answer ${turn.insufficient && !turn.general ? "msg-insufficient" : ""}`}>
        {turn.rewritten && <div className="msg-note">{a.rewritten(turn.rewritten)}</div>}
        {turn.periods && turn.periods.length > 1 && <div className="msg-note">{a.periods(turn.periods)}</div>}
        {turn.reworked && <div className="msg-note">{a.reworked}</div>}
        {done && turn.discussion && turn.content && (
          <div className="msg-note discussion-note" role="note">
            <IconChat /> {turn.citations.length ? a.discussionNoteDocs : a.discussionNote}
          </div>
        )}
        {turn.general && (
          <div className="msg-note web-note general-note" role="note">
            <IconAlert /> {a.generalNote}
          </div>
        )}
        {turn.papers?.map((id) => <PaperAlert key={id} documentId={id} />)}
        {done && turn.web && !turn.insufficient && (
          <div className="msg-note web-note" role="note">
            <IconGlobe /> {a.webNote}
          </div>
        )}
        {turn.deep && (
          <DeepProgress
            deep={turn.deep}
            streaming={turn.status === "streaming"}
            interrupted={turn.status === "stopped" || turn.status === "error"}
            writing={!!turn.content}
          />
        )}
        {turn.versions && <VersionsCard summary={turn.versions} />}
        {turn.status === "streaming" && !turn.deep && (
          <ThinkingIndicator stage={stageOf({ progress: turn.progress, writing: !!turn.content, webPhase: turn.webPhase, webQuery: turn.webQuery })} />
        )}
        {searching && turn.deep && <span className="visually-hidden">{a.searching}</span>}
        {searching && (!turn.deep || turn.deep.writing) && <AnswerSkeleton />}
        {done && turn.insufficient && turn.task === "site" && onDescribe && (
          <div className="site-help">
            <p>{a.site.noDocument}</p>
            <button type="button" className="btn btn-primary small" onClick={onDescribe}>{a.site.open}</button>
          </div>
        )}
        {done && turn.insufficient && !turn.general && !turn.citations.length ? (
          <div className="insufficient-card">
            <IconAlert />
            <div className="answer-text">
              <Markdown text={turn.content} cite={cite} />
            </div>
          </div>
        ) : (
          turn.content && (
            <div className="answer-text">
              <Markdown text={described ? turn.content.split("\n```")[0]!.trim() : turn.content} cite={cite} fold={turn.livrable === "site"} after={turn.status === "streaming" ? <span className="caret" aria-hidden /> : null} />
            </div>
          )
        )}
        {described && turn.messageId && (
          <SiteCard content={turn.content} name={described.description?.name || a.modes.site!.label} onOpen={() => setPreviewing(true)} />
        )}
        {turn.calcul && !turn.insufficient && (
          <Calculation sheet={turn.calcul} question={question} live={turn.status === "streaming"} onCite={onCite} onAsk={onAsk} />
        )}
        {done && turn.unproven && (
          <div className="alert alert-warn small" role="note">
            {a.unproven}
          </div>
        )}
        {done && turn.webIssue && (
          <div className={turn.webIssue === "indisponible" ? "alert alert-warn small" : "msg-note"} role="note">
            {turn.webIssue === "indisponible" ? a.webUnavailable : a.webNothing}
          </div>
        )}
        {done && turn.insufficient && (turn.unread ?? 0) > 0 && (
          <div className="alert alert-warn small" role="note">
            {a.unread(turn.unread ?? 0)}
          </div>
        )}
        {done && turn.insufficient && (turn.refining ?? 0) > 0 && (
          <RefiningNote n={turn.refining ?? 0} />
        )}
        {done && turn.insufficient && !turn.general && !turn.citations.length && <InsufficientHelp candidates={turn.candidates ?? null} />}
        {done && turn.general && (
          <details className="general-help">
            <summary>{a.generalHelp}</summary>
            <InsufficientHelp candidates={turn.candidates ?? null} />
          </details>
        )}
        {turn.papers?.map((id) => <PaperCard key={id} documentId={id} />)}
        {done && turn.content.includes("⟦") && (
          <div className="msg-note reconstructed-note">
            <span className="reconstructed-swatch" aria-hidden />
            {a.reconstructedNote}
          </div>
        )}
        {turn.status === "stopped" && <div className="alert alert-warn small">{a.stopped}</div>}
        {turn.status === "error" && <div className="alert alert-error small" role="alert">{turn.error}</div>}
        {turn.status === "error" && turn.aiDown && isDesktop() && <LocalAiOffer onRetry={onRetry} />}
        {done && turn.incomplete && (
          <div className="alert alert-warn small" role="note">
            {a.incomplete}
          </div>
        )}
        {onRetry && (turn.status === "stopped" || turn.status === "error" || (done && turn.incomplete)) && (
          <button type="button" className="btn btn-ghost small retry-btn" onClick={onRetry}>
            <IconRefresh /> {a.retry}
          </button>
        )}
        {done && documents.length > 0 && (
          <div className="grounding">
            <span className="grounding-label">
              {webOnly ? <IconGlobe /> : <IconAnchor />} {webOnly ? a.groundedWeb(documents.length) : a.grounded(documents.length)}
            </span>
            {documents.slice(0, 4).map((c) => (
              <button key={c.web ? c.url : c.document_id} type="button" className={`doc-chip ${c.web ? "doc-chip-web" : ""}`} onClick={() => onCite(c.rank)} title={c.web ? c.url : (c.title ?? "")}>
                {c.web ? <IconGlobe /> : extension(c.title) ? <span className="doc-ext">{extension(c.title)}</span> : <IconFile />}
                <span className="doc-chip-name">{c.title}</span>
                {!c.web && citedPages(turn.citations, c.document_id) && (
                  <span className="doc-chip-page">{a.atPage(citedPages(turn.citations, c.document_id))}</span>
                )}
              </button>
            ))}
          </div>
        )}
        {done && turn.masking && <MaskedNote report={turn.masking} />}
        {done && turn.livrable && turn.messageId && conversationId && !turn.insufficient && (
          <div className="production-files" role="group" aria-label={a.files.title}>
            {!described && (
              <button type="button" className="btn btn-primary small" onClick={() => setPreviewing(true)}>
                <IconEye /> {isWorkshop(turn.livrable) && RUNNABLE_CODE.test(turn.content) ? a.preview.seeResult : a.preview.open}
              </button>
            )}
            {(turn.livrable === "site" || (turn.livrable === "code" && RUNNABLE_CODE.test(turn.content))) && (
              <button type="button" className={`btn small ${described ? "btn-primary" : "btn-ghost"}`} onClick={() => setSharing(true)} title={t.partage.hint}>
                <IconShare /> {t.partage.button}
              </button>
            )}
            {productionFiles(turn.livrable, turn.content.includes("```"), !!turn.made?.site).map(({ format, label }) => (
              <a
                key={format}
                className="btn btn-ghost small"
                href={`${API}/conversations/${conversationId}/messages/${turn.messageId}/fichier?format=${format}`}
                download
                title={a.files.hints[label]}
              >
                <IconDownload /> {a.files.labels[label]}
              </a>
            ))}
            <p className="production-hint">{a.files.note[turn.made?.site ? "site-decrit" : turn.livrable]}</p>
          </div>
        )}
        {done && turn.made && !turn.insufficient && <WorkshopNotes made={turn.made} onAsk={onAsk} />}
        {/* Code exécutable dans une réponse ordinaire (discussion…) : son résultat, comme un artefact (ADR-0088). */}
        {done && !turn.livrable && turn.messageId && conversationId && RUNNABLE_CODE.test(turn.content) && (
          <div className="production-files">
            <button type="button" className="btn btn-primary small" onClick={() => setPreviewing(true)}>
              <IconEye /> {a.preview.seeResult}
            </button>
          </div>
        )}
        {sharing && turn.messageId && conversationId && (
          <ShareLink conversationId={conversationId} messageId={turn.messageId} onClose={() => setSharing(false)} />
        )}
        {previewing && turn.messageId && conversationId && (
          <ProductionPreview
            conversationId={conversationId}
            messageId={turn.messageId}
            livrable={turn.livrable ?? "code"}
            vue={turn.livrable ? undefined : "code"}
            onClose={() => setPreviewing(false)}
            onAsk={onFollow}
          />
        )}
        {done && (
          <div className="answer-foot">
            {turn.citations.length > 0 && (
              <button type="button" className="btn btn-ghost small" onClick={onSources}>
                {a.sourcesCount(turn.citations.length)}
              </button>
            )}
            <button type="button" className="icon-btn" onClick={() => void copy()} title={a.copy} aria-label={a.copy}>
              <IconCopy />
            </button>
            {lecturePossible() && turn.content && (
              <button type="button" className="icon-btn" aria-pressed={reading} onClick={() => void listen()} title={reading ? a.listenStop : a.listen} aria-label={reading ? a.listenStop : a.listen}>
                {reading ? <IconStop /> : <IconListen />}
              </button>
            )}
            {canShare() && (
              <button type="button" className="icon-btn" onClick={() => void share()} title={a.share} aria-label={a.share}>
                <IconShare />
              </button>
            )}
            {onRetry && (
              <button type="button" className="icon-btn" onClick={onRetry} title={a.retry} aria-label={a.retry}>
                <IconRefresh />
              </button>
            )}
            {turn.messageId && !turn.insufficient && (
              <button
                type="button"
                className={`btn btn-ghost small actions-btn ${actions ? "is-open" : ""}`}
                aria-expanded={actions}
                onClick={() => setActions(!actions)}
                title={t.actions.buttonTitle}
              >
                <IconSuggest />
                {t.actions.button}
                {!!turn.actionsCount && !actions && <span className="tab-count">{turn.actionsCount}</span>}
              </button>
            )}
            {turn.messageId && conversationId && (
              <div {...menu.wrapProps}>
                <button
                  type="button"
                  className="icon-btn"
                  aria-haspopup="menu"
                  aria-expanded={menu.open}
                  title={a.exportMenu}
                  aria-label={a.exportMenu}
                  onClick={menu.toggle}
                >
                  <IconDownload />
                </button>
                {menu.open && (
                  <div className="menu menu-end" role="menu" aria-label={a.export} style={menu.style}>
                    {(
                      [
                        ["pdf", "PDF"],
                        ["docx", "Word"],
                        ["md", "Markdown"],
                      ] as const
                    ).map(([format, label]) => (
                      <a
                        key={format}
                        role="menuitem"
                        href={`${API}/conversations/${conversationId}/export?format=${format}&message_id=${turn.messageId}`}
                        download
                        title={a.exportTitle(label)}
                        onClick={() => menu.setOpen(false)}
                      >
                        <IconDownload /> {label}
                      </a>
                    ))}
                    {/* Toute réponse peut aussi devenir un classeur ou une présentation (ADR-0086). */}
                    {(
                      [
                        ["xlsx", "Excel"],
                        ["pptx", "PowerPoint"],
                      ] as const
                    ).map(([format, label]) => (
                      <a
                        key={format}
                        role="menuitem"
                        href={`${API}/conversations/${conversationId}/messages/${turn.messageId}/fichier?format=${format}`}
                        download
                        title={a.exportTitle(label)}
                        onClick={() => menu.setOpen(false)}
                      >
                        <IconDownload /> {label}
                      </a>
                    ))}
                  </div>
                )}
              </div>
            )}
            {turn.messageId && (
              <span className="answer-votes">
                <span className="sep" />
                <button type="button" className="icon-btn" aria-pressed={turn.feedback === 1} onClick={() => void rate(1)} title={a.useful} aria-label={a.useful}>
                  <IconThumbUp />
                </button>
                <button type="button" className="icon-btn" aria-pressed={turn.feedback === -1} onClick={() => void rate(-1)} title={a.notUseful} aria-label={a.notUseful}>
                  <IconThumbDown />
                </button>
              </span>
            )}
            {(turn.model || turn.locality) && (
              <span className={`badge ${local ? "badge-ok" : "badge-warn"}`} title={turn.model?.name}>
                {!aiName ? aiKind : aiName.startsWith(aiKind) ? aiName : `${aiKind} · ${aiName}`}
              </span>
            )}
          </div>
        )}
        {actions && turn.messageId && <ActionsCard messageId={turn.messageId} onClose={() => setActions(false)} />}
        {toast && (
          <div className="toast" role="status">
            {toast}
          </div>
        )}
      </div>
    </div>
  );
}

function StepMark({ state }: { state: "done" | "active" | "pending" }) {
  return (
    <span className={`deep-mark deep-mark-${state}`} aria-hidden>
      {state === "done" ? <IconCheck /> : state === "active" ? <span className="spinner" /> : null}
    </span>
  );
}

/**
 * Recherche approfondie (ADR-0061) : la démarche se déroule sous les yeux de l'utilisateur (plan, puis
 * chaque recherche cochée avec ce qu'elle a apporté, puis la rédaction), puis se replie en une ligne
 * « Démarche : n recherches » une fois le rapport écrit.
 */
function DeepProgress({
  deep,
  streaming,
  interrupted,
  writing,
}: {
  deep: DeepState;
  streaming: boolean;
  interrupted: boolean;
  writing: boolean;
}) {
  const d = a.deep;
  const total = deep.searches.length;
  const done = deep.searches.filter((s) => s.done).length;
  const passages = deep.searches.reduce((n, s) => n + (s.done ? s.trouves : 0), 0);
  const redaction = writing || !!deep.writing || (total > 0 && done === total);
  const progress = deep.plan === null ? 6 : 14 + (total ? (72 * done) / total : 0) + (writing ? 14 : 0);
  const steps = (
    <ol className="deep-steps">
      <li className="deep-step">
        <StepMark state={deep.plan === null ? "active" : "done"} />
        <span className="deep-label">{deep.plan === null ? d.planning : d.planned(deep.plan.length + 1)}</span>
      </li>
      {deep.searches.map((s, i) => (
        <li key={i} className={`deep-step deep-search ${s.done ? "is-done" : ""}`} style={{ "--i": i } as CSSProperties}>
          <StepMark state={s.done ? "done" : i === done && streaming ? "active" : "pending"} />
          <span className="deep-label">
            {i === 0 && <span className="deep-tag">{d.question}</span>}
            {s.question}
          </span>
          {s.done && <span className={`deep-found ${s.trouves ? "" : "is-empty"}`}>{d.found(s.trouves)}</span>}
        </li>
      ))}
      {redaction && (
        <li className="deep-step deep-writing">
          <StepMark state={streaming ? "active" : interrupted ? "pending" : "done"} />
          <span className="deep-label">{d.writing}</span>
        </li>
      )}
    </ol>
  );
  if (streaming)
    return (
      <section className="deep-card is-live" aria-label={d.title} aria-busy="true">
        <header className="deep-head">
          <IconDeep /> <strong>{d.title}</strong>
          {total > 0 && <span className="deep-count">{`${done}/${total}`}</span>}
        </header>
        <div className="deep-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress)}>
          <span style={{ transform: `scaleX(${progress / 100})` }} />
        </div>
        {steps}
      </section>
    );
  return (
    <details className="deep-card is-done">
      <summary className="deep-head">
        <IconDeep /> <span>{interrupted ? `${a.deepInterrupted} · ${d.summary(total, passages)}` : d.summary(total, passages)}</span>
        <IconChevron />
      </summary>
      {steps}
    </details>
  );
}

function versionWhen(v: VersionRef): string {
  const when = new Date(v.date);
  const date = when.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  const time = when.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  // Numéro lisible donné par la source (« version 3 ») ; sinon la date et l'heure d'indexation.
  return v.label.startsWith("du ") ? `${date}, ${time}` : `${v.label[0]!.toUpperCase()}${v.label.slice(1)} · ${date}`;
}

/** Relevé des changements entre deux versions (ADR-0061) : ancien texte barré, nouveau souligné. */
function VersionsCard({ summary }: { summary: VersionsSummary }) {
  const v = a.versionsUi;
  if (!summary.ancienne) return null; // une seule version : la réponse le dit
  const total = summary.ajouts + summary.retraits + summary.modifications;
  const hidden = total - summary.changements.length;
  return (
    <section className="versions-card" aria-label={`${v.title} : ${summary.document.title}`}>
      <header className="versions-head">
        <IconHistory /> <strong>{v.title}</strong>
        <span className="versions-doc" title={summary.document.title}>
          {summary.document.title}
        </span>
      </header>
      <div className="versions-span">
        <span className="version-pill version-pill-old">
          <small>{v.from}</small>
          {versionWhen(summary.ancienne)}
        </span>
        <span className="versions-arrow" aria-hidden>
          →
        </span>
        <span className="version-pill version-pill-new">
          <small>{v.to}</small>
          {versionWhen(summary.actuelle)}
        </span>
      </div>
      {total > 0 && (
        <div className="versions-stats">
          {summary.ajouts > 0 && <span className="vstat vstat-ajout">{v.added(summary.ajouts)}</span>}
          {summary.retraits > 0 && <span className="vstat vstat-retrait">{v.removed(summary.retraits)}</span>}
          {summary.modifications > 0 && <span className="vstat vstat-modification">{v.changed(summary.modifications)}</span>}
        </div>
      )}
      {summary.changements.length === 0 ? (
        <p className="small muted">{v.none}</p>
      ) : (
        <ol className="versions-list">
          {summary.changements.map((c, i) => (
            <li key={i} className={`vchange vchange-${c.type}`} style={{ "--i": i } as CSSProperties}>
              <span className="vchange-kind">{v.kinds[c.type]}</span>
              <div className="vchange-text">
                {c.avant && (
                  <del>
                    <span className="visually-hidden">{`${v.before} : `}</span>
                    {c.avant}
                  </del>
                )}
                {c.apres && (
                  <ins>
                    <span className="visually-hidden">{`${v.after} : `}</span>
                    {c.apres}
                  </ins>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
      {hidden > 0 && <p className="small muted versions-more">{v.more(hidden)}</p>}
      {summary.tronque && <p className="small muted">{v.truncated}</p>}
    </section>
  );
}
