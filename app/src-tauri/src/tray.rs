//! Icono junto al reloj: con los avisos activados, cerrar la ventana la esconde y WifiQuién sigue vigilando.

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, Window, WindowEvent, Wry};
use wifiquien_core::alerts::AlertCenter;
use wifiquien_core::db::Store;

use crate::AppState;

const ID: &str = "wifiquien";

/// Las líneas del menú: las dos que resumen el estado y las tres órdenes (para cambiarles el idioma).
struct Status([MenuItem<Wry>; 5]);

const ORDERS: [&str; 3] = ["Abrir WifiQuién", "Escanear ahora", "Salir"];

pub fn show(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

pub fn build(app: &AppHandle) -> tauri::Result<()> {
    let item = |id: &str, text: &str, on: bool| MenuItem::with_id(app, id, text, on, None::<&str>);
    let t = crate::i18n::t;
    let status = Status([
        item("s1", &t("Sin escanear"), false)?,
        item("s2", "Internet: —", false)?,
        item("open", &t(ORDERS[0]), true)?,
        item("scan", &t(ORDERS[1]), true)?,
        item("quit", &t(ORDERS[2]), true)?,
    ]);
    let sep = || PredefinedMenuItem::separator(app);
    let [s1, s2, open, scan, quit] = &status.0;
    let menu = Menu::with_items(app, &[s1, s2, &sep()?, open, scan, &sep()?, quit])?;
    let mut tray = TrayIconBuilder::with_id(ID)
        .tooltip("WifiQuién")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, e| match e.id().as_ref() {
            "open" => show(app),
            "scan" => {
                let app = app.clone();
                std::thread::spawn(move || {
                    if let Ok(s) = crate::do_scan(&app, false) {
                        let _ = app.emit("scan-done", s.new_count);
                    }
                });
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, e| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
                show(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    app.manage(status);
    Ok(())
}

/// Actualiza el resumen del icono. No hay que llamarla con la base de datos bloqueada.
pub fn refresh(app: &AppHandle) {
    let state = app.state::<AppState>();
    let Ok(net) = crate::network(&state) else { return };
    let conn = state.conn.lock().unwrap().clone();
    let (online, unknown, alerts) = {
        let store = state.store.lock().unwrap();
        let devs = store.devices_with_status(&net).unwrap_or_default();
        let unknown = devs.iter().filter(|d| d.online && !d.known && !d.trusted()).count();
        (devs.iter().filter(|d| d.online).count(), unknown, AlertCenter::new(&store).open_count(&net).unwrap_or(0))
    };
    let internet = match conn {
        None => "—".into(),
        Some(c) => c.internet_ms.map_or("sin Internet".into(), |ms| format!("{ms:.0} ms")),
    };
    let t = crate::i18n::t;
    let lab = if *state.lab.lock().unwrap() { t(" (laboratorio)") } else { String::new() };
    let l1 = t(&format!("{online} aparatos · {unknown} sin identificar"));
    let l2 = t(&format!("Internet: {internet} · {alerts} alertas"));
    if let Some(s) = app.try_state::<Status>() {
        let _ = s.0[0].set_text(&l1);
        let _ = s.0[1].set_text(&l2);
        for (item, text) in s.0[2..].iter().zip(ORDERS) {
            let _ = item.set_text(t(text));
        }
    }
    if let Some(t) = app.tray_by_id(ID) {
        let _ = t.set_tooltip(Some(format!("WifiQuién{lab}\n{l1}\n{l2}")));
    }
}

pub fn on_window_event(window: &Window, event: &WindowEvent) {
    let WindowEvent::CloseRequested { api, .. } = event else { return };
    if window.label() != "main" {
        return;
    }
    let app = window.app_handle();
    // los ajustes reales, aunque se esté en el laboratorio
    let (background, first) = Store::open(None).map_or((false, false), |store| {
        let on = |k: &str| store.get_setting(k).ok().flatten().is_some_and(|v| v == "1");
        let background = on("alerts") && app.tray_by_id(ID).is_some();
        let first = background && !on("tray_hint_shown");
        if first {
            let _ = store.set_setting("tray_hint_shown", "1");
        }
        (background, first)
    });
    if !background {
        app.exit(0);
        return;
    }
    api.prevent_close();
    let _ = window.hide();
    if first {
        crate::notify(app, "WifiQuién", "Sigo vigilando tu wifi desde aquí. Clic derecho en el icono para salir.");
    }
}
