// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
//! Réglages de la fenêtre (raccourci, rappels), gardés à côté des données de la personne : `fenetre.json`.

use std::path::Path;

use serde::{Deserialize, Serialize};

const FILE: &str = "fenetre.json";

#[derive(Serialize, Deserialize, Debug, PartialEq)]
#[serde(default)]
pub struct Options {
    pub shortcut: bool,
    pub reminders: bool,
    /// Jour du dernier rappel montré : jamais deux fois le même jour, même après un redémarrage.
    pub last_reminder: String,
}

impl Default for Options {
    fn default() -> Self {
        Options { shortcut: true, reminders: true, last_reminder: String::new() }
    }
}

impl Options {
    /// Fichier absent ou illisible : réglages d'origine.
    pub fn load(dir: &Path) -> Self {
        std::fs::read_to_string(dir.join(FILE)).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
    }

    pub fn save(&self, dir: &Path) {
        let _ = std::fs::create_dir_all(dir);
        let part = dir.join("fenetre.part");
        if let Ok(text) = serde_json::to_string_pretty(self) {
            if std::fs::write(&part, text).is_ok() {
                let _ = std::fs::rename(&part, dir.join(FILE)); // jamais un fichier à moitié écrit
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::Options;

    #[test]
    fn reglages_gardes_et_fichier_abime_sans_consequence() {
        let dir = std::env::temp_dir().join(format!("ragoria-options-{}", std::process::id()));
        assert_eq!(Options::load(&dir), Options::default());
        let changed = Options { shortcut: false, reminders: true, last_reminder: "2026-12-22".into() };
        changed.save(&dir);
        assert_eq!(Options::load(&dir), changed);
        std::fs::write(dir.join("fenetre.json"), "{\"reminders\": false}").unwrap(); // version plus ancienne
        assert_eq!(Options::load(&dir), Options { reminders: false, ..Default::default() });
        std::fs::write(dir.join("fenetre.json"), "{abime").unwrap();
        assert_eq!(Options::load(&dir), Options::default());
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
