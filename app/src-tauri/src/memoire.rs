//! Rend la mémoire à Windows quand la fenêtre n'est pas devant, là où Shorty fait ses rendus, et après une vidéo.
use tauri::{WebviewWindow, WindowEvent};
use webview2_com::Microsoft::Web::WebView2::Win32::{
    ICoreWebView2_19, COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW, COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL,
};
use windows_core::Interface;

/// Au niveau bas, WebView2 vide ses réserves. Il les refait à la demande au niveau normal.
pub fn regler(fenetre: &WebviewWindow, bas: bool) {
    let niveau = if bas { COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW } else { COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL };
    let _ = fenetre.with_webview(move |vue| unsafe {
        if let Ok(coeur) = vue.controller().CoreWebView2().and_then(|c| c.cast::<ICoreWebView2_19>()) {
            let _ = coeur.SetMemoryUsageTargetLevel(niveau);
        }
    });
}

pub fn suivre(fenetre: &WebviewWindow) {
    let page = fenetre.clone();
    fenetre.on_window_event(move |evenement| {
        if let WindowEvent::Focused(devant) = evenement {
            regler(&page, !devant);
        }
    });
}

/// La page l'appelle quand elle a fermé une vidéo ou les aperçus de sous-titres.
#[tauri::command]
pub async fn alleger(fenetre: WebviewWindow) {
    regler(&fenetre, true);
    std::thread::sleep(std::time::Duration::from_millis(700));
    if fenetre.is_focused().unwrap_or(true) {
        regler(&fenetre, false);
    }
}
