use std::fs;
use std::path::Path;
use std::process::Command;
use serde_json::Value;
use crate::models::MediaMetadata;
use crate::system::find_executable;

pub fn inspect_media(path_str: &str) -> Result<MediaMetadata, String> {
    let p = Path::new(path_str);
    let exists = p.exists() && p.is_file();
    if !exists {
        return Err(format!("Media file not found or inaccessible at: {}", path_str));
    }

    let file_name = p
        .file_name()
        .map(|f| f.to_string_lossy().to_string())
        .unwrap_or_else(|| "unknown.mp4".to_string());

    let fs_meta = fs::metadata(p).map_err(|e| format!("Could not read file metadata: {}", e))?;
    let size_bytes = fs_meta.len();

    let ffprobe = find_executable("ffprobe")
        .ok_or_else(|| "ffprobe was not found on your system. Please ensure FFmpeg is installed.".to_string())?;

    let output = Command::new(&ffprobe)
        .args([
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            path_str,
        ])
        .output()
        .map_err(|e| format!("Failed to run ffprobe: {}", e))?;

    if !output.status.success() {
        let err = String::from_utf8_lossy(&output.stderr);
        return Err(format!("ffprobe exited with an error: {}", err));
    }

    let json_val: Value = serde_json::from_slice(&output.stdout)
        .map_err(|e| format!("Failed to parse ffprobe JSON output: {}", e))?;

    let format_obj = json_val.get("format");
    let streams = json_val.get("streams").and_then(|s| s.as_array());

    let duration_seconds = format_obj
        .and_then(|f| f.get("duration"))
        .and_then(|d| d.as_str())
        .and_then(|d| d.parse::<f64>().ok())
        .unwrap_or(0.0);

    let format_name = format_obj
        .and_then(|f| f.get("format_name"))
        .and_then(|fn_val| fn_val.as_str())
        .unwrap_or("unknown")
        .to_string();

    let bit_rate = format_obj
        .and_then(|f| f.get("bit_rate"))
        .and_then(|b| b.as_str())
        .and_then(|b| b.parse::<u64>().ok())
        .unwrap_or(0);

    let mut width: u32 = 0;
    let mut height: u32 = 0;
    let mut video_codec = "unknown".to_string();
    let mut audio_codec = "none".to_string();
    let mut fps: f64 = 30.0;

    if let Some(stream_list) = streams {
        for s in stream_list {
            let codec_type = s.get("codec_type").and_then(|c| c.as_str()).unwrap_or("");
            if codec_type == "video" && video_codec == "unknown" && s.pointer("/disposition/attached_pic").and_then(Value::as_i64) != Some(1) {
                if let Some(w) = s.get("width").and_then(|w| w.as_u64()) {
                    width = w as u32;
                }
                if let Some(h) = s.get("height").and_then(|h| h.as_u64()) {
                    height = h as u32;
                }
                let rotation = s.get("side_data_list").and_then(Value::as_array)
                    .and_then(|entries| entries.iter().find_map(|entry| entry.get("rotation").and_then(Value::as_i64)))
                    .or_else(|| s.pointer("/tags/rotate").and_then(Value::as_str).and_then(|angle| angle.parse().ok()));
                if matches!(rotation.map(|angle| angle.rem_euclid(360)), Some(90 | 270)) {
                    std::mem::swap(&mut width, &mut height);
                }
                if let Some(vc) = s.get("codec_name").and_then(|c| c.as_str()) {
                    video_codec = vc.to_string();
                }
                if let Some(r_fps) = s.get("r_frame_rate").and_then(|r| r.as_str()) {
                    if let Some((num, den)) = r_fps.split_once('/') {
                        if let (Ok(n), Ok(d)) = (num.parse::<f64>(), den.parse::<f64>()) {
                            if d > 0.0 {
                                fps = (n / d * 100.0).round() / 100.0;
                            }
                        }
                    }
                }
            } else if codec_type == "audio" && audio_codec == "none" {
                if let Some(ac) = s.get("codec_name").and_then(|c| c.as_str()) {
                    audio_codec = ac.to_string();
                }
            }
        }
    }

    if width == 0 || height == 0 {
        return Err("This file has no readable video track.".into());
    }
    if !duration_seconds.is_finite() || duration_seconds <= 0.0 {
        return Err("The recording has no readable duration. Finish saving the video before importing it.".into());
    }

    Ok(MediaMetadata {
        path: path_str.to_string(),
        file_name,
        size_bytes,
        duration_seconds,
        width,
        height,
        format_name,
        video_codec,
        audio_codec,
        fps,
        bit_rate,
        exists: true,
    })
}
