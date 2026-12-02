/** Fenêtre Ragoria pour Windows (Tauri, ADR-0033) : liste fermée de commandes natives. */
import { invoke, isTauri } from "@tauri-apps/api/core";

export const isDesktop = (): boolean => {
  try {
    return isTauri();
  } catch {
    return false;
  }
};

export type DesktopInfo = { version: string; data_dir: string; autostart: boolean };

export const desktop = {
  openSession: () => invoke<void>("open_session"),
  pickFolder: () => invoke<string | null>("pick_folder"),
  openDataDir: () => invoke<void>("open_data_dir"),
  openLogs: () => invoke<void>("open_logs"),
  info: () => invoke<DesktopInfo>("app_info"),
};
