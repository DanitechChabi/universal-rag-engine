//! Ragoria pour Windows (ADR-0033) : fenêtre, zone de notification, instance unique, démarrage avec
//! Windows, notifications, sélection de dossiers, mises à jour ; les services sont confiés au lanceur.

mod backend;

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;

use backend::{Backend, Status};
use serde::Serialize;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt as _};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_opener::OpenerExt;

static BACKEND: OnceLock<Backend> = OnceLock::new();
static QUITTING: AtomicBool = AtomicBool::new(false);
static HIDE_NOTICE_SHOWN: AtomicBool = AtomicBool::new(false);
static UPDATER_ON: AtomicBool = AtomicBool::new(false);
const HIDDEN_ARG: &str = "--hidden";

fn backend() -> &'static Backend {
    BACKEND.get().expect("lanceur non initialisé")
}

pub(crate) fn is_quitting() -> bool {
    QUITTING.load(Ordering::SeqCst)
}

fn main_window(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window("main")
}

fn show(app: &AppHandle) {
    if let Some(w) = main_window(app) {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}

/// Seules les pages du service local (127.0.0.1) et l'écran de démarrage s'ouvrent dans la fenêtre ;
/// tout autre lien part dans le navigateur par défaut.
fn is_internal(url: &Url) -> bool {
    match url.scheme() {
        "tauri" | "asset" => true,
        "http" | "https" => matches!(url.host_str(), Some("127.0.0.1") | Some("tauri.localhost")),
        _ => false,
    }
}

fn open_session_in(app: &AppHandle) -> Result<(), String> {
    let target = backend().session_url()?;
    let url = Url::parse(&target).map_err(|e| e.to_string())?;
    main_window(app).ok_or("fenêtre principale absente")?.navigate(url).map_err(|e| e.to_string())
}

pub(crate) fn on_backend_ready(app: &AppHandle) {
    if let Err(e) = open_session_in(app) {
        let _ = app.dialog().message(e).title("Ragoria").kind(MessageDialogKind::Error).blocking_show();
        return;
    }
    let visible = main_window(app).and_then(|w| w.is_visible().ok()).unwrap_or(false);
    if !visible {
        let _ = app.notification().builder().title("Ragoria").body("Ragoria est prêt.").show();
    }
}

pub(crate) fn on_backend_crash(app: &AppHandle, message: &str) {
    let app = app.clone();
    let message = message.to_string();
    std::thread::spawn(move || {
        if let Some(w) = main_window(&app) {
            let _ = w.navigate(splash_url(&app));
        }
        show(&app);
        let restart = app
            .dialog()
            .message(format!("{message}\n\nRedémarrer le service local ?"))
            .title("Ragoria")
            .kind(MessageDialogKind::Error)
            .buttons(MessageDialogButtons::OkCancelCustom("Redémarrer".into(), "Plus tard".into()))
            .blocking_show();
        if restart {
            backend().start(app.clone());
        }
    });
}

fn splash_url(app: &AppHandle) -> Url {
    // Adresse de la page embarquée selon la plateforme (tauri://localhost ou http://tauri.localhost).
    let base = if cfg!(windows) { "http://tauri.localhost/" } else { "tauri://localhost/" };
    let _ = app;
    Url::parse(base).expect("adresse de l'écran de démarrage")
}

// ------------------------------------------------------------------ commandes (liste fermée)

#[tauri::command]
fn backend_status() -> Status {
    backend().status()
}

#[tauri::command]
fn restart_backend(app: AppHandle) {
    std::thread::spawn(move || backend().start(app));
}

#[tauri::command]
fn open_session(app: AppHandle) -> Result<(), String> {
    open_session_in(&app)
}

#[tauri::command]
async fn pick_folder(app: AppHandle) -> Option<String> {
    let picked = app.dialog().file().set_title("Choisir un dossier à indexer").blocking_pick_folder();
    picked.and_then(|p| p.into_path().ok()).map(|p| p.to_string_lossy().into_owned())
}

#[tauri::command]
fn open_data_dir(app: AppHandle) -> Result<(), String> {
    let dir = &backend().data_dir;
    let _ = std::fs::create_dir_all(dir);
    app.opener().open_path(dir.to_string_lossy(), None::<&str>).map_err(|e| e.to_string())
}

#[tauri::command]
fn open_logs(app: AppHandle) -> Result<(), String> {
    let dir = backend().data_dir.join("logs");
    let _ = std::fs::create_dir_all(&dir);
    app.opener().open_path(dir.to_string_lossy(), None::<&str>).map_err(|e| e.to_string())
}

#[derive(Serialize)]
struct AppInfo {
    version: String,
    data_dir: String,
    autostart: bool,
}

#[tauri::command]
fn app_info(app: AppHandle) -> AppInfo {
    AppInfo {
        version: app.package_info().version.to_string(),
        data_dir: backend().data_dir.to_string_lossy().into_owned(),
        autostart: app.autolaunch().is_enabled().unwrap_or(false),
    }
}

// ------------------------------------------------------------------ mises à jour

fn check_updates(app: AppHandle, manual: bool) {
    use tauri_plugin_updater::UpdaterExt;
    tauri::async_runtime::spawn(async move {
        let say = |text: String, kind: MessageDialogKind| {
            app.dialog().message(text).title("Mises à jour de Ragoria").kind(kind).show(|_| {});
        };
        if !UPDATER_ON.load(Ordering::SeqCst) {
            if manual {
                say("Les mises à jour automatiques ne sont pas activées pour cette édition.".into(),
                    MessageDialogKind::Info);
            }
            return;
        }
        let updater = match app.updater() {
            Ok(u) => u,
            Err(_) => {
                if manual {
                    say("Les mises à jour automatiques ne sont pas configurées pour cette édition.".into(),
                        MessageDialogKind::Info);
                }
                return;
            }
        };
        match updater.check().await {
            Ok(Some(update)) => {
                let question = format!(
                    "La version {} est disponible (version installée : {}).\nInstaller maintenant ? Ragoria redémarrera.",
                    update.version, update.current_version
                );
                let yes = app
                    .dialog()
                    .message(question)
                    .title("Mises à jour de Ragoria")
                    .buttons(MessageDialogButtons::OkCancelCustom("Installer".into(), "Plus tard".into()))
                    .blocking_show();
                if yes {
                    QUITTING.store(true, Ordering::SeqCst);
                    backend().stop();
                    match update.download_and_install(|_, _| {}, || {}).await {
                        Ok(()) => app.restart(),
                        Err(e) => {
                            QUITTING.store(false, Ordering::SeqCst);
                            say(format!("Installation impossible : {e}"), MessageDialogKind::Error);
                            backend().start(app.clone());
                        }
                    }
                }
            }
            Ok(None) => {
                if manual {
                    say("Ragoria est à jour.".into(), MessageDialogKind::Info)
                }
            }
            Err(e) => {
                if manual {
                    say(format!("Recherche impossible : {e}"), MessageDialogKind::Warning)
                }
            }
        }
    });
}

// ------------------------------------------------------------------ zone de notification

fn build_tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Ouvrir Ragoria", true, None::<&str>)?;
    let data = MenuItem::with_id(app, "data", "Dossier des données", true, None::<&str>)?;
    let logs = MenuItem::with_id(app, "logs", "Journal", true, None::<&str>)?;
    let enabled = app.autolaunch().is_enabled().unwrap_or(false);
    let autostart = CheckMenuItem::with_id(app, "autostart", "Démarrer avec Windows", true, enabled, None::<&str>)?;
    let updates = MenuItem::with_id(app, "updates", "Rechercher des mises à jour", true, None::<&str>)?;
    let restart = MenuItem::with_id(app, "restart", "Redémarrer le service local", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quitter Ragoria", true, None::<&str>)?;
    let sep = || PredefinedMenuItem::separator(app);
    let menu = Menu::with_items(
        app,
        &[&open, &sep()?, &data, &logs, &autostart, &updates, &restart, &sep()?, &quit],
    )?;
    let autostart_item = autostart.clone();
    TrayIconBuilder::with_id("ragoria")
        .tooltip("Ragoria")
        .icon(app.default_window_icon().cloned().expect("icône de l'application"))
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id().as_ref() {
            "open" => show(app),
            "data" => {
                let _ = open_data_dir(app.clone());
            }
            "logs" => {
                let _ = open_logs(app.clone());
            }
            "autostart" => {
                let manager = app.autolaunch();
                let now = manager.is_enabled().unwrap_or(false);
                let _ = if now { manager.disable() } else { manager.enable() };
                let _ = autostart_item.set_checked(manager.is_enabled().unwrap_or(false));
            }
            "updates" => check_updates(app.clone(), true),
            "restart" => {
                if let Some(w) = main_window(app) {
                    let _ = w.navigate(splash_url(app));
                }
                restart_backend(app.clone());
            }
            "quit" => {
                QUITTING.store(true, Ordering::SeqCst);
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                show(tray.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

// ------------------------------------------------------------------ application

pub fn run() {
    let hidden = std::env::args().any(|a| a == HIDDEN_ARG);
    let app = tauri::Builder::default()
        // En premier : une seconde instance ne fait que ramener la fenêtre existante.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show(app)))
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec![HIDDEN_ARG])))
        .invoke_handler(tauri::generate_handler![
            backend_status,
            restart_backend,
            open_session,
            pick_folder,
            open_data_dir,
            open_logs,
            app_info
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            let _ = BACKEND.set(Backend::new(&handle));
            // Mises à jour : seulement si la clé publique de signature est fournie à la compilation.
            let pubkey = app.config().plugins.0.get("updater").and_then(|u| u.get("pubkey")).and_then(|k| k.as_str());
            if pubkey.is_some_and(|k| !k.is_empty()) {
                handle.plugin(tauri_plugin_updater::Builder::new().build())?;
                UPDATER_ON.store(true, Ordering::SeqCst);
            }
            let opener = handle.clone();
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Ragoria")
                .inner_size(1280.0, 820.0)
                .min_inner_size(900.0, 600.0)
                .center()
                .visible(!hidden)
                .on_navigation(move |url| {
                    if is_internal(url) {
                        return true;
                    }
                    if matches!(url.scheme(), "http" | "https" | "mailto") {
                        let _ = opener.opener().open_url(url.as_str(), None::<&str>);
                    }
                    false
                })
                .build()?;
            build_tray(&handle)?;
            std::thread::spawn(move || backend().start(handle));
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if !is_quitting() {
                    api.prevent_close();
                    let _ = window.hide();
                    if !HIDE_NOTICE_SHOWN.swap(true, Ordering::SeqCst) {
                        let _ = window
                            .app_handle()
                            .notification()
                            .builder()
                            .title("Ragoria reste disponible")
                            .body("Ragoria continue d'indexer en arrière-plan. Quittez depuis l'icône de la zone de notification.")
                            .show();
                    }
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("démarrage de Ragoria impossible");

    app.run(|_app, event| {
        if let RunEvent::Exit = event {
            QUITTING.store(true, Ordering::SeqCst);
            if let Some(b) = BACKEND.get() {
                b.stop(); // arrêt propre de la base et de l'index avant de rendre la main
            }
        }
    });
}
