// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Icônes Lucide (licence ISC), intégrées au paquet : aucune ressource externe, CSP stricte.
// Grille de 24, coins arrondis, trait fin régulier : un seul dessin pour toute l'interface.
import { createElement } from "react";
import {
  Anchor, ArrowLeft, ArrowRight, ArrowUp, Camera, HardDrive, Images, ScanLine, Share, Share2, Smartphone, Check, ChevronDown, CircleHelp, Clock, Columns2, Copy, Cpu, Database, Download,
  ExternalLink, File, FileText, Globe, Layers, LayoutDashboard, Lock, LogOut, Mail, Menu, MessageSquare, Mic,
  Moon, PanelLeft, Paperclip, Pencil, Plus, RefreshCw, ScrollText, Search, Settings, ShieldCheck,
  Square, Table, ThumbsDown, ThumbsUp, Trash2, TriangleAlert, Upload, X,
  Archive, BookOpen, Bot, Briefcase, Building2, ChartColumn, Folder, FolderKanban, Heart, Landmark, Lightbulb,
  PenLine, Scale, Sparkles, Stamp, Users, UsersRound, UserRound,
  History, Split, Telescope,
  ArrowDown, Ban, CalendarDays, Circle, CircleCheck, ClipboardCheck, Flag, Hourglass, ListTodo, MessageCircle,
  BatteryMedium, Undo2, WandSparkles, Workflow,
  AppWindow, Monitor, Eye, FileCode2, FileSpreadsheet, Presentation, MailOpen, SlidersHorizontal, Volume2, Ellipsis, KeyRound, Plug, Power,
  ZoomIn, ZoomOut,
} from "lucide";

type Node = readonly (readonly [string, Record<string, string | number | undefined>])[];
type P = { title?: string };

const icon = (node: Node) =>
  function Icon({ title }: P) {
    return (
      // Taille par défaut : la feuille de style l'emporte, mais une icône oubliée ne remplit jamais sa carte.
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"
        strokeLinejoin="round" aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
        {title && <title>{title}</title>}
        {/* pathLength : chaque trait se retrace au clic (animation .clic). */}
        {node.map(([tag, attrs], i) => createElement(tag, { ...attrs, key: i, pathLength: 1 }))}
      </svg>
    );
  };

export const IconChat = icon(MessageSquare);
export const IconDashboard = icon(LayoutDashboard);
export const IconSources = icon(Database);
export const IconDocuments = icon(FileText);
export const IconAdmin = icon(Settings);
export const IconLogout = icon(LogOut);
export const IconTheme = icon(Moon);
export const IconSend = icon(ArrowUp);
export const IconMic = icon(Mic);
export const IconStop = icon(Square);
export const IconCopy = icon(Copy);
export const IconOpen = icon(ExternalLink);
export const IconPlus = icon(Plus);
export const IconClip = icon(Paperclip);
export const IconGlobe = icon(Globe);
export const IconEdit = icon(Pencil);
export const IconTrash = icon(Trash2);
export const IconAudit = icon(ScrollText);
export const IconDownload = icon(Download);
export const IconUpload = icon(Upload);
export const IconSearch = icon(Search);
export const IconMenu = icon(Menu);
export const IconSidebar = icon(PanelLeft);
export const IconCheck = icon(Check);
export const IconThumbUp = icon(ThumbsUp);
export const IconThumbDown = icon(ThumbsDown);
export const IconQuestion = icon(CircleHelp);
export const IconLayers = icon(Layers);
export const IconCompare = icon(Columns2);
export const IconClock = icon(Clock);
// Analyses avancées (ADR-0061)
export const IconDeep = icon(Telescope);
export const IconSplit = icon(Split);
export const IconHistory = icon(History);
// Workflows (ADR-0062)
export const IconTasks = icon(ListTodo);
export const IconCircle = icon(Circle);
export const IconCircleCheck = icon(CircleCheck);
export const IconValidation = icon(ClipboardCheck);
export const IconWorkflow = icon(Workflow);
export const IconCalendar = icon(CalendarDays);
export const IconFlag = icon(Flag);
export const IconWaiting = icon(Hourglass);
export const IconComment = icon(MessageCircle);
export const IconUndo = icon(Undo2);
export const IconBan = icon(Ban);
export const IconSuggest = icon(WandSparkles);
export const IconDown = icon(ArrowDown);
export const IconUp = icon(ArrowUp);
export const IconTable = icon(Table);
// Productions (ADR-0086).
export const IconSheet = icon(FileSpreadsheet);
export const IconSlides = icon(Presentation);
export const IconWebPage = icon(AppWindow);
export const IconCode = icon(FileCode2);
export const IconPen = icon(PenLine);
export const IconPaper = icon(MailOpen);
export const IconManage = icon(SlidersHorizontal);
export const IconMore = icon(Ellipsis);
export const IconKey = icon(KeyRound);
export const IconPlug = icon(Plug);
export const IconPower = icon(Power);
export const IconListen = icon(Volume2);
export const IconEye = icon(Eye);
export const IconShield = icon(ShieldCheck);
export const IconAnchor = icon(Anchor);
export const IconLock = icon(Lock);
export const IconAlert = icon(TriangleAlert);
export const IconRefresh = icon(RefreshCw);
export const IconBattery = icon(BatteryMedium);
export const IconFile = icon(File);
export const IconX = icon(X);
export const IconChevron = icon(ChevronDown);
export const IconModel = icon(Cpu);
export const IconCamera = icon(Camera);
export const IconImages = icon(Images);
export const IconScan = icon(ScanLine);
export const IconShareIos = icon(Share);
export const IconShare = icon(Share2);
export const IconMail = icon(Mail);
export const IconPhone = icon(Smartphone);
export const IconDrive = icon(HardDrive);
export const IconDesktop = icon(Monitor);
export const IconLeft = icon(ArrowLeft);
export const IconRight = icon(ArrowRight);
export const IconBot = icon(Bot);
export const IconSparkle = icon(Sparkles);
export const IconFolder = icon(Folder);
export const IconZoomIn = icon(ZoomIn);
export const IconZoomOut = icon(ZoomOut);
/** La flèche tracée à la main du site : « c'est écrit ici ». */
export const IconHere = icon([
  ["path", { d: "M4 5.5c7-1.8 12 1.8 12.4 12" }],
  ["path", { d: "m11.8 13.6 4.7 4.2 3.4-5.4" }],
]);

/** Icônes proposées pour un agent (ADR-0060) : mêmes clés que urag_core.agents.ICONS. */
export const AGENT_ICONS: Record<string, ReturnType<typeof icon>> = {
  sparkle: IconSparkle,
  balance: icon(Scale),
  people: icon(Users),
  shield: IconShield,
  stamp: icon(Stamp),
  archive: icon(Archive),
  bank: icon(Landmark),
  pen: icon(PenLine),
  chart: icon(ChartColumn),
  book: icon(BookOpen),
  briefcase: icon(Briefcase),
  chat: IconChat,
  lightbulb: icon(Lightbulb),
  globe: IconGlobe,
  heart: icon(Heart),
  gear: IconAdmin,
};

/** Icône du type d'espace : général, équipe, client, projet, personnel (Mes documents). */
export const SPACE_ICONS: Record<string, ReturnType<typeof icon>> = {
  general: IconFolder,
  equipe: icon(UsersRound),
  client: icon(Building2),
  projet: icon(FolderKanban),
  personnel: icon(UserRound),
};
