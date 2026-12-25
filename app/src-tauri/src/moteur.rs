//! Le moteur Python reste ouvert : une demande par ligne, une réponse par ligne, en JSON.
use serde_json::Value;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Mutex;

struct Ouvert {
    processus: Child,
    entree: ChildStdin,
    sortie: BufReader<ChildStdout>,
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
        let mut processus = commande.spawn().map_err(|e| format!("Le moteur Python ne démarre pas : {e}"))?;
        let entree = processus.stdin.take().ok_or("Entrée du moteur absente")?;
        let sortie = BufReader::new(processus.stdout.take().ok_or("Sortie du moteur absente")?);
        Ok(Ouvert { processus, entree, sortie })
    }

    /// Pose une question au moteur. S'il s'est arrêté, la demande suivante le relance.
    pub fn demander(&self, demande: Value) -> Result<Value, String> {
        let mut place = self.ouvert.lock().unwrap_or_else(|e| e.into_inner());
        if place.is_none() {
            *place = Some(self.ouvrir()?);
        }
        let ouvert = place.as_mut().unwrap();
        let mut ligne = String::new();
        let lu = writeln!(ouvert.entree, "{demande}")
            .and_then(|_| ouvert.entree.flush())
            .and_then(|_| ouvert.sortie.read_line(&mut ligne));
        if !matches!(lu, Ok(n) if n > 0) {
            if let Some(mut mort) = place.take() {
                let _ = mort.processus.kill();
                let _ = mort.processus.wait();
            }
            return Err("Le moteur Python s'est arrêté".into());
        }
        let mut reponse: Value = serde_json::from_str(&ligne).map_err(|e| format!("Réponse illisible du moteur : {e}"))?;
        match reponse.get("erreur").and_then(Value::as_str) {
            Some(erreur) => Err(erreur.to_owned()),
            None => Ok(reponse["resultat"].take()),
        }
    }
}
