//! HTML → PDF con el propio WebView2: una ventana oculta abre el informe y lo imprime en A4.

use std::path::Path;

use tauri::AppHandle;

/// Hay que llamarla fuera del hilo de la ventana: espera a que termine la impresión.
#[cfg(windows)]
pub fn save(app: &AppHandle, html: &str, path: &Path) -> Result<(), String> {
    use std::sync::mpsc;
    use std::time::Duration;

    use tauri::webview::PageLoadEvent;
    use tauri::{WebviewUrl, WebviewWindowBuilder};

    static NEXT: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
    let id = format!("pdf-{}-{}", std::process::id(), NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    let source = std::env::temp_dir().join(format!("wifiquien-{id}.html"));
    std::fs::write(&source, html).map_err(|e| format!("No se pudo preparar el PDF: {e}"))?;
    let result = (|| {
        let url = tauri::Url::from_file_path(&source).map_err(|_| "No se pudo preparar el PDF.".to_string())?;
        let (loaded, on_loaded) = mpsc::channel();
        let window = WebviewWindowBuilder::new(app, &id, WebviewUrl::External(url))
            .visible(false)
            .skip_taskbar(true)
            .disable_javascript()
            .on_page_load(move |_, p| {
                if p.event() == PageLoadEvent::Finished {
                    let _ = loaded.send(());
                }
            })
            .build()
            .map_err(|e| format!("No se pudo preparar el PDF: {e}"))?;
        let printed = (|| {
            on_loaded.recv_timeout(Duration::from_secs(20)).map_err(|_| "El informe no se ha podido abrir.".to_string())?;
            let (done, on_done) = mpsc::channel();
            let target = path.to_path_buf();
            window
                .with_webview(move |w| {
                    let fail = done.clone();
                    if let Err(e) = print(&w, &target, done) {
                        let _ = fail.send(Err(e.to_string()));
                    }
                })
                .map_err(|e| e.to_string())?;
            match on_done.recv_timeout(Duration::from_secs(60)) {
                Ok(Ok(true)) => Ok(()),
                Ok(Ok(false)) => Err("No se pudo guardar el PDF. ¿Está abierto en otro programa?".to_string()),
                Ok(Err(e)) => Err(format!("No se pudo crear el PDF: {e}")),
                Err(_) => Err("El PDF ha tardado demasiado.".into()),
            }
        })();
        let _ = window.destroy();
        printed
    })();
    let _ = std::fs::remove_file(&source);
    result
}

#[cfg(windows)]
fn print(
    w: &tauri::webview::PlatformWebview,
    path: &Path,
    done: std::sync::mpsc::Sender<Result<bool, String>>,
) -> windows_core::Result<()> {
    use webview2_com::Microsoft::Web::WebView2::Win32::{ICoreWebView2_7, ICoreWebView2Environment6};
    use webview2_com::PrintToPdfCompletedHandler;
    use windows_core::{HSTRING, Interface};

    const MARGIN: f64 = 0.55; // pulgadas (14 mm)
    unsafe {
        let view: ICoreWebView2_7 = w.controller().CoreWebView2()?.cast()?;
        let s = w.environment().cast::<ICoreWebView2Environment6>()?.CreatePrintSettings()?;
        s.SetPageWidth(8.27)?;
        s.SetPageHeight(11.69)?;
        s.SetMarginTop(MARGIN)?;
        s.SetMarginBottom(MARGIN)?;
        s.SetMarginLeft(MARGIN)?;
        s.SetMarginRight(MARGIN)?;
        s.SetShouldPrintBackgrounds(true)?;
        let handler = PrintToPdfCompletedHandler::create(Box::new(move |status, ok| {
            let _ = done.send(status.map(|_| ok).map_err(|e| e.to_string()));
            Ok(())
        }));
        view.PrintToPdf(&HSTRING::from(path.as_os_str()), &s, &handler)
    }
}

#[cfg(not(windows))]
pub fn save(_: &AppHandle, _: &str, _: &Path) -> Result<(), String> {
    Err("En este sistema, guarda el informe como página web e imprímelo a PDF desde el navegador.".into())
}
