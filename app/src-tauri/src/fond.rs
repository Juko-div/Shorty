//! Fermer la fenêtre la cache. Shorty reste près de l'horloge, et « Quitter » l'arrête vraiment.
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{App, AppHandle, Emitter, Manager, WebviewWindow, WindowEvent};

struct Entrees(MenuItem<tauri::Wry>, MenuItem<tauri::Wry>);

pub fn montrer(app: &AppHandle) {
    if let Some(f) = app.get_webview_window("main") {
        let _ = f.show();
        let _ = f.unminimize();
        let _ = f.set_focus();
    }
}

/// Le menu de l'icône suit la langue de l'application.
pub fn nommer(app: &AppHandle, francais: bool) {
    if let Some(e) = app.try_state::<Entrees>() {
        let _ = e.0.set_text(if francais { "Ouvrir Shorty" } else { "Open Shorty" });
        let _ = e.1.set_text(if francais { "Quitter" } else { "Quit" });
    }
}

/// La première fois que la fenêtre se cache, Shorty dit où le retrouver.
#[tauri::command]
pub fn rappeler(app: AppHandle) {
    let (fr, _) = app.state::<crate::suivi::Choix>().lire();
    let (titre, texte) = if fr { ("Shorty reste ouvert", "Il est près de l'horloge. Clic droit sur son icône pour le quitter.") } else { ("Shorty is still open", "It is near the clock. Right-click its icon to quit.") };
    let _ = crate::suivi::prevenir(&app, titre, texte, None);
}

pub fn installer(app: &App, fenetre: &WebviewWindow) -> tauri::Result<()> {
    let ouvrir = MenuItem::with_id(app, "ouvrir", "Open Shorty", true, None::<&str>)?;
    let quitter = MenuItem::with_id(app, "quitter", "Quit", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&ouvrir, &quitter])?;
    let mut icone = TrayIconBuilder::with_id("shorty").tooltip("Shorty").menu(&menu).show_menu_on_left_click(false);
    if let Some(image) = app.default_window_icon() {
        icone = icone.icon(image.clone());
    }
    icone
        .on_menu_event(|app, e| match e.id().as_ref() {
            "ouvrir" => montrer(app),
            "quitter" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|icone, e| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
                montrer(icone.app_handle());
            }
        })
        .build(app)?;
    app.manage(Entrees(ouvrir, quitter));
    let page = fenetre.clone();
    fenetre.on_window_event(move |e| {
        if let WindowEvent::CloseRequested { api, .. } = e {
            api.prevent_close();
            let _ = page.hide();
            crate::memoire::regler(&page, true);
            let _ = page.emit("cachee", ());
        }
    });
    Ok(())
}
