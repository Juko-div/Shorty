//! La fenêtre de Shorty. Elle affiche `app/ui`, lit les médias du projet et garde le moteur Python ouvert.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod fond;
mod ia;
mod memoire;
mod moteur;
mod sorties;
mod suivi;

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{LogicalSize, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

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

/// Les dossiers des vidéos à monter. Une campagne peut garder les siennes à côté de son profil.
const SOURCES: [&str; 3] = ["input", "experiments/inputs", "campaigns"];

/// Montre une vidéo dans l'Explorateur. Seuls les dossiers des sorties et des sources sont acceptés.
#[tauri::command]
fn montrer(fichier: String) -> Result<(), String> {
    let introuvable = |_| "This file is gone".to_string();
    let permis = std::iter::once("output").chain(SOURCES).filter_map(|d| maison().join(d).canonicalize().ok()).collect::<Vec<_>>();
    let clip = maison().join(fichier).canonicalize().map_err(introuvable)?;
    if !permis.iter().any(|d| clip.starts_with(d)) || !clip.is_file() {
        return Err("This file is not a Shorty video".into());
    }
    let mut explorateur = std::process::Command::new("explorer.exe");
    // L'Explorateur attend les guillemets autour du chemin seul.
    std::os::windows::process::CommandExt::raw_arg(&mut explorateur, format!("/select,\"{}\"", sans_prefixe(clip).display()));
    explorateur.spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// Ouvre un post dans le navigateur. Aucune autre adresse n'est acceptée.
#[tauri::command]
fn ouvrir_lien(url: String) -> Result<(), String> {
    const RESEAUX: [&str; 4] = ["youtube.com", "youtu.be", "instagram.com", "tiktok.com"];
    let refus = || "This address is not a post".to_string();
    let adresse = tauri::Url::parse(&url).map_err(|_| refus())?;
    let hote = adresse.host_str().unwrap_or_default();
    if adresse.scheme() != "https" || !RESEAUX.iter().any(|r| hote == *r || hote.ends_with(&format!(".{r}"))) {
        return Err(refus());
    }
    std::process::Command::new("rundll32.exe").args(["url.dll,FileProtocolHandler", adresse.as_str()]).spawn().map(|_| ()).map_err(|e| e.to_string())
}

static PRETE: AtomicBool = AtomicBool::new(false);

/// La page est prête : la fenêtre se montre, déjà à la bonne couleur.
#[tauri::command]
fn pret(fenetre: WebviewWindow, sombre: bool, plein: bool) {
    PRETE.store(true, Ordering::Relaxed);
    let fond = if sombre { (22, 23, 23) } else { (208, 209, 209) };
    let _ = fenetre.set_background_color(Some(tauri::window::Color(fond.0, fond.1, fond.2, 255)));
    if plein {
        let _ = fenetre.maximize();
    }
    let _ = fenetre.show();
    let _ = fenetre.set_focus();
}

/// Une taille qui tient dans l'écran, barre des tâches déduite.
fn taille(app: &tauri::App) -> LogicalSize<f64> {
    let libre = app.primary_monitor().ok().flatten().map(|e| e.work_area().size.to_logical::<f64>(e.scale_factor()));
    libre.map_or(LogicalSize::new(1180.0, 660.0), |l| LogicalSize::new((l.width * 0.92).min(1360.0), (l.height * 0.92).min(860.0)))
}

fn main() {
    let mut shorty = tauri::Builder::default();
    if std::env::var_os("SHORTY_HOME").is_none() { // Une copie de travail peut s'ouvrir à côté de l'application.
        shorty = shorty.plugin(tauri_plugin_single_instance::init(|app, _, _| fond::montrer(app)));
    }
    shorty
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![moteur, montrer, ouvrir_lien, pret, memoire::alleger, ia::ia_ouvrir, ia::ia_ecrire, ia::ia_fermer, suivi::choix, suivi::ecouter, fond::rappeler])
        .setup(|app| {
            let (code, maison) = (code(), maison());
            let lisible = app.asset_protocol_scope();
            for dossier in ["output", "assets", "temp/app", "temp/clip_previews"].into_iter().chain(SOURCES) {
                lisible.allow_directory(maison.join(dossier), true)?;
            }
            app.manage(moteur::Moteur::nouveau(code));
            app.manage(ia::Ias::default());
            app.manage(suivi::Choix::default());
            moteur::reposer(app.handle().clone());
            let _ = std::fs::create_dir_all(maison.join("output"));
            sorties::surveiller(app.handle().clone(), maison.join("output"), "sorties", sorties::video);
            for dossier in SOURCES {
                sorties::surveiller(app.handle().clone(), maison.join(dossier), "sources", sorties::video);
            }
            sorties::surveiller(app.handle().clone(), maison.join("campaigns"), "publications", sorties::publication);
            let depart = format!("window.SHORTY={}", serde_json::json!({ "maison": maison }));
            let LogicalSize { width, height } = taille(app);
            let fenetre = WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
                .title("Shorty")
                .inner_size(width, height)
                .min_inner_size(720.0, 500.0)
                .visible(false)
                .decorations(false)
                .shadow(true)
                .center()
                .initialization_script(&depart)
                .build()?;
            memoire::suivre(&fenetre);
            fond::installer(app, &fenetre)?;
            suivi::inscrire();
            suivi::suivre(app.handle().clone());
            std::thread::spawn(move || {
                std::thread::sleep(std::time::Duration::from_secs(4)); // Si la page a un problème, on voit au moins lequel.
                if !PRETE.load(Ordering::Relaxed) {
                    let _ = fenetre.show();
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("ouverture de Shorty")
        .run(|app, moment| {
            if let tauri::RunEvent::Exit = moment {
                app.state::<ia::Ias>().tout_fermer();
            }
        });
}
