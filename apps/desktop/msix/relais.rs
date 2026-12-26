// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
//! Relais de cmd.exe pour PostgreSQL, dans le paquet du Microsoft Store (ADR-0118).
//!
//! À son démarrage, PostgreSQL demande sa version à « postgres.exe -V » en passant par le programme nommé dans COMSPEC.
//! cmd.exe perd l'identité du paquet et n'a plus le droit d'ouvrir postgres.exe ; ce relais, lui, est dans le paquet.
//! Il ne sait faire que cela : toute autre commande est refusée. Compilé par tools/fabriquer_msix.py.

use std::process::{exit, Command};

/// La seule commande acceptée : /c ""…postgres.exe" -V"
fn demande_de_version(ligne: &str) -> bool {
    let Some((_, commande)) = ligne.split_once(" /c ") else { return false };
    let commande = commande.trim().trim_matches('"').to_ascii_lowercase();
    let Some(programme) = commande.strip_suffix(" -v") else { return false };
    let programme = programme.trim_end_matches('"').replace('\\', "/");
    programme.ends_with("/postgres.exe") && !programme.contains(['"', '&', '|', '<', '>'])
}

#[cfg(windows)]
fn ligne() -> String {
    #[link(name = "kernel32")]
    extern "system" {
        fn GetCommandLineW() -> *const u16;
    }
    // SAFETY : Windows garantit un texte terminé par zéro, valable pendant toute la vie du processus.
    unsafe {
        let debut = GetCommandLineW();
        let mut longueur = 0;
        while *debut.add(longueur) != 0 {
            longueur += 1;
        }
        String::from_utf16_lossy(std::slice::from_raw_parts(debut, longueur))
    }
}

#[cfg(not(windows))]
fn ligne() -> String {
    std::env::args().collect::<Vec<_>>().join(" ")
}

fn main() {
    if !demande_de_version(&ligne()) {
        eprintln!("relais : commande refusée");
        exit(1);
    }
    // Toujours le postgres.exe voisin, jamais le chemin reçu.
    let voisin = std::env::current_exe().ok().map(|p| p.with_file_name("postgres.exe"));
    let code = voisin.and_then(|p| Command::new(p).arg("-V").status().ok()).and_then(|s| s.code());
    exit(code.unwrap_or(1));
}

#[cfg(test)]
mod tests {
    use super::demande_de_version;

    #[test]
    fn une_seule_commande_acceptee() {
        let bin = "C:/Program Files/WindowsApps/A.Ragoria_1/backend/pgsql/bin";
        assert!(demande_de_version(&format!(r#"{bin}/relais.exe /c ""{bin}/postgres.exe" -V""#)));
        assert!(demande_de_version(r#""C:\R\relais.exe" /c ""C:\R\postgres.exe" -V""#));
        for refus in [
            r#"relais.exe /c "calc.exe""#,
            r#"relais.exe /c ""C:/R/postgres.exe" --single""#,
            r#"relais.exe /c ""calc.exe" & "C:/R/postgres.exe" -V""#,
            "relais.exe",
        ] {
            assert!(!demande_de_version(refus), "{refus}");
        }
    }
}
