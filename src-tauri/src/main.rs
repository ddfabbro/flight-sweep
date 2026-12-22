#![cfg_attr(windows, windows_subsystem = "windows")]

#[cfg(windows)]
mod caption;
#[cfg(any(test, all(feature = "bundled", unix)))]
mod runtime;
mod service;

use serde_json::Value;
use service::Service;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{
    webview::NewWindowResponse,
    window::{ProgressBarState, ProgressBarStatus},
    Manager, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_window_state::{Builder as WindowState, StateFlags};

static READY: AtomicBool = AtomicBool::new(false);
static SMOKE: AtomicBool = AtomicBool::new(false);

#[tauri::command]
async fn session(window: WebviewWindow) -> Result<(String, String), String> {
    if window.label() != "main" {
        return Err("Invalid window".into());
    }
    tauri::async_runtime::spawn_blocking(move || window.state::<Service>().connect())
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn desktop(window: WebviewWindow, action: String, value: Value) -> Result<bool, String> {
    if window.label() != "main" {
        return Err("Invalid window".into());
    }
    handle(&window, &action, value).map_err(|e| e.to_string())
}

fn handle(w: &WebviewWindow, action: &str, value: Value) -> tauri::Result<bool> {
    match action {
        "ready" => {
            READY.store(true, Ordering::Release);
            if SMOKE.load(Ordering::Relaxed) {
                w.app_handle().exit(if value == true { 0 } else { 1 });
                return Ok(true);
            }
            w.show()?;
            w.set_focus()?;
            if let Some(s) = w.get_webview_window("splash") {
                s.destroy()?;
            }
        }
        "zoomed" => return w.is_maximized(),
        "is_fullscreen" => return w.is_fullscreen(),
        "toggle" => {
            if w.is_maximized()? {
                w.unmaximize()?
            } else {
                w.maximize()?
            }
        }
        "minimize" => w.minimize()?,
        "drag" => w.start_dragging()?,
        "fullscreen" => {
            let full = !w.is_fullscreen()?;
            #[cfg(windows)]
            caption::fullscreen(full);
            w.set_fullscreen(full)?;
            return Ok(full);
        }
        "close" => w.close()?,
        "quit" => {
            if w.is_fullscreen()? {
                w.set_fullscreen(false)?;
            }
            w.app_handle().exit(0);
        }
        "zoom" => {
            if let Some(z) = value.as_f64() {
                w.set_zoom(z.clamp(0.7, 1.8))?;
            }
        }
        "progress" => {
            let progress = value.as_u64().map(|p| p.min(100));
            let status = if progress.is_some() {
                ProgressBarStatus::Normal
            } else {
                ProgressBarStatus::None
            };
            w.set_progress_bar(ProgressBarState {
                status: Some(status),
                progress,
            })?;
        }
        "notify" if !w.is_focused()? || w.is_minimized()? => {
            let title = value.as_str().unwrap_or("Flight search");
            let _ = w
                .notification()
                .builder()
                .title("FlightSweep")
                .body(format!("{title} · Search complete"))
                .show();
        }
        #[cfg(windows)]
        "menu" => caption::menu(w)?,
        #[cfg(windows)]
        "caption" => caption::update(value),
        _ => return Ok(false),
    }
    Ok(true)
}

fn main() {
    let smoke = std::env::args().any(|s| s == "--smoke-test");
    SMOKE.store(smoke, Ordering::Relaxed);
    let mut builder = tauri::Builder::default();
    if !smoke {
        builder = builder
            .plugin(tauri_plugin_single_instance::init(|app, _, _| {
                if let Some(w) = app.get_webview_window("main") {
                    if READY.load(Ordering::Acquire) {
                        let _ = w.unminimize();
                        let _ = w.show();
                        let _ = w.set_focus();
                    }
                }
            }))
            .plugin(
                WindowState::default()
                    .with_denylist(&["splash"])
                    .with_state_flags(
                        StateFlags::POSITION | StateFlags::SIZE | StateFlags::MAXIMIZED,
                    )
                    .build(),
            );
    }
    let app = builder
        .plugin(tauri_plugin_notification::init())
        .invoke_handler(tauri::generate_handler![session, desktop])
        .setup(move |app| {
            #[cfg(all(feature = "bundled", unix))]
            let service_root = {
                let runtime = runtime::prepare()?;
                let root = runtime.path.clone();
                app.manage(runtime);
                root
            };
            #[cfg(not(all(feature = "bundled", unix)))]
            let service_root = std::env::current_exe()?.parent().unwrap().to_owned();
            app.manage(Service::start(&service_root)?);
            if !smoke {
                WebviewWindowBuilder::new(app, "splash", WebviewUrl::App("splash.html".into()))
                    .title("FlightSweep")
                    .inner_size(420., 220.)
                    .center()
                    .resizable(false)
                    .decorations(false)
                    // Tauri's Windows shadow adds a white border to frameless windows.
                    .shadow(!cfg!(windows))
                    .background_color(tauri::window::Color(0x20, 0x23, 0x28, 0xff))
                    .skip_taskbar(true)
                    .build()?;
            }
            let mut main = WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
                .title("FlightSweep")
                .inner_size(1240., 850.)
                .min_inner_size(380., 540.)
                .center()
                .visible(false)
                .decorations(!cfg!(windows))
                .shadow(true)
                .disable_drag_drop_handler()
                .on_navigation(|url| {
                    matches!(
                        (url.scheme(), url.host_str()),
                        ("http" | "https", Some("tauri.localhost")) | ("tauri", Some("localhost"))
                    ) && url.port().is_none()
                })
                .on_new_window(|url, _| {
                    if external_link(&url) {
                        let _ = open::that_detached(url.as_str());
                    }
                    NewWindowResponse::Deny
                });
            if smoke {
                main = main.data_directory(
                    std::env::temp_dir().join(format!("sweep-test-{}", std::process::id())),
                );
            }
            let _window = main.build()?;
            #[cfg(windows)]
            caption::install(&_window)?;
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                std::thread::sleep(std::time::Duration::from_secs(40));
                if !READY.load(Ordering::Acquire) {
                    handle.exit(1);
                }
            });
            Ok(())
        })
        .on_window_event(|w, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if w.label() == "main" && READY.load(Ordering::Acquire) {
                    api.prevent_close();
                    if let Some(main) = w.get_webview_window("main") {
                        let _ = main.eval("window.dispatchEvent(new Event('desktop-close'))");
                    }
                } else {
                    w.app_handle().exit(0);
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("Failed to launch FlightSweep");
    app.run(|app, event| {
        if let RunEvent::Exit = event {
            if let Some(service) = app.try_state::<Service>() {
                service.stop();
            }
        }
    });
}

fn external_link(url: &tauri::Url) -> bool {
    matches!(
        url.as_str(),
        "https://github.com/ddfabbro/flight-sweep"
            | "https://github.com/ddfabbro/flight-sweep/issues/new"
    ) || (url.scheme() == "https"
        && url.host_str() == Some("www.google.com")
        && url.path().starts_with("/travel/flights"))
}

#[cfg(test)]
mod link_tests {
    #[test]
    fn only_open_project_links_and_flight_offers() {
        let allowed = |s: &str| super::external_link(&tauri::Url::parse(s).unwrap());
        assert!(allowed("https://github.com/ddfabbro/flight-sweep"));
        assert!(allowed(
            "https://github.com/ddfabbro/flight-sweep/issues/new"
        ));
        assert!(allowed("https://www.google.com/travel/flights?test=1"));
        assert!(!allowed("https://github.com/ddfabbro/flight-sweep/other"));
        assert!(!allowed("https://example.org/"));
    }
}
