//! Prévient la page quand un clip arrive, change ou disparaît dans le dossier des sorties.
use notify::{EventKind, RecursiveMode, Watcher};
use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, RecvTimeoutError};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter};

const CALME: Duration = Duration::from_millis(900); // Un rendu écrit son fichier par petits morceaux.
const AU_PLUS: Duration = Duration::from_secs(5);

/// Ce que la galerie affiche : les vidéos, leurs légendes et le nom des campagnes.
fn compte(genre: &EventKind, fichier: &Path) -> bool {
    let nom = fichier.file_name().unwrap_or_default().to_string_lossy();
    nom.ends_with(".mp4") || nom == "captions_ready_to_post.json" || nom == ".campaign-profile.json"
        || (fichier.extension().is_none() && matches!(genre, EventKind::Remove(_) | EventKind::Modify(notify::event::ModifyKind::Name(_))))
}

pub fn surveiller(app: AppHandle, dossier: PathBuf) {
    std::thread::spawn(move || {
        let _ = std::fs::create_dir_all(&dossier);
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
            let _ = app.emit("sorties", ());
        }
    });
}
