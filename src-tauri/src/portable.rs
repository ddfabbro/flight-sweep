#![cfg_attr(windows, windows_subsystem = "windows")]

#[cfg(windows)]
mod runtime;

// The Windows loader must be present before the WebView2 process starts.
#[cfg(windows)]
fn run() -> std::io::Result<i32> {
    let runtime = runtime::prepare()?;
    let mut shell = std::process::Command::new(runtime.path.join("FlightSweep.exe"));
    if std::env::args_os().any(|a| a == "--smoke-test") {
        shell.arg("--smoke-test");
    }
    let status = shell.status()?;
    drop(runtime);
    Ok(status.code().unwrap_or(1))
}

#[cfg(windows)]
fn main() {
    match run() {
        Ok(code) => std::process::exit(code),
        Err(err) => {
            let message = format!("FlightSweep could not start.\n\n{err}\0");
            if !std::env::args_os().any(|a| a == "--smoke-test") {
                unsafe {
                    windows_sys::Win32::UI::WindowsAndMessaging::MessageBoxW(
                        std::ptr::null_mut(),
                        message.encode_utf16().collect::<Vec<_>>().as_ptr(),
                        windows_sys::w!("FlightSweep"),
                        0x10,
                    );
                }
            }
            eprintln!("{message}");
            std::process::exit(1);
        }
    }
}

#[cfg(unix)]
fn main() {
    unreachable!("Unix bundles embed the runtime in the desktop binary")
}
