//! Le moteur Python reste ouvert : une demande par ligne, une réponse par ligne, en JSON.
use serde_json::Value;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Manager};

const REPOS: Duration = Duration::from_secs(60); // Sans demande, Python s'arrête et rend sa mémoire.

struct Ouvert {
    processus: Child,
    entree: ChildStdin,
    sortie: BufReader<ChildStdout>,
    derniere: Instant,
}

pub struct Moteur {
    code: PathBuf,
    ouvert: Mutex<Option<Ouvert>>,
}

impl Moteur {
    pub fn nouveau(code: PathBuf) -> Self {
        Self { code, ouvert: Mutex::new(None) }
    }

    fn ouvrir(&self) -> Result<Ouvert, String> {
        let mut commande = Command::new(self.code.join(".venv/Scripts/python.exe"));
        commande.args(["-B", "-X", "utf8", "-m", "tools.app_service"]).current_dir(&self.code);
        commande.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
        #[cfg(windows)]
        std::os::windows::process::CommandExt::creation_flags(&mut commande, 0x0800_0000); // Sans fenêtre noire.
        let mut processus = commande.spawn().map_err(|e| format!("The Python engine does not start: {e}"))?;
        let entree = processus.stdin.take().ok_or("Missing input of the engine")?;
        let sortie = BufReader::new(processus.stdout.take().ok_or("Missing output of the engine")?);
        Ok(Ouvert { processus, entree, sortie, derniere: Instant::now() })
    }

    /// Pose une question au moteur. S'il s'est arrêté, la demande suivante le relance.
    pub fn demander(&self, demande: Value) -> Result<Value, String> {
        let mut place = self.ouvert.lock().unwrap_or_else(|e| e.into_inner());
        if place.is_none() {
            *place = Some(self.ouvrir()?);
        }
        let ouvert = place.as_mut().unwrap();
        ouvert.derniere = Instant::now();
        let mut ligne = String::new();
        let lu = writeln!(ouvert.entree, "{demande}")
            .and_then(|_| ouvert.entree.flush())
            .and_then(|_| ouvert.sortie.read_line(&mut ligne));
        if !matches!(lu, Ok(n) if n > 0) {
            if let Some(mut mort) = place.take() {
                let _ = mort.processus.kill();
                let _ = mort.processus.wait();
            }
            return Err("The Python engine has stopped".into());
        }
        let mut reponse: Value = serde_json::from_str(&ligne).map_err(|e| format!("Unreadable answer from the engine: {e}"))?;
        match reponse.get("erreur").and_then(Value::as_str) {
            Some(erreur) => Err(erreur.to_owned()),
            None => Ok(reponse["resultat"].take()),
        }
    }
}

/// Arrête le moteur quand il ne sert plus. La demande suivante le relance.
pub fn reposer(app: AppHandle) {
    std::thread::spawn(move || loop {
        std::thread::sleep(REPOS / 4);
        let etat = app.state::<Moteur>();
        let mut place = etat.ouvert.lock().unwrap_or_else(|e| e.into_inner());
        if place.as_ref().is_some_and(|o| o.derniere.elapsed() > REPOS) {
            let Ouvert { mut processus, entree, .. } = place.take().unwrap();
            drop(entree); // La fin de l'entrée termine le service proprement.
            let _ = processus.wait();
        }
    });
}
