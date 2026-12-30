//! Suit les posts programmés, fenêtre ouverte ou cachée, et prévient avec une notification de Windows.
//! Rien ne tourne entre deux posts : le programme Python dit quand il faudra regarder à nouveau.
use serde_json::Value;
use std::process::{Command, Stdio};
use std::sync::mpsc::{channel, RecvTimeoutError};
use std::sync::Mutex;
use std::time::{Duration, SystemTime};
use tauri::{AppHandle, Emitter, Listener, Manager};
use tauri_winrt_notification::{IconCrop, Toast};
use windows_sys::Win32::Media::Audio::{PlaySoundW, SND_ASYNC, SND_MEMORY, SND_NODEFAULT};
use windows_sys::Win32::Networking::WinInet::InternetGetConnectedState;
use windows_sys::Win32::System::Power::{GetSystemPowerStatus, SetThreadExecutionState, ES_CONTINUOUS, ES_SYSTEM_REQUIRED, SYSTEM_POWER_STATUS};
use windows_sys::Win32::UI::Shell::{SHQueryUserNotificationState, QUNS_ACCEPTS_NOTIFICATIONS};

const NOM: &str = "fr.shorty.app"; // L'identité de l'application dans les réglages de notification de Windows.
const TRANCHE: Duration = Duration::from_secs(30); // L'attente suit l'horloge : elle survit à une mise en veille du PC.
static LIEN: &[u8] = include_bytes!("../sons/lien.wav");
static ECHEC: &[u8] = include_bytes!("../sons/echec.wav");

/// Ce que la page a réglé : la langue et le son.
#[derive(Default)]
pub struct Choix(Mutex<(bool, bool)>); // (français, muet)

impl Choix {
    pub fn lire(&self) -> (bool, bool) {
        *self.0.lock().unwrap_or_else(|e| e.into_inner())
    }
}

#[tauri::command]
pub fn choix(app: AppHandle, francais: bool, muet: bool) {
    *app.state::<Choix>().0.lock().unwrap_or_else(|e| e.into_inner()) = (francais, muet);
    crate::fond::nommer(&app, francais);
}

#[tauri::command]
pub fn ecouter(echec: bool) {
    jouer(if echec { ECHEC } else { LIEN });
}

fn jouer(son: &'static [u8]) {
    // SAFETY : le son est dans le programme, il reste lisible pendant toute la lecture.
    unsafe { PlaySoundW(son.as_ptr().cast(), std::ptr::null_mut(), SND_MEMORY | SND_ASYNC | SND_NODEFAULT) };
}

/// Windows dit quand un jeu, une présentation ou un plein écran ne doit pas être dérangé.
fn disponible() -> bool {
    let mut etat = 0;
    unsafe { SHQueryUserNotificationState(&mut etat) != 0 || etat == QUNS_ACCEPTS_NOTIFICATIONS }
}

/// Windows sait si le PC a un réseau, sans rien demander à Internet.
fn en_ligne() -> bool {
    let mut genre = 0;
    unsafe { InternetGetConnectedState(&mut genre, 0) != 0 }
}

/// Empêche la mise en veille tant qu'un post attend d'être soumis, seulement sur secteur : la batterie ne se vide pas pour ça.
/// La demande tient au fil qui la fait : elle tombe avec l'application.
fn veiller(oui: bool) {
    let mut courant: SYSTEM_POWER_STATUS = unsafe { std::mem::zeroed() };
    let branche = unsafe { GetSystemPowerStatus(&mut courant) != 0 && courant.ACLineStatus == 1 };
    unsafe { SetThreadExecutionState(if oui && branche { ES_CONTINUOUS | ES_SYSTEM_REQUIRED } else { ES_CONTINUOUS }) };
}

/// Donne à Windows le nom et l'icône à montrer sur les notifications.
pub fn inscrire() {
    let icone = crate::code().join("app/src-tauri/icons/icon.png");
    if let Ok((cle, _)) = winreg::RegKey::predef(winreg::enums::HKEY_CURRENT_USER).create_subkey(format!(r"Software\Classes\AppUserModelId\{NOM}")) {
        let _ = cle.set_value("DisplayName", &"Shorty");
        let _ = cle.set_value("IconUri", &icone.to_string_lossy().as_ref());
    }
}

/// Un clic sur la notification rouvre la fenêtre, sur la campagne s'il y en a une.
pub fn prevenir(app: &AppHandle, titre: &str, texte: &str, campagne: Option<String>) -> Result<(), String> {
    let (ici, icone) = (app.clone(), crate::code().join("app/src-tauri/icons/icon.png"));
    let clic = move |_| {
        crate::fond::montrer(&ici);
        if let Some(c) = &campagne {
            let _ = ici.emit("ouvrir-campagne", c);
        }
        Ok(())
    };
    Toast::new(NOM).icon(&icone, IconCrop::Square, "Shorty").title(titre).text1(texte).sound(None).on_activated(clic).show().map_err(|e| e.to_string())
}

fn reseau(p: &Value) -> String {
    let nom = match p["platform"].as_str() { Some("youtube") => "YouTube", Some("instagram") => "Instagram", _ => "TikTok" };
    p["account"].as_str().map_or(nom.to_string(), |c| format!("{nom} · {c}"))
}

/// Le titre et le texte d'une notification, pour toutes les nouvelles de la même sorte.
fn dire(sorte: &str, l: &[&Value], fr: bool) -> (String, String) {
    let n = l.len();
    let titre = match (sorte, fr, n) {
        ("link", true, 1) if l[0]["link"] == false => "Post en ligne, lien à copier depuis TikTok".into(),
        ("link", false, 1) if l[0]["link"] == false => "Post online, copy its link from TikTok".into(),
        ("link", true, 1) => "Lien disponible".into(),
        ("link", false, 1) => "Link ready".into(),
        ("link", true, _) => format!("{n} liens disponibles"),
        ("link", false, _) => format!("{n} links ready"),
        ("failed", true, 1) => "Un post a échoué".into(),
        ("failed", false, 1) => "A post failed".into(),
        ("failed", true, _) => format!("{n} posts ont échoué"),
        ("failed", false, _) => format!("{n} posts failed"),
        ("again", true, 1) => "Post raté, remis en fin de file".into(),
        ("again", false, 1) => "Failed post, back at the end of the queue".into(),
        ("again", true, _) => format!("{n} posts ratés, remis en fin de file"),
        ("again", false, _) => format!("{n} failed posts, back at the end of the queue"),
        ("submitted", true, 1) => "Lien soumis à Content Rewards".into(),
        ("submitted", false, 1) => "Link submitted to Content Rewards".into(),
        ("submitted", true, _) => format!("{n} liens soumis à Content Rewards"),
        ("submitted", false, _) => format!("{n} links submitted to Content Rewards"),
        ("refused", true, _) => "Soumission refusée par Content Rewards".into(),
        ("refused", false, _) => "Submission refused by Content Rewards".into(),
        ("rejected", true, _) => "Clip rejeté sur Content Rewards".into(),
        ("rejected", false, _) => "Clip rejected on Content Rewards".into(),
        ("unsubmitted", true, _) => "Lien pas encore soumis, le temps presse".into(),
        ("unsubmitted", false, _) => "Link not submitted yet, time is short".into(),
        ("missed", true, _) => "Lien pas soumis à temps".into(),
        ("missed", false, _) => "Link not submitted in time".into(),
        ("signed_out", true, _) => "Reconnecte Content Rewards".into(),
        ("signed_out", false, _) => "Connect Content Rewards again".into(),
        ("ending", true, _) => "Content Rewards : reconnecte ton compte sous 3 jours".into(),
        ("ending", false, _) => "Content Rewards: sign in again within 3 days".into(),
        (_, true, 1) if l[0]["online"] == true => "Post en ligne, son lien tarde".into(),
        (_, false, 1) if l[0]["online"] == true => "Post online, its link is late".into(),
        (_, true, 1) => "Un post n'est pas encore confirmé".into(),
        (_, false, 1) => "A post is not confirmed yet".into(),
        (_, true, _) => format!("{n} posts se font attendre"),
        (_, false, _) => format!("{n} posts are late"),
    };
    let texte = if matches!(sorte, "signed_out" | "ending") { l[0]["title"].as_str().unwrap_or_default().into() } else if n == 1 { format!("{}\n{}", l[0]["title"].as_str().unwrap_or_default(), reseau(l[0])) } else {
        let mut noms: Vec<_> = l.iter().filter_map(|p| p["campaign"].as_str()).collect();
        noms.dedup();
        noms.join(", ")
    };
    (titre, texte)
}

fn annoncer(app: &AppHandle, nouvelles: &[Value]) {
    let (fr, muet) = app.state::<Choix>().lire();
    for sorte in ["submitted", "link", "failed", "again", "late", "unsubmitted", "missed", "refused", "rejected", "signed_out", "ending"] {
        let l: Vec<_> = nouvelles.iter().filter(|p| p["kind"] == sorte).collect();
        if l.is_empty() {
            continue;
        }
        let (titre, texte) = dire(sorte, &l, fr);
        let montree = prevenir(app, &titre, &texte, l[0]["campaign"].as_str().map(str::to_owned));
        if montree.is_ok() && !muet && matches!(sorte, "link" | "submitted" | "failed" | "refused" | "unsubmitted" | "signed_out") && disponible() {
            jouer(if matches!(sorte, "link" | "submitted") { LIEN } else { ECHEC });
        }
    }
}

/// Regarde une fois où en sont les posts. Sans post dû, ce programme ne se connecte à rien.
fn regarder() -> Option<Value> {
    let code = crate::code();
    let mut commande = Command::new(code.join(".venv/Scripts/python.exe"));
    commande.args(["-B", "-X", "utf8", "-m", "tools.publication_watch"]).current_dir(&code).stdin(Stdio::null()).stderr(Stdio::null());
    std::os::windows::process::CommandExt::creation_flags(&mut commande, 0x0800_0000); // Sans fenêtre noire.
    serde_json::from_slice(&commande.output().ok()?.stdout).ok()
}

pub fn suivre(app: AppHandle) {
    let (envoi, recu) = channel();
    app.listen_any("publications", move |_| { let _ = envoi.send(()); }); // Un post vient d'être programmé, ou son registre a changé.
    std::thread::spawn(move || {
        std::thread::sleep(Duration::from_secs(8)); // L'ouverture passe d'abord.
        let (mut echecs, mut eveille) = (0u32, false);
        loop {
            let reponse = regarder();
            let souci = reponse.as_ref().is_none_or(|r| !r["error"].is_null());
            if let Some(l) = reponse.as_ref().and_then(|r| r["news"].as_array()) {
                annoncer(&app, l);
            }
            echecs = if souci { echecs + 1 } else { 0 };
            let oui = |nom: &str| reponse.as_ref().is_some_and(|r| r[nom] == true);
            if reponse.is_some() {
                eveille = oui("awake");
            }
            let suite = reponse.as_ref().and_then(|r| r["next"].as_u64());
            // Sans réponse de Schedchie : 1, 2, 4, puis 30 minutes au plus entre deux essais. Une minute quand un lien attend d'être soumis.
            let attente = if souci { Some((30u64 << echecs.min(6)).min(if oui("urgent") { 60 } else { 1800 })) } else { suite.map(|s| s.max(5)) };
            let reveil = attente.map(|s| SystemTime::now() + Duration::from_secs(s));
            let mut reseau = en_ligne();
            loop {
                veiller(eveille);
                let avant = std::mem::replace(&mut reseau, en_ligne());
                if souci && reseau && !avant {
                    break; // Le réseau revient : on n'attend pas la fin du délai.
                }
                match recu.recv_timeout(TRANCHE.min(reveil.map_or(TRANCHE, |r| r.duration_since(SystemTime::now()).unwrap_or_default()))) {
                    Ok(()) if !souci => break,
                    Err(RecvTimeoutError::Disconnected) => return,
                    _ if reveil.is_some_and(|r| SystemTime::now() >= r) => break,
                    _ => {}
                }
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn une_seule_notification_pour_plusieurs_liens() {
        let p = json!({ "kind": "link", "campaign": "Caylus", "title": "Le clip", "platform": "instagram", "account": "moi", "link": true });
        assert_eq!(dire("link", &[&p], true), ("Lien disponible".into(), "Le clip\nInstagram · moi".into()));
        assert_eq!(dire("link", &[&p, &p], true), ("2 liens disponibles".into(), "Caylus".into()));
        assert_eq!(dire("failed", &[&p], false).0, "A post failed");
        assert_eq!(dire("again", &[&p], true).0, "Post raté, remis en fin de file");
    }
}
