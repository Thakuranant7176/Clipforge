mod creator_browser;
pub mod db;
pub mod detector;
pub mod fcpxml;
pub mod frame;
pub mod metadata;
pub mod models;
pub mod render;
pub mod storage;
pub mod subtitles;
pub mod system;

use std::path::Path;
use std::process::Command;
use serde_json::Value;

use models::{
    CandidateResult, DetectionSettings, MediaMetadata, RenderClipRequest, RenderClipResponse,
    StreamerFolderInfo, SystemStatus,
};

#[tauri::command]
fn prepare_clip_archive(storage_root: String, creator: String, identity: String, started_at: String) -> Result<String, String> {
    storage::prepare_clip_archive(&storage_root, &creator, &identity, &started_at)
}

#[tauri::command]
fn db_save_storage_root(path: String) -> Result<(), String> { db::save_storage_root(&path) }

#[tauri::command]
fn greet(name: &str) -> String {
    format!("Hello, {}! You've been greeted from Rust!", name)
}

#[tauri::command]
async fn check_system_status() -> Result<SystemStatus, String> {
    tauri::async_runtime::spawn_blocking(system::check_system).await.map_err(|e| e.to_string())
}

#[tauri::command]
async fn inspect_media(file_path: String) -> Result<MediaMetadata, String> {
    tauri::async_runtime::spawn_blocking(move || metadata::inspect_media(&file_path)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
fn create_streamer_folders(
    storage_root: String,
    streamer_name: String,
) -> Result<StreamerFolderInfo, String> {
    storage::ensure_streamer_folders(&storage_root, &streamer_name)
}

#[tauri::command]
fn create_source_clip_folders(
    storage_root: String,
    source_label: String,
    source_id: String,
) -> Result<storage::SourceClipFolders, String> {
    storage::ensure_source_clip_folders(&storage_root, &source_label, &source_id)
}

#[tauri::command]
async fn extract_frame(video_path: String, timestamp: f64) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || frame::extract_frame_base64(&video_path, timestamp)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn preview_clip(video_path: String, in_seconds: f64, out_seconds: f64) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || frame::preview_clip(&video_path, in_seconds, out_seconds)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn analyze_video_reactions(
    video_path: String,
    source_id: String,
    duration_seconds: f64,
    settings: DetectionSettings,
    streamer_name: Option<String>,
    region_profile: Option<models::RegionProfile>,
    analysis_mode: Option<String>,
) -> Result<Vec<CandidateResult>, String> {
    // Determine the active sidecar port from system state
    let sidecar_port = *system::ACTIVE_PORT.lock().unwrap_or_else(|e| e.into_inner());

    // Use provided region profile, or fall back to default
    let profile = region_profile.unwrap_or_else(|| models::RegionProfile {
        facecam: models::NormalizedRegion { x: 0.67, y: 0.04, width: 0.29, height: 0.28 },
        gameplay: models::NormalizedRegion { x: 0.04, y: 0.36, width: 0.92, height: 0.58 },
        gameplay_mode: "cover".to_string(),
    });

    tauri::async_runtime::spawn_blocking(move || detector::analyze_media_reactions(
        &video_path,
        &source_id,
        duration_seconds,
        &profile,
        &settings,
        streamer_name.as_deref(),
        sidecar_port,
        analysis_mode.as_deref().unwrap_or("best-moments"),
    )).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn render_candidate_clip(request: RenderClipRequest) -> Result<RenderClipResponse, String> {
    let sidecar_port = *system::ACTIVE_PORT.lock().unwrap_or_else(|e| e.into_inner());
    tauri::async_runtime::spawn_blocking(move || render::render_vertical_clip(request, sidecar_port)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
fn verify_file_exists(file_path: String) -> bool {
    let p = Path::new(&file_path);
    p.exists() && p.is_file()
}

#[tauri::command]
fn open_in_finder(path: String) -> Result<(), String> {
    let path = match path.strip_prefix("~/") {
        Some(relative) => system::get_home_dir().join(relative),
        None => std::path::PathBuf::from(path),
    };
    let p = path.as_path();
    if !p.exists() {
        return Err(format!("Path does not exist: {}", path.display()));
    }

    #[cfg(target_os = "macos")]
    {
        let mut cmd = Command::new("open");
        if p.is_file() {
            cmd.arg("-R").arg(&path);
        } else {
            cmd.arg(&path);
        }

        cmd.spawn().map_err(|e| format!("Failed to open in Finder: {}", e))?;
        Ok(())
    }
    #[cfg(not(target_os = "macos"))]
    {
        Err("Unsupported operating system for Finder reveal.".to_string())
    }
}

#[tauri::command]
fn db_init() -> Result<(), String> {
    db::init_database()
}

#[tauri::command]
fn db_load_workspace() -> Result<Value, String> {
    db::load_workspace_json()
}

#[tauri::command]
fn db_save_source(source: Value) -> Result<(), String> {
    db::save_source(&source)
}

#[tauri::command]
fn db_save_streamer(profile: Value) -> Result<(), String> {
    db::save_streamer(&profile)
}

#[tauri::command]
fn db_save_candidate(candidate: Value) -> Result<(), String> {
    db::save_candidate(&candidate)
}

#[tauri::command]
fn db_save_detection_settings(settings: Value) -> Result<(), String> {
    db::save_detection_settings(&settings)
}

#[tauri::command]
fn db_delete_source(source_id: String) -> Result<(), String> {
    db::delete_source(&source_id)
}

#[tauri::command]
fn db_update_candidate_status(candidate_id: String, status: String) -> Result<(), String> {
    db::update_candidate_status(&candidate_id, &status)
}

#[tauri::command]
fn db_update_candidate_bounds(candidate_id: String, in_seconds: f64, out_seconds: f64) -> Result<(), String> {
    db::update_candidate_bounds(&candidate_id, in_seconds, out_seconds)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            greet,
            creator_browser::open_platform,
            creator_browser::creator_browser_options,
            creator_browser::select_creator_browser,
            prepare_clip_archive,
            db_save_storage_root,
            check_system_status,
            inspect_media,
            create_streamer_folders,
            create_source_clip_folders,
            extract_frame,
            preview_clip,
            analyze_video_reactions,
            render_candidate_clip,
            verify_file_exists,
            open_in_finder,
            db_init,
            db_load_workspace,
            db_save_source,
            db_save_streamer,
            db_save_candidate,
            db_save_detection_settings,
            db_delete_source,
            db_update_candidate_status,
            db_update_candidate_bounds,
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application");

    app.run(|_app_handle, event| {
        match event {
            tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. } => {
                system::stop_managed_sidecar();
            }
            _ => {}
        }
    });
}
