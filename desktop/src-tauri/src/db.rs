use std::fs;
use std::path::PathBuf;
use std::io::Write;
use std::process::{Command, Stdio};
use serde_json::Value;
use crate::system::resolve_path;

pub fn get_db_path() -> PathBuf {
    let db_dir = resolve_path("~/Movies/ClipForge");
    let _ = fs::create_dir_all(&db_dir);
    db_dir.join("clipforge.db")
}

pub fn execute_sql(sql: &str) -> Result<(), String> {
    let db_path = get_db_path();
    let mut child = Command::new("/usr/bin/sqlite3")
        .args(["-batch", "-bail", "-cmd", ".timeout 5000"])
        .arg(&db_path)
        .stdin(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Could not start SQLite: {e}"))?;
    let write_result = child.stdin.take().ok_or("SQLite input unavailable")?.write_all(sql.as_bytes());
    let output = child.wait_with_output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(format!("SQLite could not save the workspace: {}", String::from_utf8_lossy(&output.stderr)));
    }
    write_result.map_err(|e| e.to_string())?;
    Ok(())
}

pub fn query_json(sql: &str) -> Result<Value, String> {
    let db_path = get_db_path();
    let output = Command::new("/usr/bin/sqlite3")
        .args(["-json", "-cmd", ".timeout 5000"])
        .arg(&db_path)
        .arg(sql)
        .output()
        .map_err(|e| format!("Failed to query sqlite3: {}", e))?;

    if !output.status.success() {
        let err = String::from_utf8_lossy(&output.stderr);
        return Err(format!("sqlite3 query error: {}", err));
    }

    let stdout_str = String::from_utf8_lossy(&output.stdout).trim().to_string();
    if stdout_str.is_empty() {
        return Ok(Value::Array(Vec::new()));
    }

    serde_json::from_str(&stdout_str)
        .map_err(|e| format!("Failed to parse sqlite3 JSON: {} (raw: {})", e, stdout_str))
}

pub fn init_database() -> Result<(), String> {
    let migrations = r#"
    CREATE TABLE IF NOT EXISTS streamers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        folder_name TEXT NOT NULL,
        storage_root TEXT NOT NULL,
        notes TEXT,
        facecam_x REAL,
        facecam_y REAL,
        facecam_w REAL,
        facecam_h REAL,
        gameplay_x REAL,
        gameplay_y REAL,
        gameplay_w REAL,
        gameplay_h REAL,
        gameplay_mode TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS sources (
        id TEXT PRIMARY KEY,
        raw_url TEXT NOT NULL,
        canonical_url TEXT NOT NULL,
        platform TEXT NOT NULL,
        video_id TEXT NOT NULL,
        label TEXT NOT NULL,
        analysis_mode TEXT NOT NULL DEFAULT 'best-moments',
        streamer_id TEXT,
        status TEXT NOT NULL,
        file_path TEXT,
        file_name TEXT,
        size_bytes INTEGER,
        duration_seconds REAL,
        width INTEGER,
        height INTEGER,
        video_codec TEXT,
        audio_codec TEXT,
        fps REAL,
        bit_rate INTEGER,
        preview_frame TEXT,
        added_at TEXT NOT NULL,
        FOREIGN KEY(streamer_id) REFERENCES streamers(id)
    );

    CREATE TABLE IF NOT EXISTS candidates (
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        job_id TEXT,
        title TEXT NOT NULL,
        in_seconds REAL NOT NULL,
        out_seconds REAL NOT NULL,
        peak_seconds REAL,
        score REAL NOT NULL,
        priority TEXT NOT NULL,
        status TEXT NOT NULL,
        voice_score REAL,
        facial_score REAL,
        gameplay_score REAL,
        chat_score REAL,
        evidence_coverage REAL,
        note TEXT,
        preview_frame TEXT,
        output_path TEXT,
        clean_output_path TEXT,
        package_dir TEXT,
        fcpxml_path TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(source_id) REFERENCES sources(id)
    );

    CREATE TABLE IF NOT EXISTS transcriptions (
        source_id TEXT PRIMARY KEY,
        full_text TEXT NOT NULL,
        words_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    "#;

    execute_sql(migrations)?;
    ensure_column("sources", "analysis_mode", "TEXT NOT NULL DEFAULT 'best-moments'")?;
    ensure_column("sources", "region_profile", "TEXT")?;
    ensure_column("sources", "archive", "TEXT")
}

fn ensure_column(table: &str, column: &str, definition: &str) -> Result<(), String> {
    let columns = query_json(&format!("PRAGMA table_info({});", table))?;
    let exists = columns.as_array().is_some_and(|rows| {
        rows.iter().any(|row| row.get("name").and_then(|name| name.as_str()) == Some(column))
    });
    if exists {
        Ok(())
    } else {
        execute_sql(&format!("ALTER TABLE {} ADD COLUMN {} {};", table, column, definition))
    }
}

fn esc(s: &str) -> String {
    s.replace('\'', "''")
}

pub fn load_workspace_json() -> Result<Value, String> {
    init_database()?;
    let streamers = query_json("SELECT * FROM streamers ORDER BY created_at ASC;")?;
    let sources = query_json("SELECT * FROM sources ORDER BY added_at ASC;")?;
    let candidates = query_json("SELECT * FROM candidates ORDER BY in_seconds ASC;")?;
    let root_rows = query_json("SELECT value FROM app_settings WHERE key = 'storage_root' LIMIT 1;")?;
    let storage_root = root_rows.as_array().and_then(|rows| rows.first()).and_then(|row| row.get("value")).cloned().unwrap_or(Value::Null);
    let settings_rows = query_json("SELECT value FROM app_settings WHERE key = 'detection_settings' LIMIT 1;")?;
    let settings = settings_rows
        .as_array()
        .and_then(|rows| rows.first())
        .and_then(|row| row.get("value"))
        .and_then(|value| value.as_str())
        .and_then(|value| serde_json::from_str::<Value>(value).ok())
        .unwrap_or(Value::Null);

    Ok(serde_json::json!({
        "streamers": streamers,
        "sources": sources,
        "candidates": candidates,
        "storage_root": storage_root,
        "settings": settings
    }))
}

pub fn save_detection_settings(settings: &Value) -> Result<(), String> {
    let serialized = serde_json::to_string(settings)
        .map_err(|e| format!("Failed to serialize detection settings: {}", e))?;
    let sql = format!(
        "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('detection_settings', '{}');",
        esc(&serialized)
    );
    execute_sql(&sql)
}

pub fn delete_source(source_id: &str) -> Result<(), String> {
    let source_id = esc(source_id);
    execute_sql(&format!("BEGIN IMMEDIATE;
        DELETE FROM candidates WHERE source_id = '{source_id}';
        DELETE FROM transcriptions WHERE source_id = '{source_id}';
        DELETE FROM sources WHERE id = '{source_id}';
        COMMIT;"))
}

pub fn save_streamer(profile: &Value) -> Result<(), String> {
    let id = esc(profile.get("id").and_then(|v| v.as_str()).unwrap_or(""));
    let name = esc(profile.get("name").and_then(|v| v.as_str()).unwrap_or(""));
    let folder_name = esc(profile.get("folderName").and_then(|v| v.as_str()).unwrap_or(""));
    let storage_root = esc(profile.get("storageRoot").and_then(|v| v.as_str()).unwrap_or(""));
    let notes = esc(profile.get("notes").and_then(|v| v.as_str()).unwrap_or(""));

    let facecam_x = profile.get("regionProfile").and_then(|r| r.get("facecam")).and_then(|f| f.get("x")).and_then(|v| v.as_f64()).unwrap_or(0.67);
    let facecam_y = profile.get("regionProfile").and_then(|r| r.get("facecam")).and_then(|f| f.get("y")).and_then(|v| v.as_f64()).unwrap_or(0.04);
    let facecam_w = profile.get("regionProfile").and_then(|r| r.get("facecam")).and_then(|f| f.get("width")).and_then(|v| v.as_f64()).unwrap_or(0.29);
    let facecam_h = profile.get("regionProfile").and_then(|r| r.get("facecam")).and_then(|f| f.get("height")).and_then(|v| v.as_f64()).unwrap_or(0.28);

    let gameplay_x = profile.get("regionProfile").and_then(|r| r.get("gameplay")).and_then(|f| f.get("x")).and_then(|v| v.as_f64()).unwrap_or(0.04);
    let gameplay_y = profile.get("regionProfile").and_then(|r| r.get("gameplay")).and_then(|f| f.get("y")).and_then(|v| v.as_f64()).unwrap_or(0.36);
    let gameplay_w = profile.get("regionProfile").and_then(|r| r.get("gameplay")).and_then(|f| f.get("width")).and_then(|v| v.as_f64()).unwrap_or(0.92);
    let gameplay_h = profile.get("regionProfile").and_then(|r| r.get("gameplay")).and_then(|f| f.get("height")).and_then(|v| v.as_f64()).unwrap_or(0.58);
    let gameplay_mode = esc(profile.get("regionProfile").and_then(|r| r.get("gameplayMode")).and_then(|v| v.as_str()).unwrap_or("cover"));
    let created_at = esc(profile.get("createdAt").and_then(|v| v.as_str()).unwrap_or(""));

    let sql = format!(
        "INSERT OR REPLACE INTO streamers (id, name, folder_name, storage_root, notes, facecam_x, facecam_y, facecam_w, facecam_h, gameplay_x, gameplay_y, gameplay_w, gameplay_h, gameplay_mode, created_at) VALUES ('{id}', '{name}', '{folder_name}', '{storage_root}', '{notes}', {facecam_x}, {facecam_y}, {facecam_w}, {facecam_h}, {gameplay_x}, {gameplay_y}, {gameplay_w}, {gameplay_h}, '{gameplay_mode}', '{created_at}');"
    );
    execute_sql(&sql)
}

pub fn save_source(source: &Value) -> Result<(), String> {
    let id = esc(source.get("id").and_then(|v| v.as_str()).unwrap_or(""));
    let raw_url = esc(source.get("rawUrl").and_then(|v| v.as_str()).unwrap_or(""));
    let canonical_url = esc(source.get("canonicalUrl").and_then(|v| v.as_str()).unwrap_or(""));
    let platform = esc(source.get("platform").and_then(|v| v.as_str()).unwrap_or(""));
    let video_id = esc(source.get("videoId").and_then(|v| v.as_str()).unwrap_or(""));
    let label = esc(source.get("label").and_then(|v| v.as_str()).unwrap_or(""));
    let analysis_mode = esc(source.get("analysisMode").and_then(|v| v.as_str()).unwrap_or("best-moments"));
    let streamer_id = match source.get("streamerId").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let status = esc(source.get("status").and_then(|v| v.as_str()).unwrap_or("media-required"));

    let archive = source.get("archive").filter(|r| r.is_object())
        .map(|r| format!("'{}'", esc(&r.to_string()))).unwrap_or_else(|| "NULL".into());
    let region_profile = source.get("regionProfile").filter(|r| r.is_object())
        .map(|r| format!("'{}'", esc(&r.to_string()))).unwrap_or_else(|| "NULL".into());
    let media = source.get("media");
    let file_path = match media.and_then(|m| m.get("filePath")).and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let file_name = match media.and_then(|m| m.get("fileName")).and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let size_bytes = media.and_then(|m| m.get("sizeBytes")).and_then(|v| v.as_i64()).unwrap_or(0);
    let duration_seconds = media.and_then(|m| m.get("durationSeconds")).and_then(|v| v.as_f64()).unwrap_or(0.0);
    let width = media.and_then(|m| m.get("width")).and_then(|v| v.as_i64()).unwrap_or(0);
    let height = media.and_then(|m| m.get("height")).and_then(|v| v.as_i64()).unwrap_or(0);
    let video_codec = match media.and_then(|m| m.get("videoCodec")).and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let audio_codec = match media.and_then(|m| m.get("audioCodec")).and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let fps = media.and_then(|m| m.get("fps")).and_then(|v| v.as_f64()).unwrap_or(0.0);
    let bit_rate = media.and_then(|m| m.get("bitRate")).and_then(|v| v.as_i64()).unwrap_or(0);
    // Cap preview_frame at 200KB to stay well within sqlite3 CLI ARG_MAX limits.
    let preview_frame = match media.and_then(|m| m.get("previewFrame")).and_then(|v| v.as_str()) {
        Some(s) if s.len() <= 204_800 => format!("'{}'", esc(s)),
        Some(_) => "NULL".to_string(),
        None => "NULL".to_string(),
    };
    let added_at = esc(source.get("addedAt").and_then(|v| v.as_str()).unwrap_or(""));

    let sql = format!(
        "INSERT OR REPLACE INTO sources (id, raw_url, canonical_url, platform, video_id, label, analysis_mode, streamer_id, status, file_path, file_name, size_bytes, duration_seconds, width, height, video_codec, audio_codec, fps, bit_rate, preview_frame, region_profile, archive, added_at) VALUES ('{id}', '{raw_url}', '{canonical_url}', '{platform}', '{video_id}', '{label}', '{analysis_mode}', {streamer_id}, '{status}', {file_path}, {file_name}, {size_bytes}, {duration_seconds}, {width}, {height}, {video_codec}, {audio_codec}, {fps}, {bit_rate}, {preview_frame}, {region_profile}, {archive}, '{added_at}');"
    );
    execute_sql(&sql)
}

pub fn save_candidate(cand: &Value) -> Result<(), String> {
    let id = esc(cand.get("id").and_then(|v| v.as_str()).unwrap_or(""));
    let source_id = esc(cand.get("sourceId").and_then(|v| v.as_str()).unwrap_or(""));
    let job_id = match cand.get("jobId").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let title = esc(cand.get("title").and_then(|v| v.as_str()).unwrap_or(""));
    let in_seconds = cand.get("inSeconds").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let out_seconds = cand.get("outSeconds").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let peak_seconds = cand.get("peakSeconds").and_then(|v| v.as_f64()).unwrap_or(in_seconds);
    let score = cand.get("score").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let priority = esc(cand.get("priority").and_then(|v| v.as_str()).unwrap_or("Normal"));
    let status = esc(cand.get("status").and_then(|v| v.as_str()).unwrap_or("saved"));

    let signals = cand.get("signals");
    let voice_score = signals.and_then(|s| s.get("voiceIntensity")).and_then(|v| v.as_f64()).unwrap_or(0.0);
    let facial_score = match signals.and_then(|s| s.get("facialExpression")).and_then(|v| v.as_f64()) {
        Some(v) => format!("{v}"),
        None => "NULL".to_string(),
    };
    let gameplay_score = match signals.and_then(|s| s.get("gameplayEvent")).and_then(|v| v.as_f64()) {
        Some(v) => format!("{v}"),
        None => "NULL".to_string(),
    };
    let chat_score = match signals.and_then(|s| s.get("chatReaction")).and_then(|v| v.as_f64()) {
        Some(v) => format!("{v}"),
        None => "NULL".to_string(),
    };
    // Missing evidence must remain missing. A made-up default would make an
    // unevaluated candidate look more trustworthy after a restart.
    let evidence_coverage = signals.and_then(|s| s.get("evidenceCoverage")).and_then(|v| v.as_f64()).unwrap_or(0.0);

    let note = esc(cand.get("note").and_then(|v| v.as_str()).unwrap_or(""));
    // Cap preview_frame at 200KB to stay well within sqlite3 CLI ARG_MAX limits.
    // Frames can be re-extracted on demand via extract_video_frame if needed.
    let preview_frame = match cand.get("previewFrame").and_then(|v| v.as_str()) {
        Some(s) if s.len() <= 204_800 => format!("'{}'", esc(s)),
        Some(_) => "NULL".to_string(), // too large — skip; re-extract on demand
        None => "NULL".to_string(),
    };
    let output_path = match cand.get("outputPath").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let clean_output_path = match cand.get("cleanOutputPath").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let package_dir = match cand.get("packageDir").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let fcpxml_path = match cand.get("fcpxmlPath").and_then(|v| v.as_str()) {
        Some(s) => format!("'{}'", esc(s)),
        None => "NULL".to_string(),
    };
    let created_at = esc(cand.get("createdAt").and_then(|v| v.as_str()).unwrap_or(""));

    let sql = format!(
        "INSERT OR REPLACE INTO candidates (id, source_id, job_id, title, in_seconds, out_seconds, peak_seconds, score, priority, status, voice_score, facial_score, gameplay_score, chat_score, evidence_coverage, note, preview_frame, output_path, clean_output_path, package_dir, fcpxml_path, created_at) VALUES ('{id}', '{source_id}', {job_id}, '{title}', {in_seconds}, {out_seconds}, {peak_seconds}, {score}, '{priority}', '{status}', {voice_score}, {facial_score}, {gameplay_score}, {chat_score}, {evidence_coverage}, '{note}', {preview_frame}, {output_path}, {clean_output_path}, {package_dir}, {fcpxml_path}, '{created_at}');"
    );
    execute_sql(&sql)
}

pub fn update_candidate_status(candidate_id: &str, status: &str) -> Result<(), String> {
    let cand_id_esc = esc(candidate_id);
    let status_esc = esc(status);
    let sql = format!("UPDATE candidates SET status = '{status_esc}' WHERE id = '{cand_id_esc}';");
    execute_sql(&sql)
}

pub fn update_candidate_bounds(candidate_id: &str, in_seconds: f64, out_seconds: f64) -> Result<(), String> {
    let cand_id_esc = esc(candidate_id);
    let sql = format!("UPDATE candidates SET in_seconds = {in_seconds}, out_seconds = {out_seconds} WHERE id = '{cand_id_esc}';");
    execute_sql(&sql)
}

pub fn save_storage_root(path: &str) -> Result<(), String> {
    execute_sql(&format!("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('storage_root', '{}');", esc(path)))
}
