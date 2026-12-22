//! Private, content-addressed cache for the files shipped in this build.
use flate2::read::ZlibDecoder;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File},
    io::{self, Read, Write},
    path::{Component, Path, PathBuf},
};

// Relative path -> (length, SHA-256, permissions). Directories have no hash.
// Unix links use mode zero and store their relative target instead of a hash.
type Manifest = BTreeMap<String, (u64, String, u32)>;
const LEASE: &str = ".flightsweep-runtime";

pub struct Runtime {
    pub path: PathBuf,
    _lease: File,
}

#[cfg(feature = "bundled")]
pub fn prepare() -> io::Result<Runtime> {
    let root = if std::env::args_os().any(|arg| arg == "--smoke-test") {
        std::env::var_os("FLIGHTSWEEP_TEST_RUNTIME").map(PathBuf::from)
    } else {
        None
    };
    let root = root
        .or_else(|| dirs::cache_dir().map(|dir| dir.join("FlightSweep/runtime")))
        .ok_or_else(|| io::Error::other("No user cache directory"))?;
    install(
        &root,
        env!("SWEEP_VERSION"),
        include_bytes!(env!("SWEEP_MANIFEST")),
        include_bytes!(env!("SWEEP_PAYLOAD")),
    )
}

fn safe(name: &str) -> bool {
    !name.is_empty()
        && Path::new(name)
            .components()
            .all(|part| matches!(part, Component::Normal(_)))
}

fn regular_dir(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| m.is_dir() && !reparse(&m))
}

#[cfg(windows)]
fn reparse(m: &fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    m.file_attributes() & 0x400 != 0
}
#[cfg(unix)]
fn reparse(m: &fs::Metadata) -> bool {
    m.is_symlink()
}

fn valid(root: &Path, manifest: &Manifest) -> io::Result<bool> {
    // Walk real directories only. Unexpected DLLs or Python modules also invalidate a cache.
    if !regular_dir(root) {
        return Ok(false);
    }
    let mut dirs = vec![root.to_owned()];
    let mut seen = 0;
    let mut buf = [0u8; 32768];
    while let Some(dir) = dirs.pop() {
        for entry in fs::read_dir(dir)? {
            let path = entry?.path();
            let meta = fs::symlink_metadata(&path)?;
            let name = path
                .strip_prefix(root)
                .unwrap()
                .to_string_lossy()
                .replace('\\', "/");
            if name == LEASE && meta.is_file() && !reparse(&meta) {
                continue;
            }
            let Some((size, hash, mode)) = manifest.get(&name) else {
                return Ok(false);
            };
            seen += 1;
            if hash.is_empty() {
                if !regular_dir(&path) {
                    return Ok(false);
                }
                dirs.push(path);
            } else if *mode == 0 {
                if !meta.is_symlink() || fs::read_link(&path)? != Path::new(hash) {
                    return Ok(false);
                }
            } else {
                if !meta.is_file() || reparse(&meta) || meta.len() != *size {
                    return Ok(false);
                }
                #[cfg(unix)]
                {
                    use std::os::unix::fs::PermissionsExt;
                    if meta.permissions().mode() & 0o777 != *mode {
                        return Ok(false);
                    }
                }
                let mut file = File::open(&path)?;
                let mut digest = Sha256::new();
                loop {
                    let n = file.read(&mut buf)?;
                    if n == 0 {
                        break;
                    }
                    digest.update(&buf[..n]);
                }
                if hex::encode(digest.finalize()) != *hash {
                    return Ok(false);
                }
            }
        }
    }
    Ok(seen == manifest.len() && root.join(LEASE).is_file())
}

fn unpack(root: &Path, manifest: &Manifest, payload: &[u8]) -> io::Result<()> {
    let mut stream = ZlibDecoder::new(payload);
    for (name, (size, hash, mode)) in manifest {
        let path = root.join(name);
        if hash.is_empty() {
            fs::create_dir(path)?;
        } else if *mode == 0 {
            #[cfg(unix)]
            std::os::unix::fs::symlink(hash, path)?;
            #[cfg(windows)]
            return Err(io::Error::other("Unexpected link in Windows runtime"));
        } else {
            let mut file = File::create_new(path)?;
            if io::copy(&mut stream.by_ref().take(*size), &mut file)? != *size {
                return Err(io::Error::other("Truncated runtime"));
            }
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                file.set_permissions(fs::Permissions::from_mode(*mode))?;
            }
        }
    }
    if stream.read(&mut [0])? != 0 {
        return Err(io::Error::other("Invalid runtime size"));
    }
    File::create_new(root.join(LEASE))?.write_all(b"FlightSweep 1")?;
    if !valid(root, manifest)? {
        return Err(io::Error::other("Runtime verification failed"));
    }
    Ok(())
}

fn managed(name: &str) -> bool {
    let Some((version, hash)) = name.split_once('-') else {
        return false;
    };
    version.split('.').count() == 3
        && version.split('.').all(|v| v.parse::<u32>().is_ok())
        && hash.len() == 64
        && hash.bytes().all(|c| c.is_ascii_hexdigit())
}

fn remove_idle(path: &Path) -> io::Result<()> {
    if !regular_dir(path) {
        return Err(io::Error::other("Unsafe cache directory"));
    }
    let marker = path.join(LEASE);
    if marker.try_exists()? {
        if !fs::symlink_metadata(&marker)?.is_file() {
            return Err(io::Error::other("Invalid cache marker"));
        }
        let lease = File::open(marker)?;
        lease
            .try_lock()
            .map_err(|_| io::Error::other("Close FlightSweep before repairing its runtime"))?;
    }
    // Only called with the global lock held. No other launcher can acquire a lease here.
    fs::remove_dir_all(path)
}

fn install(root: &Path, version: &str, json: &[u8], payload: &[u8]) -> io::Result<Runtime> {
    let manifest: Manifest = serde_json::from_slice(json)?;
    let key = format!("{version}-{}", hex::encode(Sha256::digest(json)));
    if !managed(&key) || manifest.keys().any(|s| !safe(s)) {
        return Err(io::Error::other("Invalid runtime manifest"));
    }
    let mut builder = fs::DirBuilder::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        builder.mode(0o700);
    }
    builder.recursive(true).create(root)?;
    if !regular_dir(root) {
        return Err(io::Error::other("Invalid runtime root"));
    }
    let guard = File::options()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(root.join(".lock"))?;
    guard.lock()?;
    let path = root.join(&key);
    if !valid(&path, &manifest).unwrap_or(false) {
        let staging = tempfile::Builder::new()
            .prefix(".extract-")
            .tempdir_in(root)?;
        unpack(staging.path(), &manifest, payload)?;
        if path.try_exists()? {
            remove_idle(&path)?;
        }
        fs::rename(staging.path(), &path)?;
    }
    let lease = File::open(path.join(LEASE))?;
    lease.lock_shared()?;
    for item in fs::read_dir(root)?.flatten() {
        let other = item.path();
        if other != path
            && managed(&item.file_name().to_string_lossy())
            && regular_dir(&other)
            && other.join(LEASE).is_file()
        {
            let _ = remove_idle(&other);
        }
    }
    Ok(Runtime {
        path,
        _lease: lease,
    })
}
#[cfg(test)]
mod tests {
    use super::*;
    use flate2::{write::ZlibEncoder, Compression};

    #[test]
    fn install_reuse_repair_and_prune() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let mut zip = ZlibEncoder::new(Vec::new(), Compression::default());
        zip.write_all(b"ok").unwrap();
        let data = zip.finish().unwrap();
        let manifest = serde_json::to_vec(&serde_json::json!({
            "service":[0,"",0],
            "service/app":[2,hex::encode(Sha256::digest(b"ok")),493]
        }))
        .unwrap();
        let setup = |version, payload: &[u8]| install(root, version, &manifest, payload);
        let v1 = setup("0.1.0", &data).unwrap();
        let old = v1.path.clone();
        assert_eq!(setup("0.1.0", &[]).unwrap().path, old);
        let v2 = setup("0.1.1", &data).unwrap();
        assert!(old.exists());
        drop(v1);
        let path = v2.path.clone();
        drop(v2);
        let exe = path.join("service/app");
        fs::write(&exe, "no").unwrap();
        assert!(setup("0.1.1", &[]).is_err());
        assert!(path.exists());
        fs::create_dir(root.join("personal")).unwrap();
        setup("0.1.1", &data).unwrap();
        assert_eq!(fs::read(&exe).unwrap(), b"ok");
        assert!(!old.exists());
        assert!(root.join("personal").exists());
        fs::write(path.join("unlisted.dll"), "unwanted").unwrap();
        setup("0.1.1", &data).unwrap();
        assert!(!path.join("unlisted.dll").exists());
        assert!(!safe("../escape"));
    }
}
