//! Only native UI commands can change the browser preference. Use the same
//! isolated, standard-library launcher that handles YouTube consent.
use serde_json::Value;
use std::path::PathBuf;
use std::process::Command;
use crate::system;

fn launcher() -> Result<(PathBuf, PathBuf), String> {
    if let Some(engine) = system::bundled_engine() {
        return Ok((
            engine.join("python/bin/python3.12"),
            engine.join("ai-sidecar/creator_browser.py"),
        ));
    }
    let support = system::get_home_dir().join("Library/Application Support/ClipForge");
    let script = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../ai-sidecar/creator_browser.py");
    let python = support.join("ai-sidecar/.venv/bin/python3");
    if cfg!(debug_assertions) && script.is_file() && python.is_file() {
        return Ok((python, script));
    }
    Err("Creator browser support is missing. Reinstall ClipForge.".into())
}

async fn run(args: Vec<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let (python, script) = launcher()?;
        let output = Command::new(python)
            .args(["-I", "-B", "-S"])
            .arg(script)
            .args(args)
            .output()
            .map_err(|_| "Could not start the creator browser helper.".to_string())?;
        if !output.status.success() {
            let message = String::from_utf8_lossy(&output.stderr);
            if output.status.code() == Some(1) && message.lines().count() == 1 {
                return Err(message.trim().to_string());
            }
            return Err("Check your creator browser in Settings and try again.".to_string());
        }
        serde_json::from_slice(&output.stdout).map_err(|_| "Could not read the creator browser choice.".into())
    })
    .await
    .map_err(|error| error.to_string())?
}

#[tauri::command]
pub async fn creator_browser_options() -> Result<Value, String> {
    run(vec!["choices".into()]).await
}

#[tauri::command]
pub async fn select_creator_browser(folder: String, alias: Option<String>) -> Result<Value, String> {
    match alias {
        Some(label) => run(vec!["label".into(), folder, label]).await,
        None => run(vec!["select".into(), folder]).await,
    }
}

fn open_args(provider: String, expected: Option<String>) -> Result<Vec<String>, String> {
    match provider.as_str() {
        "youtube" | "youtube-upload" | "instagram" | "tiktok" | "twitch" => {}
        _ => return Err("Unsupported platform".into()),
    }
    let mut args = vec!["open".into(), provider];
    args.extend(expected);
    Ok(args)
}

#[tauri::command]
pub async fn open_platform(provider: String, expected: Option<String>) -> Result<Value, String> {
    run(open_args(provider, expected)?).await
}

#[test]
fn creator_links_are_limited_to_supported_dashboards() {
    for provider in ["youtube", "twitch", "instagram", "tiktok", "youtube-upload"] {
        let args = open_args(provider.into(), Some("Profile 1".into())).unwrap();
        assert_eq!(args, ["open", provider, "Profile 1"]);
    }
    for address in ["file:///other", "https://example.org", "--args", "select"] {
        assert!(open_args(address.into(), None).is_err());
    }
}

#[test]
fn installed_helper_exposes_a_browser_choice() {
    let (python, script) = launcher().unwrap();
    let home = std::env::temp_dir().join(format!("clipforge-browser-test-{}", std::process::id()));
    std::fs::create_dir(&home).unwrap();
    let choices = || {
        let result = Command::new(&python)
            .env("HOME", &home)
            .args(["-I", "-B", "-S"])
            .arg(&script)
            .arg("choices")
            .output()
            .unwrap();
        assert!(result.status.success());
        serde_json::from_slice::<Value>(&result.stdout).unwrap()
    };
    let first_run = choices();
    let config = home.join("Library/Application Support/ClipForge");
    std::fs::create_dir_all(&config).unwrap();
    std::fs::write(config.join("safari-work.json"), r#"["Personal","Studio","Interviews"]"#).unwrap();
    let work = choices();
    std::fs::remove_dir_all(home).unwrap();
    assert_eq!(first_run["choices"][0]["id"], "system");
    assert_eq!(work["choices"].as_array().unwrap().len(), 2);
    assert_eq!(work["choices"][0]["id"], "Safari:Studio");
    assert_eq!(work["choices"][1]["id"], "Safari:Interviews");
}
