use std::process::Command;
use crate::system::find_executable;

const B64_CHARS: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

pub fn base64_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity((data.len() + 2) / 3 * 4);
    let chunks = data.chunks_exact(3);
    let remainder = chunks.remainder();

    for chunk in chunks {
        let b = ((chunk[0] as u32) << 16) | ((chunk[1] as u32) << 8) | (chunk[2] as u32);
        out.push(B64_CHARS[((b >> 18) & 63) as usize] as char);
        out.push(B64_CHARS[((b >> 12) & 63) as usize] as char);
        out.push(B64_CHARS[((b >> 6) & 63) as usize] as char);
        out.push(B64_CHARS[(b & 63) as usize] as char);
    }

    match remainder.len() {
        1 => {
            let b = (remainder[0] as u32) << 16;
            out.push(B64_CHARS[((b >> 18) & 63) as usize] as char);
            out.push(B64_CHARS[((b >> 12) & 63) as usize] as char);
            out.push('=');
            out.push('=');
        }
        2 => {
            let b = ((remainder[0] as u32) << 16) | ((remainder[1] as u32) << 8);
            out.push(B64_CHARS[((b >> 18) & 63) as usize] as char);
            out.push(B64_CHARS[((b >> 12) & 63) as usize] as char);
            out.push(B64_CHARS[((b >> 6) & 63) as usize] as char);
            out.push('=');
        }
        _ => {}
    }

    out
}

pub fn extract_frame_base64(video_path: &str, timestamp: f64) -> Result<String, String> {
    let ffmpeg = find_executable("ffmpeg")
        .ok_or_else(|| "FFmpeg is not installed or available in PATH.".to_string())?;

    let time_str = format!("{:.3}", timestamp.max(0.0));

    let output = Command::new(&ffmpeg)
        .args([
            "-ss", &time_str,
            "-i", video_path,
            "-vframes", "1",
            "-vf", "scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-q:v", "4",
            "-f", "image2pipe",
            "-vcodec", "mjpeg",
            "-",
        ])
        .output()
        .map_err(|e| format!("Failed to run ffmpeg frame extraction: {}", e))?;

    if !output.status.success() || output.stdout.is_empty() {
        let err = String::from_utf8_lossy(&output.stderr);
        return Err(format!("FFmpeg failed to extract frame: {}", err));
    }

    let b64 = base64_encode(&output.stdout);
    Ok(format!("data:image/jpeg;base64,{}", b64))
}

pub fn extract_frame_to_file(video_path: &str, timestamp: f64, output_path: &str) -> Result<(), String> {
    let ffmpeg = find_executable("ffmpeg")
        .ok_or_else(|| "FFmpeg is not installed or available in PATH.".to_string())?;

    let time_str = format!("{:.3}", timestamp.max(0.0));

    let status = Command::new(&ffmpeg)
        .args([
            "-y",
            "-ss", &time_str,
            "-i", video_path,
            "-vframes", "1",
            "-q:v", "2",
            output_path,
        ])
        .status()
        .map_err(|e| format!("Failed to execute ffmpeg: {}", e))?;

    if !status.success() {
        return Err(format!("FFmpeg frame extraction exited with status: {}", status));
    }

    Ok(())
}

pub fn preview_clip(video_path: &str, start: f64, end: f64) -> Result<String, String> {
    let metadata = crate::metadata::inspect_media(video_path)?;
    if !start.is_finite() || !end.is_finite() || start < 0.0 || end <= start || end > metadata.duration_seconds + 0.05 || end - start > 90.0 {
        return Err("Choose a valid preview range of up to 90 seconds.".into());
    }
    let ffmpeg = find_executable("ffmpeg").ok_or("FFmpeg is unavailable")?;
    let output = Command::new(ffmpeg).args([
        "-v", "error", "-ss", &start.to_string(), "-i", video_path,
        "-t", &(end-start).to_string(), "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", "scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "64k", "-movflags", "frag_keyframe+empty_moov",
        "-f", "mp4", "pipe:1",
    ]).output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(format!("Could not make preview: {}", String::from_utf8_lossy(&output.stderr)));
    }
    Ok(format!("data:video/mp4;base64,{}", base64_encode(&output.stdout)))
}
