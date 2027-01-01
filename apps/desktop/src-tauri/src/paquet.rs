// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
//! Édition du Microsoft Store (paquet MSIX, ADR-0118) : ce que Windows gère à la place de Ragoria.
//!
//! Dans un paquet, les écritures dans AppData et dans la base de registre sont redirigées vers un espace privé. Les données
//! vont donc dans le dossier prévu pour l'application, au même chemin pour Ragoria, PostgreSQL, Qdrant et l'Explorateur ; le
//! démarrage avec Windows passe par la tâche déclarée dans le manifeste ; le Store fait les mises à jour.

use std::path::PathBuf;

/// Nom de famille du paquet ; absent quand Ragoria vient de l'installateur classique.
#[cfg(windows)]
pub fn famille() -> Option<String> {
    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentPackageFamilyName(length: *mut u32, name: *mut u16) -> i32;
    }
    let mut name = [0u16; 128]; // PACKAGE_FAMILY_NAME_MAX_LENGTH vaut 64
    let mut length = name.len() as u32;
    // SAFETY : tampon et longueur valides ; Windows écrit au plus `length` caractères, zéro final compris.
    let code = unsafe { GetCurrentPackageFamilyName(&mut length, name.as_mut_ptr()) };
    (code == 0 && length > 1).then(|| String::from_utf16_lossy(&name[..length as usize - 1]))
}

#[cfg(not(windows))]
pub fn famille() -> Option<String> {
    None
}

pub fn du_store() -> bool {
    famille().is_some()
}

/// Dossier des données de l'édition du Store : jamais redirigé, contrairement au reste d'AppData.
pub fn dossier_donnees() -> Option<PathBuf> {
    let base = std::env::var_os("LOCALAPPDATA")?;
    Some(chemin_donnees(PathBuf::from(base), &famille()?))
}

fn chemin_donnees(local_app_data: PathBuf, famille: &str) -> PathBuf {
    local_app_data.join("Packages").join(famille).join("LocalState").join("Ragoria")
}

/// Démarrage avec Windows : tâche « RagoriaDemarrage » du manifeste. La personne garde le dernier mot dans Windows.
#[cfg(windows)]
mod demarrage {
    use windows::core::{Result, HSTRING};
    use windows::ApplicationModel::Activation::ActivationKind;
    use windows::ApplicationModel::{AppInstance, StartupTask, StartupTaskState};

    fn tache() -> Result<StartupTask> {
        StartupTask::GetAsync(&HSTRING::from("RagoriaDemarrage"))?.join()
    }

    fn actif(etat: StartupTaskState) -> bool {
        etat == StartupTaskState::Enabled || etat == StartupTaskState::EnabledByPolicy
    }

    pub fn etat() -> bool {
        tache().and_then(|t| t.State()).map(actif).unwrap_or(false)
    }

    pub fn regler(on: bool) -> std::result::Result<bool, String> {
        let demande = || -> Result<bool> {
            let t = tache()?;
            if on {
                return Ok(actif(t.RequestEnableAsync()?.join()?));
            }
            t.Disable()?;
            Ok(false)
        };
        let obtenu = demande().map_err(|e| e.to_string())?;
        if on && !obtenu {
            return Err("Windows a gardé ce réglage désactivé. Pour le changer : Paramètres de Windows, Applications, \
                        Démarrage, puis Ragoria."
                .into());
        }
        Ok(obtenu)
    }

    pub fn ouvert_par_windows() -> bool {
        AppInstance::GetActivatedEventArgs().and_then(|a| a.Kind()).is_ok_and(|k| k == ActivationKind::StartupTask)
    }
}

#[cfg(not(windows))]
mod demarrage {
    pub fn etat() -> bool {
        false
    }
    pub fn regler(_on: bool) -> Result<bool, String> {
        Err("réservé à Windows".into())
    }
    pub fn ouvert_par_windows() -> bool {
        false
    }
}

/// Les appels à Windows attendent une réponse : jamais sur le fil de la fenêtre.
fn a_part<T: Send + 'static>(f: impl FnOnce() -> T + Send + 'static, defaut: T) -> T {
    std::thread::spawn(f).join().unwrap_or(defaut)
}

pub fn demarrage_actif() -> bool {
    a_part(demarrage::etat, false)
}

pub fn regler_demarrage(on: bool) -> Result<bool, String> {
    a_part(move || demarrage::regler(on), Err("réglage impossible".into()))
}

/// Ouvert par Windows à l'allumage : la fenêtre reste dans la zone de notification.
pub fn ouvert_par_windows() -> bool {
    du_store() && a_part(demarrage::ouvert_par_windows, false)
}

#[cfg(test)]
mod tests {
    use super::{chemin_donnees, du_store};
    use std::path::PathBuf;

    #[test]
    fn hors_du_store_rien_ne_change() {
        assert!(!du_store());
    }

    #[test]
    fn donnees_dans_le_dossier_du_paquet() {
        let p = chemin_donnees(PathBuf::from("base"), "Archivexa.Ragoria_abc");
        assert_eq!(p, ["base", "Packages", "Archivexa.Ragoria_abc", "LocalState", "Ragoria"].iter().collect::<PathBuf>());
    }
}
