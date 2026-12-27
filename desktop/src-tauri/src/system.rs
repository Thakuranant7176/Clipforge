use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::sync::Mutex;
use crate::models::SystemStatus;

static MANAGED_SIDECAR: Mutex<Option<Child>> = Mutex::new(None);
pub static ACTIVE_PORT: Mutex<u16> = Mutex::new(8765);

fn clipforge_support_dir() -> PathBuf {
    get_home_dir().join("Library").join("Application Support").join("ClipForge")
}

pub(crate) fn bundled_engine() -> Option<PathBuf> {
    let path = std::env::current_exe().ok()?.parent()?.parent()?.join("Resources/Engine");
    (path.join("ai-sidecar/server.py").is_file() && path.join("python/bin/python3.12").is_file()).then_some(path)
}

pub fn find_executable(name: &str) -> Option<String> {
    let app_binary = bundled_engine().unwrap_or_else(clipforge_support_dir).join("runtime").join("bin").join(name);
    let candidates = [
        app_binary.to_string_lossy().to_string(),
        format!("/opt/homebrew/bin/{}", name),
        format!("/usr/local/bin/{}", name),
        format!("/usr/bin/{}", name),
    ];

    for candidate in &candidates {
        let p = Path::new(candidate);
        if p.exists() && p.is_file() {
            return Some(candidate.to_string());
        }
    }

    if let Ok(output) = Command::new("which").arg(name).output() {
        if output.status.success() {
            let path_str = String::from_utf8_lossy(&output.stdout).trim().to_string();
            if !path_str.is_empty() && Path::new(&path_str).exists() {
                return Some(path_str);
            }
        }
    }

    None
}

pub fn get_home_dir() -> PathBuf {
    if let Ok(home) = std::env::var("HOME") {
        PathBuf::from(home)
    } else {
        PathBuf::from("/Users").join(std::env::var("USER").unwrap_or_else(|_| "user".to_string()))
    }
}

pub fn resolve_path(path_str: &str) -> PathBuf {
    let trimmed = path_str.trim();
    if trimmed.starts_with("~/") || trimmed == "~" {
        let home = get_home_dir();
        if trimmed == "~" {
            home
        } else {
            home.join(&trimmed[2..])
        }
    } else {
        PathBuf::from(trimmed)
    }
}

fn is_port_available(port: u16) -> bool {
    TcpListener::bind(("127.0.0.1", port)).is_ok()
}

pub fn find_sidecar_port() -> u16 {
    let preferred = 8765;
    if is_port_available(preferred) {
        return preferred;
    }
    // Check if the service on 8765 is already ClipForge AI
    if is_clipforge_sidecar(preferred) {
        return preferred;
    }
    // Find next available port in 8766..8780
    for p in 8766..=8780 {
        if is_port_available(p) {
            return p;
        }
    }
    8765
}

fn find_sidecar_dir() -> Option<PathBuf> {
    if let Some(engine) = bundled_engine() { return Some(engine.join("ai-sidecar")); }
    if let Ok(configured) = std::env::var("CLIPFORGE_SIDECAR_DIR") {
        let path = resolve_path(&configured);
        if path.join("server.py").is_file() {
            return Some(path);
        }
    }

    let mut candidates = Vec::new();
    candidates.push(clipforge_support_dir().join("ai-sidecar"));
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.join("ai-sidecar"));
        candidates.push(cwd.join("..").join("ai-sidecar"));
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            // Development binaries live several levels below the repository;
            // installed bundles can have a different depth. Walk upward instead
            // of encoding either layout as a user-specific path.
            for ancestor in parent.ancestors() {
                candidates.push(ancestor.join("ai-sidecar"));
            }
        }
    }

    candidates.into_iter().find(|path| path.join("server.py").is_file())
}

pub fn ensure_ai_sidecar_running() -> (bool, u16, bool) {
    // Serialize startup so two dashboard mounts cannot launch competing ML processes.
    let mut managed = MANAGED_SIDECAR.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(child) = managed.as_mut() {
        if matches!(child.try_wait(), Ok(None)) {
            let port = *ACTIVE_PORT.lock().unwrap_or_else(|e| e.into_inner());
            return (check_sidecar_health(port), port, true);
        }
        *managed = None;
    }

    let port = {
        let mut p = ACTIVE_PORT.lock().unwrap();
        *p = find_sidecar_port();
        *p
    };

    // 1. Reuse a manually started ClipForge sidecar even while its model is loading.
    if is_clipforge_sidecar(port) {
        return (check_sidecar_health(port), port, false);
    }

    // 2. Locate the adjacent sidecar without assuming a specific user checkout path.
    let server_dir = match find_sidecar_dir() {
        Some(path) => path,
        None => return (false, port, false),
    };
    let support_dir = clipforge_support_dir();
    let engine = bundled_engine().unwrap_or_else(clipforge_support_dir);
    let python_candidates = [
        engine.join("python/bin/python3.12"),
        support_dir.join("ai-sidecar/.venv/bin/python3"),
        support_dir.join("ai-sidecar/.venv/bin/python"),
        support_dir.join("runtime/pythons/cpython-3.12-macos-aarch64-none/bin/python3.12"),
        server_dir.join(".venv/bin/python3"),
        server_dir.join(".venv/bin/python"),
        PathBuf::from("/opt/homebrew/bin/python3"),
    ];

    let mut py_bin = None;
    for cand in &python_candidates {
        if cand.exists() {
            py_bin = Some(cand.clone());
            break;
        }
    }

    let py_path = match py_bin {
        Some(p) => p,
        None => return (false, port, false),
    };

    // 3. Spawn child process
    let spawn_res = Command::new(&py_path)
        .args([
            "-m", "uvicorn",
            "server:app",
            "--host", "127.0.0.1",
            "--port", &port.to_string(),
        ])
        .env("CLIPFORGE_ENGINE", &engine)
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env("PYTHONNOUSERSITE", "1")
        .env_remove("PYTHONPATH")
        .env_remove("PYTHONHOME")
        .env("HF_HUB_DISABLE_XET", "1")
        .env("HF_HUB_DISABLE_TELEMETRY", "1")
        .env("HF_HUB_DOWNLOAD_TIMEOUT", "90")
        .env("HF_HUB_CACHE", support_dir.join("models/huggingface/hub"))
        .env("HF_HOME", support_dir.join("models/huggingface"))
        .env("HUGGINGFACE_HUB_CACHE", support_dir.join("models/huggingface/hub"))
        .env("PATH", {
            let runtime_bin = engine.join("runtime/bin").to_string_lossy().to_string();
            let inherited_path = std::env::var("PATH").unwrap_or_default();
            format!("{}:{}", runtime_bin, inherited_path)
        })
        .env("PYTHONUNBUFFERED", "1")
        .current_dir(&server_dir)
        .spawn();

    match spawn_res {
        Ok(child) => {
            *managed = Some(child);
            (false, port, true)
        }
        Err(_) => (false, port, false),
    }
}

pub fn stop_managed_sidecar() {
    let port = *ACTIVE_PORT.lock().unwrap_or_else(|e| e.into_inner());
    let _ = Command::new("curl").args(["-s", "-m", "65", "-X", "POST",
        &format!("http://127.0.0.1:{port}/system/prepare-shutdown")]).output();
    let mut guard = MANAGED_SIDECAR.lock().unwrap();
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

pub fn check_sidecar_health(port: u16) -> bool {
    match sidecar_status(port) {
        Some(status) => status == "ready",
        None => false,
    }
}

fn is_clipforge_sidecar(port: u16) -> bool {
    sidecar_status(port).is_some()
}

fn sidecar_status(port: u16) -> Option<String> {
    let url = format!("http://127.0.0.1:{}/health", port);
    if let Ok(output) = Command::new("curl")
        .args(["-s", "-m", "1", &url])
        .output()
    {
        if output.status.success() {
            if let Ok(body) = serde_json::from_slice::<serde_json::Value>(&output.stdout) {
                if body.get("service").and_then(|value| value.as_str()) == Some("clipforge-ai") {
                    return body.get("status").and_then(|value| value.as_str()).map(str::to_string);
                }
            }
        }
    }
    None
}

pub fn check_system() -> SystemStatus {
    let ffmpeg_path = find_executable("ffmpeg");
    let ffprobe_path = find_executable("ffprobe");

    let ffmpeg_available = ffmpeg_path.is_some();
    let ffprobe_available = ffprobe_path.is_some();

    let _ = std::fs::create_dir_all(resolve_path("~/Clips"));
    let storage_root = resolve_path("~/Clips")
        .to_string_lossy()
        .to_string();

    let (sidecar_healthy, sidecar_port, sidecar_managed) = ensure_ai_sidecar_running();
    let sqlite_path = crate::db::get_db_path().to_string_lossy().to_string();

    SystemStatus {
        ffmpeg_available,
        ffprobe_available,
        ffmpeg_path,
        ffprobe_path,
        storage_root,
        sidecar_healthy,
        sidecar_port,
        sidecar_managed,
        sqlite_path,
    }
}
