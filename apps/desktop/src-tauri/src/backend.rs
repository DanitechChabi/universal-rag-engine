// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
//! Lanceur Python (`python -m urag_desktop serve`) : démarrage, événements, ouverture de session, arrêt.
//!
//! Le lanceur écrit une ligne JSON par événement sur sa sortie standard et s'arrête proprement
//! quand son entrée standard se ferme (ADR-0033). Le secret de démarrage lui est transmis par
//! variable d'environnement, jamais en argument.

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Clone, Serialize, Default)]
pub struct Status {
    /// starting | ready | error | stopped
    pub state: String,
    pub step: String,
    pub message: String,
    pub pct: Option<f64>,
    /// Geste proposé avec une panne (« restore » : remettre la dernière sauvegarde) et texte de son bouton.
    pub action: Option<String>,
    pub label: Option<String>,
}

impl Status {
    fn starting(step: &str, message: &str) -> Self {
        Status { state: "starting".into(), step: step.into(), message: message.into(), ..Default::default() }
    }

    fn error(message: impl Into<String>) -> Self {
        Status { state: "error".into(), message: message.into(), ..Default::default() }
    }
}

/// Rappel du matin : une échéance proche trouvée dans les papiers de la personne (ADR-0095).
pub struct Reminder {
    pub day: String,
    pub title: String,
    pub body: String,
}

#[derive(Default)]
struct Inner {
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    url: Option<String>,
    generation: u64,
    status: Status,
}

pub struct Backend {
    inner: Mutex<Inner>,
    secret: String,
    pub data_dir: PathBuf,
}

fn random_secret() -> String {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).expect("générateur aléatoire du système indisponible");
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// %LOCALAPPDATA%\\app.ragoria.desktop : le désinstallateur propose de le supprimer (case à cocher).
/// Édition du Store : dossier du paquet, que Windows supprime à la désinstallation (ADR-0118).
pub fn data_dir(app: &AppHandle) -> PathBuf {
    if let Some(dir) = crate::paquet::dossier_donnees() {
        return dir;
    }
    app.path().app_local_data_dir().unwrap_or_else(|_| std::env::temp_dir().join("ragoria"))
}

impl Backend {
    pub fn new(app: &AppHandle) -> Self {
        Backend {
            inner: Mutex::new(Inner::default()),
            secret: random_secret(),
            data_dir: data_dir(app),
        }
    }

    pub fn status(&self) -> Status {
        self.inner.lock().unwrap().status.clone()
    }

    pub fn url(&self) -> Option<String> {
        self.inner.lock().unwrap().url.clone()
    }

    fn set_status(&self, app: &AppHandle, status: Status) {
        self.inner.lock().unwrap().status = status.clone();
        let _ = app.emit("backend", status);
    }

    /// Commande du lanceur : Python embarqué de l'installateur, ou RAGORIA_PYTHON en développement.
    fn command(&self, app: &AppHandle, restore: bool) -> Result<Command, String> {
        let resources = chemin_simple(
            app.path()
                .resource_dir()
                .map_err(|e| e.to_string())?
                .join("backend"),
        );
        let python_bundled = if cfg!(windows) {
            resources.join("python").join("python.exe")
        } else {
            resources.join("python").join("bin").join("python3")
        };
        let mut cmd;
        if python_bundled.is_file() {
            cmd = Command::new(&python_bundled);
            cmd.args(["-I", "-m", "urag_desktop", "serve", "--resources"]);
            cmd.arg(&resources);
        } else if let Ok(python) = std::env::var("RAGORIA_PYTHON") {
            cmd = Command::new(python);
            cmd.args(["-m", "urag_desktop", "serve"]);
        } else {
            return Err("Un composant de Ragoria a disparu. Un antivirus l'a peut-être mis en quarantaine. Réinstallez \
                        Ragoria par-dessus : vos documents et vos conversations sont conservés."
                .into());
        }
        cmd.arg("--data").arg(&self.data_dir);
        if restore {
            cmd.arg("--restore");
        }
        cmd.env("URAG_DESKTOP_SECRET", &self.secret)
            .env("PYTHONUTF8", "1")
            .env("PYTHONNOUSERSITE", "1")
            .env("PYTHONUNBUFFERED", "1")
            .env_remove("PYTHONPATH")
            .env_remove("PYTHONHOME")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped());
        let logs = self.data_dir.join("logs");
        let _ = std::fs::create_dir_all(&logs);
        match std::fs::File::create(logs.join("launcher-stderr.log")) {
            Ok(f) => cmd.stderr(Stdio::from(f)),
            Err(_) => cmd.stderr(Stdio::null()),
        };
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);
        Ok(cmd)
    }

    pub fn start(&'static self, app: AppHandle) {
        self.launch(app, false);
    }

    /// Repart de la dernière sauvegarde : seulement à la demande de la personne, depuis l'écran de démarrage.
    pub fn restore(&'static self, app: AppHandle) {
        self.launch(app, true);
    }

    fn launch(&'static self, app: AppHandle, restore: bool) {
        self.stop();
        self.set_status(&app, Status::starting("launch", "Un instant…"));
        let mut child = match self.command(&app, restore).and_then(|mut c| c.spawn().map_err(|e| e.to_string())) {
            Ok(c) => c,
            Err(e) => {
                self.set_status(&app, Status::error(e));
                return;
            }
        };
        let stdout = child.stdout.take().expect("sortie standard du lanceur");
        let generation = {
            let mut inner = self.inner.lock().unwrap();
            inner.stdin = child.stdin.take();
            inner.child = Some(child);
            inner.url = None;
            inner.generation += 1;
            inner.generation
        };
        std::thread::spawn(move || {
            // Lecture tolérante : une ligne mal encodée est ignorée, jamais prise pour un arrêt.
            let mut reader = BufReader::new(stdout);
            let mut buf = Vec::new();
            loop {
                buf.clear();
                match reader.read_until(b'\n', &mut buf) {
                    Ok(0) | Err(_) => break,
                    Ok(_) => {
                        let line = String::from_utf8_lossy(&buf);
                        if let Ok(event) = serde_json::from_str::<serde_json::Value>(line.trim()) {
                            self.on_event(&app, &event);
                        }
                    }
                }
            }
            // Sortie standard fermée : le lanceur s'est arrêté.
            let (current, ready) = {
                let mut inner = self.inner.lock().unwrap();
                if let Some(mut c) = inner.child.take() {
                    let _ = c.wait();
                }
                (inner.generation == generation, inner.status.state == "ready")
            };
            if current && !crate::is_quitting() {
                if self.status().state != "error" {
                    self.set_status(&app, Status::error("Ragoria s'est arrêté de façon inattendue."));
                }
                if ready {
                    crate::on_backend_crash(&app, &self.status().message);
                }
            }
        });
    }

    fn on_event(&self, app: &AppHandle, event: &serde_json::Value) {
        let text = |k: &str| event.get(k).and_then(|v| v.as_str()).unwrap_or("").to_string();
        match text("event").as_str() {
            "progress" => self.set_status(
                app,
                Status {
                    state: "starting".into(),
                    step: text("step"),
                    message: text("message"),
                    pct: event.get("pct").and_then(|v| v.as_f64()),
                    ..Default::default()
                },
            ),
            "ready" => {
                self.inner.lock().unwrap().url = Some(text("url"));
                self.set_status(app, Status { state: "ready".into(), message: "Prêt".into(), ..Default::default() });
                crate::on_backend_ready(app);
            }
            "error" => {
                let given = |k: &str| Some(text(k)).filter(|v| !v.is_empty());
                let status = Status { action: given("action"), label: given("label"), ..Status::error(text("message")) };
                self.set_status(app, status)
            }
            _ => {}
        }
    }

    fn agent() -> ureq::Agent {
        ureq::Agent::config_builder()
            .proxy(None) // service local : jamais par un relais
            .timeout_global(Some(Duration::from_secs(10)))
            .build()
            .new_agent()
    }

    /// Adresse d'ouverture de la session locale (code à usage unique, 60 s).
    pub fn session_url(&self) -> Result<String, String> {
        let base = self.url().ok_or("le service local n'est pas prêt")?;
        let mut response = Self::agent()
            .post(&format!("{base}/api/v1/desktop/handoff"))
            .header("X-Urag-Desktop-Secret", &self.secret)
            .send_empty()
            .map_err(|e| format!("ouverture de session impossible : {e}"))?;
        let body = response.body_mut().read_to_string().map_err(|e| e.to_string())?;
        let value: serde_json::Value = serde_json::from_str(&body).map_err(|e| e.to_string())?;
        let code = value.get("code").and_then(|c| c.as_str()).ok_or("réponse inattendue du service local")?;
        Ok(format!("{base}/api/v1/desktop/session?code={code}"))
    }

    /// Annonce les fichiers choisis dans Windows. La page n'apprend que leur nom : elle ne peut lire que ceux-là.
    pub fn announce(&self, paths: &[String]) -> bool {
        let Some(base) = self.url() else { return false };
        let body = serde_json::json!({ "paths": paths }).to_string();
        Self::agent()
            .post(&format!("{base}/api/v1/desktop/opened"))
            .header("X-Urag-Desktop-Secret", &self.secret)
            .header("Content-Type", "application/json")
            .send(body)
            .is_ok()
    }

    /// Échéance à rappeler aujourd'hui, s'il y en a une.
    pub fn reminder(&self) -> Option<Reminder> {
        let base = self.url()?;
        let mut response = Self::agent()
            .get(&format!("{base}/api/v1/desktop/reminder"))
            .header("X-Urag-Desktop-Secret", &self.secret)
            .call()
            .ok()?;
        let value: serde_json::Value = serde_json::from_str(&response.body_mut().read_to_string().ok()?).ok()?;
        let text = |k: &str| value.get(k).and_then(|v| v.as_str()).map(str::to_string);
        Some(Reminder { day: text("day")?, title: text("title")?, body: text("body")? })
    }

    /// Arrêt propre : fermeture de l'entrée standard, attente (60 s au plus), puis arrêt forcé.
    pub fn stop(&self) {
        let (child, stdin) = {
            let mut inner = self.inner.lock().unwrap();
            inner.generation += 1; // la fin de ce processus n'est plus une panne
            inner.url = None;
            (inner.child.take(), inner.stdin.take())
        };
        if let Some(mut stdin) = stdin {
            let _ = stdin.flush();
            drop(stdin);
        }
        if let Some(mut child) = child {
            let deadline = Instant::now() + Duration::from_secs(60);
            loop {
                match child.try_wait() {
                    Ok(Some(_)) => break,
                    Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(200)),
                    _ => {
                        let _ = child.kill();
                        let _ = child.wait();
                        break;
                    }
                }
            }
        }
    }
}

/// Retire le préfixe Windows « \\?\ » (chemin étendu) que renvoie resource_dir() :
/// PostgreSQL (initdb, pg_ctl) ne le comprend pas et ne retrouve plus postgres.exe.
fn chemin_simple(p: PathBuf) -> PathBuf {
    let texte = p.to_string_lossy().into_owned();
    if let Some(reste) = texte.strip_prefix(r"\\?\UNC\") {
        PathBuf::from(format!(r"\\{reste}"))
    } else if let Some(reste) = texte.strip_prefix(r"\\?\") {
        PathBuf::from(reste)
    } else {
        p
    }
}

#[cfg(test)]
mod tests {
    use super::chemin_simple;
    use std::path::PathBuf;

    #[test]
    fn prefixe_etendu_retire() {
        assert_eq!(chemin_simple(PathBuf::from(r"\\?\C:\Ragoria\backend")), PathBuf::from(r"C:\Ragoria\backend"));
        assert_eq!(chemin_simple(PathBuf::from(r"\\?\UNC\serveur\partage")), PathBuf::from(r"\\serveur\partage"));
        assert_eq!(chemin_simple(PathBuf::from(r"C:\Ragoria")), PathBuf::from(r"C:\Ragoria"));
    }
}
