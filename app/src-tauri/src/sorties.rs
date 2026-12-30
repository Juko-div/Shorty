//! Prévient la page quand une vidéo arrive, change ou disparaît dans le dossier des sorties ou des sources.
use notify::{EventKind, RecursiveMode, Watcher};
use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, RecvTimeoutError};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter};

const CALME: Duration = Duration::from_millis(900); // Un rendu écrit son fichier par petits morceaux.
const AU_PLUS: Duration = Duration::from_secs(5);

/// Les formats de `tools/source_files.py`.
const VIDEOS: [&str; 12] = ["mp4", "mov", "mkv", "webm", "m4v", "avi", "mts", "m2ts", "ts", "mpeg", "mpg", "mxf"];

/// Ce que la galerie affiche : les vidéos, leurs légendes et le nom des campagnes.
pub fn video(genre: &EventKind, fichier: &Path) -> bool {
    let nom = fichier.file_name().unwrap_or_default().to_string_lossy();
    let film = fichier.extension().is_some_and(|e| VIDEOS.iter().any(|v| e.eq_ignore_ascii_case(v)));
    film || nom == "captions_ready_to_post.json" || nom == ".campaign-profile.json"
        || (fichier.extension().is_none() && matches!(genre, EventKind::Remove(_) | EventKind::Modify(notify::event::ModifyKind::Name(_))))
}

/// Ce que la page Campagnes affiche : les posts et les plans.
pub fn publication(_: &EventKind, fichier: &Path) -> bool {
    let nom = fichier.file_name().unwrap_or_default().to_string_lossy();
    matches!(&*nom, "registry.json" | "plan.json" | "pause.json" | "rewards.json")
}

pub fn surveiller(app: AppHandle, dossier: PathBuf, annonce: &'static str, compte: fn(&EventKind, &Path) -> bool) {
    std::thread::spawn(move || {
        let (envoi, recu) = channel();
        let suivi = move |e: notify::Result<notify::Event>| {
            // Une erreur veut dire que des changements ont pu être perdus : on relit aussi.
            if e.map_or(true, |e| e.paths.iter().any(|f| compte(&e.kind, f))) {
                let _ = envoi.send(());
            }
        };
        let Ok(mut veille) = notify::recommended_watcher(suivi) else { return };
        if veille.watch(&dossier, RecursiveMode::Recursive).is_err() {
            return;
        }
        while recu.recv().is_ok() {
            let debut = Instant::now();
            while debut.elapsed() < AU_PLUS {
                match recu.recv_timeout(CALME) {
                    Ok(()) => continue,
                    Err(RecvTimeoutError::Timeout) => break,
                    Err(RecvTimeoutError::Disconnected) => return,
                }
            }
            let _ = app.emit(annonce, ());
        }
    });
}
