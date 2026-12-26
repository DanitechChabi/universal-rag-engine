// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
fn main() {
    // Commandes de l'application : liste fermée, chacune accordée explicitement (capabilities/).
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "backend_status",
            "restart_backend",
            "restore_backup",
            "set_option",
            "open_session",
            "pick_folder",
            "open_data_dir",
            "open_logs",
            "app_info",
        ]),
    ))
    .expect("échec de la préparation de la compilation Tauri");
}
