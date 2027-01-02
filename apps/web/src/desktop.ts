// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/** Fenêtre Ragoria pour Windows (Tauri, ADR-0033) : liste fermée de commandes natives. */
import { invoke, isTauri } from "@tauri-apps/api/core";

export const isDesktop = (): boolean => {
  try {
    return isTauri();
  } catch {
    return false;
  }
};

export type DesktopInfo = {
  version: string;
  data_dir: string;
  autostart: boolean;
  /** Rappels du matin avant une échéance (ADR-0095). */
  reminders: boolean;
  /** Raccourci clavier voulu, et touches réellement obtenues : absentes si un autre logiciel les a prises. */
  shortcut: boolean;
  shortcut_keys: string | null;
};
export type DesktopOption = "demarrage" | "raccourci" | "rappels";

export const desktop = {
  openSession: () => invoke<void>("open_session"),
  pickFolder: () => invoke<string | null>("pick_folder"),
  openDataDir: () => invoke<void>("open_data_dir"),
  openLogs: () => invoke<void>("open_logs"),
  info: () => invoke<DesktopInfo>("app_info"),
  setOption: (name: DesktopOption, on: boolean) => invoke<DesktopInfo>("set_option", { name, on }),
};

/** Ce que la fenêtre annonce à la page : fichiers reçus de Windows, raccourci clavier, rappel touché. */
export const DESKTOP_EVENTS = { opened: "ragoria-ouvrir", question: "ragoria-question", deadlines: "ragoria-echeances", updates: "ragoria-mises-a-jour" } as const;

export type OpenedFile = { id: string; name: string; size: number; document_id: string | null };
export type OpenedFolder = { id: string; name: string; path: string; count: number | null };
export type Opened = { files: OpenedFile[]; folders: OpenedFolder[] };

export type FolderKind = "documents" | "telechargements" | "bureau" | "onedrive" | "dropbox" | "googledrive" | "nextcloud";
export type PcFolder = {
  kind: FolderKind;
  name: string;
  path: string;
  count: number;
  complete: boolean;
  cloud: number;
  kinds: Partial<Record<"pdf" | "word" | "excel" | "powerpoint" | "photos" | "textes", number>>;
  newest: number | null;
  added: boolean;
};
