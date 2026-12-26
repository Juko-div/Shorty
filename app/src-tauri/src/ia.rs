//! Les conversations. L'application lance `claude` ou `codex`, déjà installés et connectés avec le compte de la personne.
//! Elle ne voit jamais d'identifiant. La page échange des lignes JSON avec eux, et ne choisit ni le programme ni ses droits.
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State};

const SANS_FENETRE: u32 = 0x0800_0000;
const TROP_LONG: usize = 20_000; // Une image ou une longue sortie de commande n'a rien à faire dans la page.

struct Ouverte {
    pid: u32,
    entree: ChildStdin,
}

#[derive(Default)]
pub struct Ias(Mutex<HashMap<String, Ouverte>>);

impl Ias {
    fn place(&self) -> std::sync::MutexGuard<'_, HashMap<String, Ouverte>> {
        self.0.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub fn tout_fermer(&self) {
        for (_, ia) in self.place().drain() {
            arreter(ia.pid);
        }
    }
}

/// Arrête le programme et ce qu'il a lancé, un rendu par exemple.
fn arreter(pid: u32) {
    let mut fin = Command::new("taskkill");
    std::os::windows::process::CommandExt::creation_flags(&mut fin, SANS_FENETRE);
    let _ = fin.args(["/PID", &pid.to_string(), "/T", "/F"]).stdout(Stdio::null()).stderr(Stdio::null()).status();
}

fn trouver(nom: &str) -> Option<PathBuf> {
    let chemins = std::env::var_os("PATH").unwrap_or_default();
    let habituel = std::env::var_os("USERPROFILE").map(|p| PathBuf::from(p).join(".local/bin"));
    std::env::split_paths(&chemins).chain(habituel).flat_map(|d| [d.join(format!("{nom}.exe")), d.join(format!("{nom}.cmd"))]).find(|f| f.is_file())
}

fn consigne() -> String {
    include_str!("consigne.md").replace("{maison}", &crate::maison().to_string_lossy())
}

/// L'IA attend une décision : la personne doit voir la demande en entier, et l'IA la retrouver telle quelle.
fn attend_reponse(message: &Value) -> bool {
    message["type"] == "control_request" || (message.get("id").is_some() && message.get("method").is_some())
}

/// Coupe les textes trop longs, où qu'ils soient dans le message.
fn raccourcir(v: &mut Value) {
    match v {
        Value::String(s) if s.len() > TROP_LONG => *s = s.chars().take(2000).collect(),
        Value::Array(l) => l.iter_mut().for_each(raccourcir),
        Value::Object(o) => o.values_mut().for_each(raccourcir),
        _ => {}
    }
}

/// Ouvre une conversation, neuve ou reprise. Rend la consigne et les dossiers où l'IA peut écrire.
#[tauri::command]
pub async fn ia_ouvrir(app: AppHandle, etat: State<'_, Ias>, cle: String, ia: String, reprise: Option<String>) -> Result<Value, String> {
    let maison = crate::maison();
    let (nom, clair) = match ia.as_str() {
        "claude" => ("claude", "Claude Code"),
        "chatgpt" => ("codex", "Codex"),
        _ => return Err("IA inconnue".into()),
    };
    if reprise.as_deref().is_some_and(|r| r.len() > 64 || !r.chars().all(|c| c.is_ascii_hexdigit() || c == '-')) {
        return Err("Conversation illisible".into());
    }
    let mut commande = Command::new(trouver(nom).ok_or(format!("{clair} n'est pas installé sur ce PC"))?);
    if nom == "claude" {
        commande.args(["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages"]);
        commande.args(["--permission-prompt-tool", "stdio", "--permission-mode", "default", "--setting-sources", "project", "--strict-mcp-config"]);
        commande.args(["--disallowedTools", "AskUserQuestion", "--settings", include_str!("droits.json"), "--append-system-prompt", &consigne()]);
        if let Some(r) = &reprise {
            commande.args(["--resume", r]);
        }
    } else {
        // Les automatismes personnels de Codex restent en dehors de Shorty. Son fichier de réglages n'est pas touché.
        commande.args(["app-server", "-c", "features.hooks=false", "-c", "notify=[]"]);
    }
    // Lancée depuis une session de Claude Code, l'application en garderait les réglages.
    for (variable, _) in std::env::vars_os() {
        let v = variable.to_string_lossy();
        if v == "CLAUDECODE" || (v.starts_with("CLAUDE_CODE_") && v != "CLAUDE_CODE_OAUTH_TOKEN" && v != "CLAUDE_CODE_GIT_BASH_PATH") {
            commande.env_remove(&variable);
        }
    }
    std::os::windows::process::CommandExt::creation_flags(&mut commande, SANS_FENETRE);
    commande.current_dir(&maison).env("PYTHONUTF8", "1").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut processus = commande.spawn().map_err(|e| format!("{clair} ne démarre pas : {e}"))?;
    let entree = processus.stdin.take().ok_or("Entrée absente")?;
    let sortie = processus.stdout.take().ok_or("Sortie absente")?;
    let erreurs = processus.stderr.take().ok_or("Erreurs absentes")?;
    let pid = processus.id();
    if let Some(avant) = etat.place().insert(cle.clone(), Ouverte { pid, entree }) {
        arreter(avant.pid);
    }
    let plaintes = std::thread::spawn(move || {
        let mut texte = Vec::new();
        let _ = BufReader::new(erreurs).read_to_end(&mut texte);
        let texte = String::from_utf8_lossy(&texte);
        texte.chars().skip(texte.chars().count().saturating_sub(1500)).collect::<String>()
    });
    std::thread::spawn(move || {
        for ligne in BufReader::new(sortie).split(b'\n').map_while(Result::ok) {
            if let Ok(mut message) = serde_json::from_slice::<Value>(&ligne) {
                if !attend_reponse(&message) {
                    raccourcir(&mut message);
                }
                let _ = app.emit("ia", json!({ "cle": cle, "pid": pid, "message": message }));
            }
        }
        let code = processus.wait().ok().and_then(|s| s.code());
        let ias = app.state::<Ias>();
        let mut place = ias.place();
        if place.get(&cle).is_some_and(|o| o.pid == pid) {
            place.remove(&cle);
        }
        drop(place);
        let _ = app.emit("ia-fin", json!({ "cle": cle, "pid": pid, "code": code, "erreur": plaintes.join().unwrap_or_default() }));
    });
    let ecrire: Vec<_> = ["output", "campaigns", "input", "temp"].iter().map(|d| maison.join(d)).collect();
    Ok(json!({ "pid": pid, "consigne": consigne(), "maison": maison, "ecrire": ecrire }))
}

#[tauri::command]
pub async fn ia_ecrire(etat: State<'_, Ias>, cle: String, message: Value) -> Result<(), String> {
    let mut place = etat.place();
    let ia = place.get_mut(&cle).ok_or("La conversation est fermée")?;
    writeln!(ia.entree, "{message}").and_then(|_| ia.entree.flush()).map_err(|_| "L'IA s'est arrêtée".to_string())
}

/// Ferme une conversation. `net` arrête aussi ce qu'elle est en train de faire.
#[tauri::command]
pub async fn ia_fermer(etat: State<'_, Ias>, cle: String, net: bool) -> Result<(), String> {
    let ouverte = etat.place().remove(&cle); // L'entrée se ferme ici : au repos, le programme se termine seul.
    if let (Some(ia), true) = (ouverte, net) {
        arreter(ia.pid);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn une_demande_d_accord_n_est_jamais_coupee() {
        assert!(attend_reponse(&json!({ "type": "control_request", "request": {} })));
        assert!(attend_reponse(&json!({ "id": 3, "method": "item/commandExecution/requestApproval" })));
        assert!(!attend_reponse(&json!({ "method": "item/completed" })));
        assert!(!attend_reponse(&json!({ "id": 3, "result": {} })));
    }
}
