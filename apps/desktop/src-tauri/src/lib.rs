// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
//! Ragoria pour Windows (ADR-0033) : fenêtre, zone de notification, instance unique, démarrage avec
//! Windows, notifications, sélection de dossiers, mises à jour ; les services sont confiés au lanceur.

mod backend;
mod options;
mod paquet;

use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use backend::{Backend, Status};
use options::Options;
use serde::Serialize;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::webview::NewWindowResponse;
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{
    AppHandle, Manager, PhysicalSize, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt as _};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_window_state::StateFlags;

static BACKEND: OnceLock<Backend> = OnceLock::new();
static QUITTING: AtomicBool = AtomicBool::new(false);
static HIDE_NOTICE_SHOWN: AtomicBool = AtomicBool::new(false);
static UPDATER_ON: AtomicBool = AtomicBool::new(false);
const HIDDEN_ARG: &str = "--hidden";
/// Fichiers et dossiers choisis dans Windows avant que le service local soit prêt.
static WAITING: Mutex<Vec<String>> = Mutex::new(Vec::new());
static LAST_CRASH: Mutex<Option<Instant>> = Mutex::new(None);
/// Raccourci obtenu : un autre logiciel peut déjà tenir le premier choix.
static SHORTCUT: Mutex<Option<usize>> = Mutex::new(None);
const REMINDER_ID: i32 = 95;

/// R comme Ragoria ; sinon la barre d'espace.
fn shortcuts() -> [(Shortcut, &'static str); 2] {
    let keys = Some(Modifiers::CONTROL | Modifiers::ALT);
    [(Shortcut::new(keys, Code::KeyR), "Ctrl + Alt + R"), (Shortcut::new(keys, Code::Space), "Ctrl + Alt + Espace")]
}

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

/// Prévient la page ouverte, sans la recharger : la personne ne perd jamais ce qu'elle écrit.
fn tell_page(app: &AppHandle, event: &str) {
    if let Some(w) = main_window(app) {
        let _ = w.eval(format!("window.dispatchEvent(new Event('{event}'))"));
    }
}

/// Fichiers et dossiers reçus de Windows (« Ouvrir avec », « Envoyer vers », menu de l'Explorateur).
fn paths_in(args: &[String], cwd: &str) -> Vec<String> {
    args.iter()
        .skip(1) // le programme lui-même
        .filter(|a| !a.starts_with("--"))
        .map(|a| Path::new(cwd).join(a)) // chemin complet : join le garde tel quel
        .filter(|p| p.exists())
        .map(|p| p.to_string_lossy().into_owned())
        .collect()
}

fn receive(app: &AppHandle, paths: Vec<String>) {
    if paths.is_empty() {
        return;
    }
    WAITING.lock().unwrap().extend(paths);
    let app = app.clone();
    std::thread::spawn(move || {
        if deliver() {
            tell_page(&app, "ragoria-ouvrir");
        }
    });
}

/// Confie au service local ce qui attend ; vrai si quelque chose a été remis.
fn deliver() -> bool {
    let paths = std::mem::take(&mut *WAITING.lock().unwrap());
    if paths.is_empty() {
        return false;
    }
    let done = backend().announce(&paths);
    if !done {
        WAITING.lock().unwrap().extend(paths); // service pas encore prêt : remis à son ouverture
    }
    done
}

fn ask(app: &AppHandle) {
    show(app);
    tell_page(app, "ragoria-question");
}

/// Prend le premier raccourci libre. Sans raccourci libre, Ragoria s'en passe : rien ne casse.
fn apply_shortcut(app: &AppHandle, on: bool) {
    let mut held = SHORTCUT.lock().unwrap();
    let keys = shortcuts();
    if let Some(i) = held.take() {
        let _ = app.global_shortcut().unregister(keys[i].0);
    }
    if on {
        *held = keys.iter().position(|(key, _)| {
            app.global_shortcut()
                .on_shortcut(*key, |app, _, event| {
                    if event.state == ShortcutState::Pressed {
                        ask(app);
                    }
                })
                .is_ok()
        });
    }
}

/// Une notification par jour au plus, quand une échéance approche ; jamais avant 8 h (l'API en décide).
fn watch_deadlines(app: AppHandle) {
    std::thread::spawn(move || loop {
        std::thread::sleep(Duration::from_secs(120));
        let mut options = Options::load(&backend().data_dir);
        if !options.reminders {
            continue;
        }
        if let Some(r) = backend().reminder().filter(|r| r.day != options.last_reminder) {
            let shown = app.notification().builder().id(REMINDER_ID).title(r.title).body(r.body).show();
            if shown.is_ok() {
                options.last_reminder = r.day;
                options.save(&backend().data_dir);
            }
        }
        std::thread::sleep(Duration::from_secs(1200));
    });
}

/// Adresse extérieure : navigateur ou messagerie de la personne. Tout autre protocole est refusé.
fn open_outside(app: &AppHandle, url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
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
    deliver(); // avant d'ouvrir la page : elle les trouve en arrivant
    if let Err(e) = open_session_in(app) {
        let _ = app.dialog().message(e).title("Ragoria").kind(MessageDialogKind::Error).blocking_show();
        return;
    }
    let visible = main_window(app).and_then(|w| w.is_visible().ok()).unwrap_or(false);
    if !visible {
        let _ = app.notification().builder().title("Ragoria").body("Ragoria est prêt.").show();
    }
}

/// Arrêt inattendu : Ragoria redémarre seul. S'il s'arrête encore dans les dix minutes, la personne choisit.
pub(crate) fn on_backend_crash(app: &AppHandle, message: &str) {
    let app = app.clone();
    let message = message.to_string();
    std::thread::spawn(move || {
        if let Some(w) = main_window(&app) {
            let _ = w.navigate(splash_url(&app));
        }
        let first = LAST_CRASH.lock().unwrap().replace(Instant::now()).is_none_or(|t| t.elapsed() > Duration::from_secs(600));
        if first {
            backend().start(app);
            return;
        }
        show(&app);
        let restart = app
            .dialog()
            .message(format!("{message}\n\nVoulez-vous le redémarrer ?"))
            .title("Ragoria")
            .kind(MessageDialogKind::Error)
            .buttons(MessageDialogButtons::OkCancelCustom("Redémarrer".into(), "Plus tard".into()))
            .blocking_show();
        if restart {
            backend().start(app.clone());
        }
    });
}

/// Démarrage avec Windows, selon l'édition : tâche du paquet (Store) ou clé « Run » (installateur).
fn autostart_on(app: &AppHandle) -> bool {
    if paquet::du_store() {
        return paquet::demarrage_actif();
    }
    app.autolaunch().is_enabled().unwrap_or(false)
}

fn set_autostart(app: &AppHandle, on: bool) -> Result<(), String> {
    if paquet::du_store() {
        return paquet::regler_demarrage(on).map(|_| ());
    }
    let manager = app.autolaunch();
    (if on { manager.enable() } else { manager.disable() }).map_err(|e| e.to_string())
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
fn restore_backup(app: AppHandle) {
    std::thread::spawn(move || backend().restore(app));
}

#[tauri::command]
fn open_session(app: AppHandle) -> Result<(), String> {
    open_session_in(&app)
}

#[tauri::command]
async fn pick_folder(app: AppHandle) -> Option<String> {
    let picked = app.dialog().file().set_title("Choisir un dossier à lire").blocking_pick_folder();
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
    /// Rappels du matin avant une échéance.
    reminders: bool,
    /// Raccourci clavier voulu, et touches réellement obtenues (absentes : prises par un autre logiciel).
    shortcut: bool,
    shortcut_keys: Option<&'static str>,
}

#[tauri::command]
fn app_info(app: AppHandle) -> AppInfo {
    let options = Options::load(&backend().data_dir);
    AppInfo {
        version: app.package_info().version.to_string(),
        data_dir: backend().data_dir.to_string_lossy().into_owned(),
        autostart: autostart_on(&app),
        reminders: options.reminders,
        shortcut: options.shortcut,
        shortcut_keys: SHORTCUT.lock().unwrap().map(|i| shortcuts()[i].1),
    }
}

/// Réglages de la fenêtre, un par un : « demarrage », « raccourci » ou « rappels ». Tout autre nom est refusé.
/// Hors du fil principal (async) : le raccourci s'enregistre sur celui-ci, qui ne doit pas l'attendre lui-même.
#[tauri::command]
async fn set_option(app: AppHandle, name: String, on: bool) -> Result<AppInfo, String> {
    let mut options = Options::load(&backend().data_dir);
    match name.as_str() {
        "demarrage" => {
            set_autostart(&app, on)?;
            if let Some(item) = app.try_state::<CheckMenuItem<tauri::Wry>>() {
                let _ = item.set_checked(on);
            }
        }
        "raccourci" => {
            options.shortcut = on;
            apply_shortcut(&app, on);
        }
        "rappels" => options.reminders = on,
        _ => return Err("réglage inconnu".into()),
    }
    options.save(&backend().data_dir);
    Ok(app_info(app))
}

// ------------------------------------------------------------------ mises à jour

fn check_updates(app: AppHandle, manual: bool) {
    use tauri_plugin_updater::UpdaterExt;
    tauri::async_runtime::spawn(async move {
        let say = |text: String, kind: MessageDialogKind| {
            app.dialog().message(text).title("Mises à jour de Ragoria").kind(kind).show(|_| {});
        };
        if !UPDATER_ON.load(Ordering::SeqCst) {
            if manual && paquet::du_store() {
                say(
                    "Le Microsoft Store met Ragoria à jour tout seul. Pour vérifier maintenant : Microsoft Store, puis \
                     Téléchargements."
                        .into(),
                    MessageDialogKind::Info,
                );
            } else if manual {
                // La page des réglages cherche, dit ce qui change et donne le fichier (ADR-0141).
                show(&app);
                tell_page(&app, "ragoria-mises-a-jour");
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
    let question = MenuItem::with_id(app, "question", "Poser une question", true, None::<&str>)?;
    let enabled = autostart_on(app);
    let autostart = CheckMenuItem::with_id(app, "autostart", "Démarrer avec Windows", true, enabled, None::<&str>)?;
    let updates = MenuItem::with_id(app, "updates", "Rechercher des mises à jour", true, None::<&str>)?;
    let restart = MenuItem::with_id(app, "restart", "Redémarrer Ragoria", true, None::<&str>)?;
    let data = MenuItem::with_id(app, "data", "Dossier des données", true, None::<&str>)?;
    let logs = MenuItem::with_id(app, "logs", "Journal", true, None::<&str>)?;
    let help = Submenu::with_items(app, "En cas de souci", true, &[&restart, &logs, &data])?;
    let quit = MenuItem::with_id(app, "quit", "Quitter Ragoria", true, None::<&str>)?;
    let sep = || PredefinedMenuItem::separator(app);
    let menu = Menu::with_items(app, &[&open, &question, &sep()?, &autostart, &updates, &help, &sep()?, &quit])?;
    app.manage(autostart.clone()); // sa coche suit aussi le réglage fait dans l'application
    let autostart_item = autostart.clone();
    TrayIconBuilder::with_id("ragoria")
        .tooltip("Ragoria")
        .icon(app.default_window_icon().cloned().expect("icône de l'application"))
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id().as_ref() {
            "open" => show(app),
            "question" => ask(app),
            "data" => {
                let _ = open_data_dir(app.clone());
            }
            "logs" => {
                let _ = open_logs(app.clone());
            }
            "autostart" => {
                let now = autostart_on(app);
                if let Err(e) = set_autostart(app, !now) {
                    app.dialog().message(e).title("Ragoria").kind(MessageDialogKind::Info).show(|_| {});
                }
                let _ = autostart_item.set_checked(autostart_on(app));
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

/// Dans un paquet, Windows n'affiche une notification que sous l'identité du paquet (ADR-0118).
fn contexte() -> tauri::Context {
    let mut context = tauri::generate_context!();
    if let Some(famille) = paquet::famille() {
        context.config_mut().identifier = format!("{famille}!Ragoria");
    }
    context
}

/// Un écran de portable (1366 × 768, ou plus grand mais agrandi à 150 %) ne contient pas la fenêtre prévue : le bas
/// passerait sous la barre des tâches. Elle remplit alors l'écran ; réduite ensuite, elle y tient tout entière.
fn fit(window: &WebviewWindow) {
    let (Ok(Some(screen)), Ok(size)) = (window.current_monitor(), window.outer_size()) else { return };
    let room = screen.work_area().size;
    if window.is_maximized().unwrap_or(false) || (size.width <= room.width && size.height <= room.height) {
        return;
    }
    let _ = window.set_size(PhysicalSize::new(size.width.min(room.width * 9 / 10), size.height.min(room.height * 9 / 10)));
    let _ = window.center();
    let _ = window.maximize();
}

pub fn run() {
    let hidden = std::env::args().any(|a| a == HIDDEN_ARG) || paquet::ouvert_par_windows();
    let app = tauri::Builder::default()
        // En premier : une seconde instance ramène la fenêtre existante et lui confie ses fichiers.
        .plugin(tauri_plugin_single_instance::init(|app, args, cwd| {
            if !args.iter().any(|a| a == HIDDEN_ARG) {
                show(app);
            }
            receive(app, paths_in(&args, &cwd));
        }))
        // Taille et place, retrouvées à l'ouverture. Pas l'affichage : lancé avec Windows, Ragoria reste près de l'horloge.
        .plugin(
            tauri_plugin_window_state::Builder::default()
                .with_state_flags(StateFlags::SIZE | StateFlags::POSITION | StateFlags::MAXIMIZED)
                .build(),
        )
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec![HIDDEN_ARG])))
        .invoke_handler(tauri::generate_handler![
            backend_status,
            restart_backend,
            restore_backup,
            open_session,
            set_option,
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
            if !paquet::du_store() && pubkey.is_some_and(|k| !k.is_empty()) {
                handle.plugin(tauri_plugin_updater::Builder::new().build())?;
                UPDATER_ON.store(true, Ordering::SeqCst);
            }
            let (opener, tabs) = (handle.clone(), handle.clone());
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Ragoria")
                .inner_size(1280.0, 820.0)
                .min_inner_size(640.0, 460.0)
                .center()
                .visible(false) // montrée plus bas, une fois à sa taille
                // Sous Windows, sans cela, déposer un fichier dans la page ne fait rien (documentation de Tauri).
                .disable_drag_drop_handler()
                .on_navigation(move |url| is_internal(url) || {
                    open_outside(&opener, url);
                    false
                })
                // Lien vers l'extérieur ouvert dans un nouvel onglet (page partagée, source web) : le navigateur de la
                // personne, pas une fenêtre sans barre d'adresse.
                .on_new_window(move |url, _| {
                    if is_internal(&url) || url.scheme() == "blob" {
                        return NewWindowResponse::Allow;
                    }
                    open_outside(&tabs, &url);
                    NewWindowResponse::Deny
                })
                .build()?;
            fit(&window);
            if !hidden {
                show(&handle);
            }
            build_tray(&handle)?;
            let cwd = std::env::current_dir().unwrap_or_default().to_string_lossy().into_owned();
            WAITING.lock().unwrap().extend(paths_in(&std::env::args().collect::<Vec<_>>(), &cwd));
            apply_shortcut(&handle, Options::load(&backend().data_dir).shortcut);
            let clicked = handle.clone();
            let _ = handle.notification().on_action(move |_| {
                show(&clicked);
                tell_page(&clicked, "ragoria-echeances");
            });
            watch_deadlines(handle.clone());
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
                            .body("Votre assistant reste à portée de main, près de l'horloge. Pour le fermer : clic droit sur son icône, Quitter.")
                            .show();
                    }
                }
            }
        })
        .build(contexte())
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

#[cfg(test)]
mod tests {
    use super::{is_internal, paths_in};
    use tauri::Url;

    #[test]
    fn fichiers_recus_de_windows() {
        let dir = std::env::temp_dir().join(format!("ragoria-essai-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let file = dir.join("facture d'eau.pdf");
        std::fs::write(&file, b"x").unwrap();
        let args = |v: &[&str]| v.iter().map(|a| a.to_string()).collect::<Vec<_>>();
        let cwd = dir.to_string_lossy().into_owned();
        let full = file.to_string_lossy().into_owned();
        // Le programme, les options et les fichiers disparus sont écartés ; un nom seul suit le dossier courant.
        assert_eq!(paths_in(&args(&["ragoria.exe", "--hidden", &full, "absent.pdf"]), &cwd), vec![full.clone()]);
        assert_eq!(paths_in(&args(&["ragoria.exe", "facture d'eau.pdf"]), &cwd), vec![full]);
        assert!(paths_in(&args(&["ragoria.exe"]), &cwd).is_empty());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn seules_les_pages_locales_s_ouvrent_dans_la_fenetre() {
        let inside = |u: &str| is_internal(&Url::parse(u).unwrap());
        assert!(inside("http://127.0.0.1:50123/documents") && inside("http://tauri.localhost/"));
        assert!(!inside("https://ragoria.vercel.app/") && !inside("http://127.0.0.1.exemple.com/"));
        assert!(!inside("file:///C:/Windows/system.ini"));
    }
}
