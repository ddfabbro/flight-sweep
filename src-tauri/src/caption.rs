//! Route the Svelte maximize button through Windows' non-client hit test.
//! The shell owns Snap Layouts, drag-to-snap, sizing and the system menu.
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Mutex,
};
use windows_sys::Win32::{
    Foundation::{HWND, LPARAM, LRESULT, POINT, WPARAM},
    Graphics::Gdi::ScreenToClient,
    UI::{
        Shell::{DefSubclassProc, SetWindowSubclass},
        WindowsAndMessaging::*,
    },
};

static CAPTION: Mutex<[i32; 6]> = Mutex::new([0; 6]);
static FULL: AtomicBool = AtomicBool::new(false);

pub fn update(value: serde_json::Value) {
    if let Ok(rect) = serde_json::from_value::<[i32; 6]>(value) {
        *CAPTION.lock().unwrap() = rect;
    }
}

pub fn fullscreen(full: bool) {
    FULL.store(full, Ordering::Relaxed);
}

pub fn install(w: &tauri::WebviewWindow) -> tauri::Result<()> {
    let hwnd = w.hwnd()?.0;
    // The WebView has its own child windows. Let the OS hit-test the parent
    // over the title and maximize button, leaving web content and resize grips alone.
    unsafe {
        SetWindowSubclass(hwnd, Some(hit), 1, hwnd as usize);
        EnumChildWindows(hwnd, Some(child), hwnd as isize);
    }
    Ok(())
}

unsafe extern "system" fn child(hwnd: HWND, parent: LPARAM) -> i32 {
    SetWindowSubclass(hwnd, Some(hit), 1, parent as usize);
    1
}

unsafe extern "system" fn hit(
    hwnd: HWND,
    msg: u32,
    wp: WPARAM,
    lp: LPARAM,
    _id: usize,
    parent: usize,
) -> LRESULT {
    if !FULL.load(Ordering::Relaxed) {
        if msg == WM_NCHITTEST {
            let mut p = POINT {
                x: lp as i16 as i32,
                y: (lp >> 16) as i16 as i32,
            };
            ScreenToClient(parent as HWND, &mut p);
            let [l, t, r, b, drag_start, drag_end] = *CAPTION.lock().unwrap();
            if p.y >= t + 4
                && p.y < b
                && ((p.x >= l && p.x < r) || (p.x >= drag_start && p.x < drag_end))
            {
                return if hwnd as usize == parent {
                    if p.x < drag_end {
                        HTCAPTION as isize
                    } else {
                        HTMAXBUTTON as isize
                    }
                } else {
                    HTTRANSPARENT as isize
                };
            }
        }
        if msg == WM_NCLBUTTONDOWN && wp == HTMAXBUTTON as usize {
            let cmd = if IsZoomed(hwnd) != 0 {
                SC_RESTORE
            } else {
                SC_MAXIMIZE
            };
            PostMessageW(hwnd, WM_SYSCOMMAND, cmd as usize, 0);
            return 0;
        }
    }
    DefSubclassProc(hwnd, msg, wp, lp)
}

pub fn menu(w: &tauri::WebviewWindow) -> tauri::Result<()> {
    let handle = w.hwnd()?.0 as usize;
    w.run_on_main_thread(move || unsafe {
        let hwnd = handle as HWND;
        let mut point = POINT::default();
        GetCursorPos(&mut point);
        let menu = GetSystemMenu(hwnd, 0);
        let cmd = TrackPopupMenu(
            menu,
            TPM_RETURNCMD | TPM_RIGHTBUTTON,
            point.x,
            point.y,
            0,
            hwnd,
            std::ptr::null(),
        );
        if cmd != 0 {
            PostMessageW(hwnd, WM_SYSCOMMAND, cmd as usize, 0);
        }
    })
}
