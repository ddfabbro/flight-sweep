//! The service chooses a free loopback port. Its stdin is the lifetime lease.
use std::{
    env,
    io::{self, BufRead, BufReader},
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex, OnceLock},
    time::Duration,
};

pub struct Service {
    child: Mutex<Child>,
    handshake: Mutex<mpsc::Receiver<String>>,
    credentials: OnceLock<Result<(String, String), String>>,
}

impl Service {
    pub fn start(root: &std::path::Path) -> io::Result<Self> {
        let mut path = root.join("service");
        path.push(format!("flightsweep-api{}", env::consts::EXE_SUFFIX));
        let mut cmd = Command::new(path);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }
        let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).spawn()?;
        let pipe = child.stdout.take().unwrap();
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            let mut line = String::new();
            if BufReader::new(pipe).read_line(&mut line).is_ok() {
                let _ = tx.send(line);
            }
        });
        Ok(Self {
            child: Mutex::new(child),
            handshake: Mutex::new(rx),
            credentials: OnceLock::new(),
        })
    }
    pub fn connect(&self) -> Result<(String, String), String> {
        // Reloading the webview keeps the same child and authenticated session.
        self.credentials
            .get_or_init(|| {
                let line = self
                    .handshake
                    .lock()
                    .unwrap()
                    .recv_timeout(Duration::from_secs(30))
                    .map_err(|_| "Service startup timeout")?;
                parse(&line).ok_or_else(|| "Invalid service handshake".into())
            })
            .clone()
    }
    pub fn stop(&self) {
        let mut child = self.child.lock().unwrap();
        drop(child.stdin.take());
        for _ in 0..40 {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn parse(line: &str) -> Option<(String, String)> {
    let (url, key) = line.trim().split_once(' ')?;
    let port = url
        .strip_prefix("http://127.0.0.1:")?
        .strip_suffix('/')?
        .parse::<u16>()
        .ok()?;
    (port > 0 && key.len() == 64 && key.bytes().all(|c| c.is_ascii_hexdigit()))
        .then(|| (format!("http://127.0.0.1:{port}"), key.to_owned()))
}

#[test]
fn only_accept_local_service() {
    let key = "a".repeat(64);
    assert!(parse(&format!("http://127.0.0.1:8123/ {key}\r\n")).is_some());
    assert!(parse(&format!("http://example.org:8123/ {key}")).is_none());
    assert!(parse("http://127.0.0.1:1234/ ").is_none());
}
