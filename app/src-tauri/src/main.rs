//! La fenêtre de Shorty. Elle affiche `app/ui`, lit les médias du projet et garde le moteur Python ouvert.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod moteur;

use std::path::PathBuf;
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

/// Le dossier qui contient le code de Shorty : celui où l'application a été compilée.
fn code() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..").canonicalize().map(sans_prefixe).expect("dossier de Shorty")
}

/// Le dossier qui contient les vidéos et les ressources. `SHORTY_HOME` le change, pour une copie de travail.
fn maison() -> PathBuf {
    std::env::var_os("SHORTY_HOME").map(PathBuf::from).unwrap_or_else(code)
}

/// Windows ajoute `\\?\` aux chemins complets, ni Python ni la page ne l'attendent.
fn sans_prefixe(chemin: PathBuf) -> PathBuf {
    match chemin.to_string_lossy().strip_prefix(r"\\?\") {
        Some(court) => PathBuf::from(court),
        None => chemin,
    }
}

#[tauri::command]
async fn moteur(etat: tauri::State<'_, moteur::Moteur>, demande: serde_json::Value) -> Result<serde_json::Value, String> {
    etat.demander(demande)
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![moteur])
        .setup(|app| {
            let (code, maison) = (code(), maison());
            let lisible = app.asset_protocol_scope();
            for dossier in ["output", "assets"] {
                lisible.allow_directory(maison.join(dossier), true)?;
            }
            app.manage(moteur::Moteur::nouveau(code));
            let depart = format!("window.SHORTY={}", serde_json::json!({ "maison": maison }));
            WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
                .title("Shorty")
                .inner_size(1360.0, 860.0)
                .min_inner_size(900.0, 600.0)
                .decorations(false)
                .shadow(true)
                .center()
                .disable_drag_drop_handler()
                .initialization_script(&depart)
                .build()?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("ouverture de Shorty");
}
