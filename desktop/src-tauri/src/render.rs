use std::fs;
use std::path::Path;
use std::process::Command;
use crate::fcpxml::build_fcpxml;
use crate::metadata::inspect_media;
use crate::models::{NormalizedRegion, RenderClipRequest, RenderClipResponse, WordTimestamp};
use crate::storage::{ensure_archive_folders, generate_clip_filename};
use crate::subtitles::save_subtitles_package;
use crate::system::find_executable;

#[derive(Debug, Clone, Copy)]
struct PixelRect {
    x: u32,
    y: u32,
    w: u32,
    h: u32,
}

fn cover_crop(src: PixelRect, region_w: u32, region_h: u32) -> PixelRect {
    let target_aspect = region_w as f64 / region_h as f64;
    let src_aspect = src.w as f64 / src.h as f64;

    let (w, h) = if src_aspect > target_aspect {
        let h = src.h;
        let w = (h as f64 * target_aspect).round() as u32;
        (w.clamp(2, src.w), h)
    } else {
        let w = src.w;
        let h = (w as f64 / target_aspect).round() as u32;
        (w, h.clamp(2, src.h))
    };

    let x = src.x + (src.w.saturating_sub(w)) / 2;
    let y = src.y + (src.h.saturating_sub(h)) / 2;

    PixelRect { x, y, w, h }
}

fn norm_to_pixels(norm: &NormalizedRegion, video_w: u32, video_h: u32) -> PixelRect {
    let x = (norm.x * video_w as f64).round().clamp(0.0, video_w as f64 - 2.0) as u32;
    let y = (norm.y * video_h as f64).round().clamp(0.0, video_h as f64 - 2.0) as u32;
    let w = (norm.width * video_w as f64).round().clamp(2.0, (video_w - x) as f64) as u32;
    let h = (norm.height * video_h as f64).round().clamp(2.0, (video_h - y) as f64) as u32;

    PixelRect { x, y, w, h }
}

// The filter uses fixed package-relative names. User-selected paths go to
// FFmpeg as separate arguments and never need filtergraph escaping.
fn ffmpeg_command(executable: &str, package: &Path) -> Command {
    let mut cmd = Command::new(executable);
    cmd.current_dir(package).args(["-nostdin", "-hide_banner", "-loglevel", "error", "-y"]);
    cmd
}

fn run_ffmpeg(cmd: &mut Command, step: &str) -> Result<(), String> {
    let output = cmd.output().map_err(|e| format!("{step}: {e}"))?;
    if !output.status.success() {
        return Err(format!("{step}: {}", String::from_utf8_lossy(&output.stderr).trim()));
    }
    Ok(())
}

fn encode_video(ffmpeg: &str, package: &Path, args: &[&str], output: &str) -> Result<(), String> {
    let encode = |codec_args: &[&str]| {
        let mut cmd = ffmpeg_command(ffmpeg, package);
        cmd.args(args).args(codec_args).args(["-pix_fmt", "yuv420p", "-movflags", "+faststart", output]);
        run_ffmpeg(&mut cmd, output)
    };
    encode(&["-c:v", "h264_videotoolbox", "-b:v", "12M"])
        .or_else(|_| encode(&["-c:v", "libx264", "-preset", "fast", "-crf", "19"]))
}

fn share_file(source: &Path, destination: &Path) -> Result<(), String> {
    fs::hard_link(source, destination)
        .or_else(|_| fs::copy(source, destination).map(|_| ()))
        .map_err(|e| format!("Could not save {}: {e}", destination.display()))
}

pub fn render_vertical_clip(
    req: RenderClipRequest,
    sidecar_port: u16,
) -> Result<RenderClipResponse, String> {
    let ffmpeg = find_executable("ffmpeg")
        .ok_or_else(|| "FFmpeg is required to render clips.".to_string())?;
    if !Path::new(&req.source_video_path).is_file() {
        return Err("The source video no longer exists. Re-import it before rendering.".to_string());
    }

    let source_metadata = inspect_media(&req.source_video_path)?;
    if source_metadata.width < 16 || source_metadata.height < 16 {
        return Err("The source video does not expose usable dimensions for rendering.".to_string());
    }
    let source_duration = source_metadata.duration_seconds;
    let duration = req.out_seconds.min(source_duration) - req.in_seconds;
    if !req.in_seconds.is_finite() || !req.out_seconds.is_finite() || req.in_seconds < 0.0
        || req.out_seconds > source_duration + 0.05 || duration < source_duration.min(1.0) - 1e-6
        || duration < 1.0/30.0 - 1e-6 || duration > 90.0 + 1e-6 {
        return Err("Choose a range within the source video, up to 90 seconds and at least one second (or the whole video if shorter).".to_string());
    }

    let folders = ensure_archive_folders(&req.archive_folder, &req.archive_session_id)?;
    let date = Command::new("date").arg("+%Y-%m-%d").output().map_err(|e| e.to_string())?;
    let date = String::from_utf8_lossy(&date.stdout);
    let exports_dir = Path::new(&folders.exports_path);
    let aspect = if req.output_aspect_ratio == "horizontal" { "horizontal" } else { "vertical" };
    let mut sequence = 1;
    let (clip_base_name, davinci_clip_dir) = loop {
        let name = format!("{}_{}", crate::storage::slugify(&req.archive_session_id, 120), generate_clip_filename(&req.streamer_name, aspect, date.trim(), sequence, "mp4"));
        let stem = name.trim_end_matches(".mp4");
        let package = Path::new(&folders.davinci_path).join(stem);
        if !exports_dir.join(&name).exists() && !exports_dir.join(format!("{stem}_clean.mp4")).exists() {
            match fs::create_dir(&package) {
                Ok(()) => break (name, package),
                Err(err) if err.kind() == std::io::ErrorKind::AlreadyExists => {},
                Err(err) => return Err(format!("Could not create export folder: {err}")),
            }
        }
        sequence += 1;
        if sequence > 9999 { return Err("No free export name.".into()); }
    };
    let clip_stem = clip_base_name.trim_end_matches(".mp4");
    let davinci_media_dir = davinci_clip_dir.join("Media");
    let davinci_caps_dir = davinci_clip_dir.join("Captions");
    let final_clean_path = exports_dir.join(format!("{clip_stem}_clean.mp4"));
    let final_captioned_path = exports_dir.join(&clip_base_name);
    // Publish to Exports only after every required file is complete.
    let result = (|| -> Result<RenderClipResponse, String> {
        fs::create_dir(&davinci_media_dir).map_err(|e| e.to_string())?;
        fs::create_dir(&davinci_caps_dir).map_err(|e| e.to_string())?;

        let source_w = source_metadata.width;
        let source_h = source_metadata.height;

        let (target_w, target_h, cam_target_w, cam_target_h, game_target_w, game_target_h, stack_filter) =
            if aspect == "horizontal" {
                // 16:9 edit: facecam left 35%, gameplay right 65%.
                (1920, 1080, 672, 1080, 1248, 1080, "hstack=inputs=2")
            } else {
                // 9:16 edit: facecam top 35%, gameplay bottom 65%.
                (1080, 1920, 1080, 672, 1080, 1248, "vstack=inputs=2")
            };

        let cam_src = norm_to_pixels(&req.region_profile.facecam, source_w, source_h);
        let game_src = norm_to_pixels(&req.region_profile.gameplay, source_w, source_h);

        let cam_crop = cover_crop(cam_src, cam_target_w, cam_target_h);
        let game_crop = cover_crop(game_src, game_target_w, game_target_h);

        let in_str = format!("{:.3}", req.in_seconds);
        let dur_str = format!("{:.3}", duration);

        let has_audio = source_metadata.audio_codec != "none";
        if has_audio {
            let mut cmd = ffmpeg_command(&ffmpeg, &davinci_clip_dir);
            cmd.args(["-ss", &in_str, "-t", &dur_str, "-i", &req.source_video_path,
                "-map", "0:a:0", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", "Media/audio.wav"]);
            run_ffmpeg(&mut cmd, "Extract audio")?;
        }
        let subtitle_words = match req.subtitle_words {
            Some(words) => words,
            None if has_audio => fetch_real_asr_words(&davinci_media_dir.join("audio.wav"), sidecar_port)
                .ok_or("Caption transcription failed. Check the local AI service and retry rendering.")?,
            None => Vec::new(),
        };

        let webcam_filter = format!("crop={}:{}:{}:{},scale={}:{}:flags=lanczos,setsar=1",
            cam_crop.w, cam_crop.h, cam_crop.x, cam_crop.y, cam_target_w, cam_target_h);
        let gameplay_filter = if req.region_profile.gameplay_mode == "fit-blurred" {
            format!(
                "[b]crop={}:{}:{}:{},split=2[gamebgsrc][gamefgsrc];[gamebgsrc]scale={}:{}:force_original_aspect_ratio=increase,crop={}:{}:(in_w-out_w)/2:(in_h-out_h)/2,boxblur=20:1[gamebg];[gamefgsrc]scale={}:{}:force_original_aspect_ratio=decrease[gamefg];[gamebg][gamefg]overlay=(W-w)/2:(H-h)/2,setsar=1[game]",
                game_src.w, game_src.h, game_src.x, game_src.y,
                game_target_w, game_target_h, game_target_w, game_target_h,
                game_target_w, game_target_h,
            )
        } else {
            format!(
                "[b]crop={}:{}:{}:{},scale={}:{}:flags=lanczos,setsar=1[game]",
                game_crop.w, game_crop.h, game_crop.x, game_crop.y, game_target_w, game_target_h
            )
        };
        let filtergraph_clean = if req.full_frame {
            format!("[0:V:0]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v]")
        } else { format!(
            "[0:V:0]split=2[a][b];[a]{webcam_filter}[cam];{gameplay_filter};[cam][game]{stack_filter},fps=30[v]"
        ) };

        let word_count = subtitle_words.len();
        let (ass_path, srt_path) = save_subtitles_package(
            &davinci_caps_dir,
            &subtitle_words,
            duration,
            target_w,
            target_h,
        )?;

        encode_video(&ffmpeg, &davinci_clip_dir, &[
            "-ss", &in_str, "-t", &dur_str, "-i", &req.source_video_path,
            "-filter_complex", &filtergraph_clean, "-map", "[v]", "-map", "0:a:0?",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        ], "final_clean.mp4")?;
        if word_count == 0 {
            share_file(&davinci_clip_dir.join("final_clean.mp4"), &davinci_clip_dir.join("final_captioned.mp4"))?;
        } else {
            encode_video(&ffmpeg, &davinci_clip_dir,
                &["-i", "final_clean.mp4", "-vf", "ass=Captions/subtitles.ass", "-c:a", "copy"],
                "final_captioned.mp4")?;
        }

        if req.full_frame {
            let mut cmd = ffmpeg_command(&ffmpeg, &davinci_clip_dir);
            cmd.args(["-i", "final_clean.mp4", "-map", "0:v:0", "-c:v", "copy", "Media/picture.mov"]);
            run_ffmpeg(&mut cmd, "Save picture track")?;
        } else {
            let gameplay_track_filter = gameplay_filter.replacen("[b]", "[0:V:0]", 1);
            let game_graph = format!("{gameplay_track_filter};[game]fps=30[v]");
            let cam_graph = format!("[0:V:0]{webcam_filter},fps=30[v]");
            for (graph, track) in [(&cam_graph, "Media/webcam.mov"), (&game_graph, "Media/gameplay.mov")] {
                encode_video(&ffmpeg, &davinci_clip_dir, &[
                    "-ss", &in_str, "-t", &dur_str, "-i", &req.source_video_path,
                    "-filter_complex", graph, "-map", "[v]", "-an",
                ], track)?;
            }
        }

        let xml = build_fcpxml(clip_stem, duration, &davinci_media_dir, target_w, target_h,
            if req.full_frame { None } else { Some((cam_target_w, cam_target_h, game_target_w, game_target_h)) },
            has_audio);
        let fcpxml_path = davinci_clip_dir.join("timeline.fcpxml");
        fs::write(&fcpxml_path, xml).map_err(|e| format!("Could not write the timeline: {e}"))?;
        let captions = if word_count > 0 { "The MP4 includes burned-in captions. Import Captions/subtitles.srt for editable captions." }
            else { "This export has no speech captions." };
        let layout = if req.full_frame { "Full picture" } else { "Facecam and gameplay" };
        let readme = format!("# {clip_stem}\n\nOpen timeline.fcpxml with File > Import > Timeline in DaVinci Resolve. The matching tracks are in Media/.\n\n{layout}, {target_w} × {target_h}, 30 fps. {captions}\n");
        fs::write(davinci_clip_dir.join("README.md"), readme).map_err(|e| e.to_string())?;
        share_file(&davinci_clip_dir.join("final_clean.mp4"), &final_clean_path)?;
        share_file(&davinci_clip_dir.join("final_captioned.mp4"), &final_captioned_path)?;

        Ok(RenderClipResponse {
            success: true,
            output_path: final_captioned_path.to_string_lossy().to_string(),
            clean_output_path: final_clean_path.to_string_lossy().to_string(),
            package_dir: davinci_clip_dir.to_string_lossy().to_string(),
            timeline_fcpxml_path: fcpxml_path.to_string_lossy().to_string(),
            subtitles_ass_path: ass_path,
            subtitles_srt_path: srt_path,
            duration_seconds: duration,
            word_count,
        })
    })();
    if result.is_err() {
        let _ = fs::remove_file(&final_clean_path);
        let _ = fs::remove_file(&final_captioned_path);
        let _ = fs::remove_dir_all(&davinci_clip_dir);
    }
    result
}

fn fetch_real_asr_words(audio_path: &Path, sidecar_port: u16) -> Option<Vec<WordTimestamp>> {
    let payload = serde_json::json!({
        "audio_path": audio_path.to_string_lossy()
    });

    let url = format!("http://127.0.0.1:{}/transcribe", sidecar_port);
    let output = Command::new("curl")
        .args([
            "-fsS", "--connect-timeout", "2", "-m", "180",
            "-H", "Content-Type: application/json",
            "-d", &payload.to_string(),
            &url,
        ])
        .output()
        .ok()?;

    if output.status.success() {
        if let Ok(json_res) = serde_json::from_slice::<serde_json::Value>(&output.stdout) {
            if let Some(words_arr) = json_res.get("words").and_then(|w| w.as_array()) {
                let mut words = Vec::new();
                for w in words_arr {
                    let text = w.get("text").and_then(|t| t.as_str()).unwrap_or("").to_string();
                    let start = w.get("start").and_then(|s| s.as_f64()).unwrap_or(0.0);
                    let end = w.get("end").and_then(|e| e.as_f64()).unwrap_or(start + 0.3);
                    let conf = w.get("confidence").and_then(|c| c.as_f64());
                    if !text.is_empty() {
                        words.push(WordTimestamp {
                            text,
                            start,
                            end,
                            confidence: conf,
                        });
                    }
                }
                if !words.is_empty() {
                    return Some(words);
                }
            }
        }
    }
    None
}
