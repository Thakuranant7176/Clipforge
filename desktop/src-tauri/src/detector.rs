use std::io::Read;
use std::process::{Command, Stdio};
use crate::frame::extract_frame_base64;
use crate::models::{CandidateResult, DetectionSettings, NormalizedRegion, RegionProfile, SignalBreakdown};
use crate::system::find_executable;

#[derive(Debug, Clone)]
struct AudioWindow {
    time_seconds: f64,
    vocal_energy: f64,
    dbfs: f64,
}

pub fn analyze_media_reactions(
    video_path: &str,
    source_id: &str,
    duration_seconds: f64,
    region_profile: &RegionProfile,
    settings: &DetectionSettings,
    streamer_name: Option<&str>,
    sidecar_port: u16,
    analysis_mode: &str,
) -> Result<Vec<CandidateResult>, String> {
    let ffmpeg = find_executable("ffmpeg")
        .ok_or_else(|| "FFmpeg is required for media reaction analysis.".to_string())?;
    let media = crate::metadata::inspect_media(video_path)?;
    if media.width < 16 || media.height < 16 {
        return Err("The imported video does not expose usable dimensions for region analysis.".to_string());
    }

    if media.audio_codec == "none" {
        // The vocal detector needs an audio track. Silent sources can still
        // be reviewed and exported by selecting a time range.
        return Ok(Vec::new());
    }
    let duration_seconds = if media.duration_seconds > 0.0 {
        media.duration_seconds
    } else {
        duration_seconds
    };

    // Stage A2: Stream audio chunk-by-chunk with zero whole-file RAM buffering
    // 8kHz 16-bit mono signed PCM -> 16,000 bytes/sec
    let mut child = Command::new(&ffmpeg)
        .args([
            "-i", video_path,
            "-vn",
            "-ac", "1",
            "-ar", "8000",
            "-f", "s16le",
            "-",
        ])
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Failed to spawn FFmpeg audio stream: {}", e))?;

    let mut stdout = child.stdout.take().ok_or("Failed to open FFmpeg stdout pipe")?;

    // Window size: 0.5s = 4000 samples = 8000 bytes
    let window_samples = 4000;
    let window_bytes = window_samples * 2;
    let mut buf = vec![0u8; window_bytes];

    let mut windows: Vec<AudioWindow> = Vec::new();
    let mut current_time: f64 = 0.0;

    // Streaming loop: reads 8KB at a time, uses < 1MB RAM regardless of VOD length
    while stdout.read_exact(&mut buf).is_ok() {
        let mut sum_sq: f64 = 0.0;
        let mut zero_crossings: u32 = 0;
        let mut last_sample: i16 = 0;

        for s in 0..window_samples {
            let byte_idx = s * 2;
            let sample = i16::from_le_bytes([buf[byte_idx], buf[byte_idx + 1]]);
            let sample_f = sample as f64;
            sum_sq += sample_f * sample_f;

            // Zero-crossing rate: human speech (especially shouts, laughter, pitch jumps)
            // has high zero-crossing rates (ZCR > 200/sec), whereas low-frequency rumbles
            // (explosions, vehicle engines) have low ZCR (< 80/sec).
            if (sample > 0 && last_sample < 0) || (sample < 0 && last_sample > 0) {
                zero_crossings += 1;
            }
            last_sample = sample;
        }

        let rms = (sum_sq / window_samples as f64).sqrt();
        let dbfs = if rms > 1.0 {
            20.0 * (rms / 32768.0).log10()
        } else {
            -90.0
        };

        // Vocal energy ratio: penalizes pure sub-bass rumbles, rewards speech-band activity
        let zcr_factor = (zero_crossings as f64 / 150.0).clamp(0.4, 1.4);
        let vocal_energy = rms * zcr_factor;

        windows.push(AudioWindow {
            time_seconds: current_time,
            vocal_energy,
            dbfs,
        });

        current_time += 0.5;
    }

    let audio_status = child
        .wait()
        .map_err(|e| format!("Failed while waiting for FFmpeg audio analysis: {}", e))?;
    if !audio_status.success() {
        return Err(format!("FFmpeg audio analysis failed with status: {}", audio_status));
    }

    if windows.is_empty() {
        return Ok(Vec::new());
    }

    // Baseline calculation using median
    let mut sorted_vocal: Vec<f64> = windows.iter().map(|w| w.vocal_energy).collect();
    sorted_vocal.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let median_vocal = sorted_vocal[sorted_vocal.len() / 2].max(10.0);
    let avg_dbfs: f64 = windows.iter().map(|w| w.dbfs).sum::<f64>() / windows.len() as f64;

    // Recorded-video "best moments" is deliberately broader than the stricter
    // streamer-reaction mode. Both use measured local signals; this parameter
    // only changes sensitivity and clip context, never fetches remote media.
    let best_moments_mode = analysis_mode == "best-moments";
    let min_peak_ratio = if best_moments_mode { 1.6 } else { 2.0 };
    let min_db_above_average = if best_moments_mode { 3.0 } else { 5.0 };
    let pre_roll = if best_moments_mode { 5.0 } else { 3.0 };
    let post_roll = if best_moments_mode { 20.0 } else { 12.0 };

    // Step 2: Detect locally measured vocal energy peaks.
    let mut peak_moments: Vec<(f64, f64)> = Vec::new(); // (timestamp, ratio)
    for w in &windows {
        let ratio = w.vocal_energy / median_vocal;
        let db_above_avg = w.dbfs - avg_dbfs;

        if ratio >= min_peak_ratio && db_above_avg >= min_db_above_average && w.dbfs > -32.0 {
            peak_moments.push((w.time_seconds, ratio));
        }
    }

    // Step 3: Cluster nearby peaks within 10 seconds of each other
    let mut clusters: Vec<Vec<(f64, f64)>> = Vec::new();
    for peak in peak_moments {
        if let Some(last_cluster) = clusters.last_mut() {
            let last_time = last_cluster.last().unwrap().0;
            if peak.0 - last_time <= 10.0 && peak.0 - last_cluster[0].0 + pre_roll + post_roll <= 90.0 {
                last_cluster.push(peak);
                continue;
            }
        }
        clusters.push(vec![peak]);
    }

    let mut candidates: Vec<CandidateResult> = Vec::new();

    // Prepare weights configuration
    let voice_weight_obj = settings.weights.iter().find(|w| w.name.contains("voice") || w.name.contains("Voice"));
    let facial_weight_obj = settings.weights.iter().find(|w| w.name.contains("Facial") || w.name.contains("facial"));
    let chat_weight_obj = settings.weights.iter().find(|w| w.name.contains("Chat") || w.name.contains("chat"));
    let gameplay_weight_obj = settings.weights.iter().find(|w| w.name.contains("Gameplay") || w.name.contains("gameplay"));

    let voice_enabled = voice_weight_obj.map(|w| w.enabled).unwrap_or(true);
    let facial_enabled = facial_weight_obj.map(|w| w.enabled).unwrap_or(true);
    let chat_enabled = chat_weight_obj.map(|w| w.enabled).unwrap_or(false);
    let gameplay_enabled = gameplay_weight_obj.map(|w| w.enabled).unwrap_or(true);

    let w_voice = if voice_enabled { voice_weight_obj.map(|w| w.value).unwrap_or(30.0) } else { 0.0 };
    let w_facial = if facial_enabled { facial_weight_obj.map(|w| w.value).unwrap_or(25.0) } else { 0.0 };
    let w_gameplay = if gameplay_enabled { gameplay_weight_obj.map(|w| w.value).unwrap_or(20.0) } else { 0.0 };
    let w_chat = if chat_enabled { chat_weight_obj.map(|w| w.value).unwrap_or(25.0) } else { 0.0 };

    for (cluster_idx, cluster) in clusters.iter().enumerate() {
        let best_peak = cluster.iter().max_by(|a, b| a.1.partial_cmp(&b.1).unwrap()).unwrap();
        let peak_time = best_peak.0;
        let peak_ratio = best_peak.1;

        let cluster_start = cluster.first().unwrap().0;
        let cluster_end = cluster.last().unwrap().0;

        // Shift context earlier for a peak at the end of the source.
        let out_seconds = (cluster_end + post_roll).min(duration_seconds);
        let start_latest = (out_seconds - 10.0).max(0.0);
        let in_seconds = (cluster_start - pre_roll).clamp(0.0, start_latest);

        // B2. Genuine Voice Score from speech-band energy surge
        let score_floor = if best_moments_mode { 52.0 } else { 60.0 };
        let voice_score = (score_floor + (peak_ratio - min_peak_ratio) * 12.0).min(98.0).max(40.0);

        // A failed/unavailable visual detector remains unavailable. It must not
        // become invented 55/60-point evidence just to keep candidates flowing.
        let facial_score = if facial_enabled {
            measure_facecam_motion(video_path, &region_profile.facecam, peak_time, sidecar_port)
        } else {
            None
        };
        let gameplay_score = if gameplay_enabled {
            measure_gameplay_action(
                &ffmpeg,
                video_path,
                &region_profile.gameplay,
                media.width,
                media.height,
                in_seconds,
                out_seconds,
            )
        } else {
            None
        };

        // Chat score (None unless chat data provided)
        let chat_score: Option<f64> = None;

        // Stage C: Transparent Scoring & Corroboration Math
        let active_voice_weight = if voice_enabled { w_voice } else { 0.0 };
        let active_facial_weight = if facial_score.is_some() { w_facial } else { 0.0 };
        let active_gameplay_weight = if gameplay_score.is_some() { w_gameplay } else { 0.0 };
        let active_chat_weight = if chat_score.is_some() { w_chat } else { 0.0 };
        let total_weight = active_voice_weight + active_facial_weight + active_gameplay_weight + active_chat_weight;
        if total_weight <= 0.0 {
            continue;
        }

        // This is detector-weight availability, not temporal media coverage.
        // Disabled signals do not lower it; enabled but unavailable signals do.
        let configured_weight = w_voice + w_facial + w_gameplay + w_chat;
        let evidence_coverage = if configured_weight > 0.0 {
            (total_weight / configured_weight) * 100.0
        } else {
            0.0
        };

        let combined_score = (
            (voice_score * active_voice_weight) +
            (facial_score.unwrap_or(0.0) * active_facial_weight) +
            (gameplay_score.unwrap_or(0.0) * active_gameplay_weight) +
            (chat_score.unwrap_or(0.0) * active_chat_weight)
        ) / total_weight;

        let rounded_score = (combined_score * 10.0).round() / 10.0;

        // Strict threshold filtering
        if rounded_score < settings.threshold {
            continue;
        }

        // Corroboration Rule (D-007):
        // Count how many independent signals showed significant activity (>= 60)
        let mut corroborated_signals = 0;
        if voice_enabled && voice_score >= 60.0 { corroborated_signals += 1; }
        if facial_score.unwrap_or(0.0) >= 60.0 { corroborated_signals += 1; }
        if gameplay_score.unwrap_or(0.0) >= 60.0 { corroborated_signals += 1; }
        if chat_score.unwrap_or(0.0) >= 60.0 { corroborated_signals += 1; }

        let (priority, confidence) = if corroborated_signals >= 2 && rounded_score >= 88.0 {
            ("Critical".to_string(), "High (Multi-Signal Corroborated)".to_string())
        } else if corroborated_signals >= 2 && rounded_score >= 78.0 {
            ("High".to_string(), "High (Multi-Signal Corroborated)".to_string())
        } else if corroborated_signals < 2 {
            // Single-signal capped at Normal per Corroboration Rule
            ("Normal".to_string(), "Moderate (Single-Signal Dominant)".to_string())
        } else {
            ("Normal".to_string(), "Moderate".to_string())
        };

        // Extract a preview frame at the peak reaction timestamp
        let preview_frame = extract_frame_base64(video_path, peak_time).ok();

        let s_name = streamer_name.unwrap_or("Streamer");
        let mins = (peak_time / 60.0).floor() as u64;
        let secs = (peak_time % 60.0).floor() as u64;
        let time_label = format!("{:02}:{:02}", mins, secs);

        // Stage E: Grounded Qwen 3.5 AI contextual title and description
        let (ai_title, ai_summary) = generate_grounded_qwen_metadata(
            s_name,
            &time_label,
            voice_score,
            facial_score,
            gameplay_score,
            rounded_score,
            sidecar_port,
        );

        let explanation = format!(
            "Measured vocal surge ({:.1}x baseline); facecam motion: {}; gameplay scene activity: {}. {}",
            peak_ratio,
            facial_score.map(|score| format!("{score:.0}%")).unwrap_or_else(|| "unavailable".to_string()),
            gameplay_score.map(|score| format!("{score:.0}%")).unwrap_or_else(|| "unavailable".to_string()),
            ai_summary
        );

        candidates.push(CandidateResult {
            id: format!("{}-cand-{}-{}", source_id, cluster_idx + 1, (peak_time * 10.0) as u64),
            source_id: source_id.to_string(),
            title: ai_title,
            in_seconds: (in_seconds * 10.0).round() / 10.0,
            out_seconds: ((out_seconds * 10.0).round() / 10.0).min(duration_seconds),
            peak_seconds: (peak_time * 10.0).round() / 10.0,
            score: rounded_score,
            priority,
            signals: SignalBreakdown {
                voice_intensity: (voice_score * 10.0).round() / 10.0,
                facial_expression: facial_score.map(|score| (score * 10.0).round() / 10.0),
                chat_reaction: None,
                gameplay_event: gameplay_score.map(|score| (score * 10.0).round() / 10.0),
                twitch_clips_density: None,
                evidence_coverage: (evidence_coverage * 10.0).round() / 10.0,
                confidence,
            },
            explanation,
            preview_frame,
            transcript: None,
        });
    }

    candidates.sort_by(|a, b| b.score.partial_cmp(&a.score).unwrap_or(std::cmp::Ordering::Equal));
    Ok(candidates)
}

fn measure_facecam_motion(
    video_path: &str,
    facecam: &NormalizedRegion,
    timestamp: f64,
    sidecar_port: u16,
) -> Option<f64> {
    let payload = serde_json::json!({
        "video_path": video_path,
        "facecam_norm": {
            "x": facecam.x,
            "y": facecam.y,
            "width": facecam.width,
            "height": facecam.height
        },
        "timestamps": [timestamp]
    });

    let url = format!("http://127.0.0.1:{}/analyze_facecam_motion", sidecar_port);
    let output = Command::new("curl")
        .args([
            "-s", "-m", "3",
            "-H", "Content-Type: application/json",
            "-d", &payload.to_string(),
            &url,
        ])
        .output()
        .ok()?;

    if output.status.success() {
        if let Ok(val) = serde_json::from_slice::<serde_json::Value>(&output.stdout) {
            return val.get("average_motion").and_then(|v| v.as_f64());
        }
    }
    None
}

fn measure_gameplay_action(
    ffmpeg_path: &str,
    video_path: &str,
    gameplay: &NormalizedRegion,
    video_w: u32,
    video_h: u32,
    in_s: f64,
    out_s: f64,
) -> Option<f64> {
    let dur = (out_s - in_s).clamp(2.0, 15.0);
    let in_str = format!("{:.3}", in_s);
    let dur_str = format!("{:.3}", dur);

    let x = (gameplay.x * video_w as f64)
        .round()
        .clamp(0.0, (video_w.saturating_sub(2)) as f64) as u32;
    let y = (gameplay.y * video_h as f64)
        .round()
        .clamp(0.0, (video_h.saturating_sub(2)) as f64) as u32;
    let w = (gameplay.width * video_w as f64)
        .round()
        .clamp(2.0, (video_w - x) as f64) as u32;
    let h = (gameplay.height * video_h as f64)
        .round()
        .clamp(2.0, (video_h - y) as f64) as u32;
    let filter = format!(
        "crop={w}:{h}:{x}:{y},select='gt(scene,0.25)',metadata=print"
    );

    // Fast scene detection query on the user-selected gameplay region.
    let output = Command::new(ffmpeg_path)
        .args([
            "-ss", &in_str,
            "-t", &dur_str,
            "-i", video_path,
            "-filter_complex", &filter,
            "-f", "null",
            "-",
        ])
        .output()
        .ok()?;

    if !output.status.success() {
        return None;
    }

    let stderr = String::from_utf8_lossy(&output.stderr);
    let cut_count = stderr.matches("lavfi.scene_score").count();

    // This is a measured scene-cut density, not a fabricated baseline. A still
    // gameplay region legitimately contributes 0 evidence.
    let score = ((cut_count as f64 / dur) * 100.0).min(100.0);
    Some(score)
}

fn generate_grounded_qwen_metadata(
    streamer: &str,
    time_label: &str,
    vocal: f64,
    facial: Option<f64>,
    gameplay: Option<f64>,
    overall: f64,
    sidecar_port: u16,
) -> (String, String) {
    let payload = serde_json::json!({
        "streamer": streamer,
        "time_label": time_label,
        "vocal_score": vocal,
        "facecam_motion": facial,
        "gameplay_activity": gameplay,
        "overall_score": overall,
        "context": format!("Measured reaction signal at {} with {:.0}% vocal intensity.", time_label, vocal)
    });

    let url = format!("http://127.0.0.1:{}/evaluate_reaction", sidecar_port);
    if let Ok(output) = Command::new("curl")
        .args([
            "-fsS", "--connect-timeout", "1", "-m", "45",
            "-H", "Content-Type: application/json",
            "-d", &payload.to_string(),
            &url,
        ])
        .output()
    {
        if output.status.success() {
            if let Ok(json_res) = serde_json::from_slice::<serde_json::Value>(&output.stdout) {
                if let Some(eval) = json_res.get("evaluation") {
                    let title = eval.get("title").and_then(|t| t.as_str()).unwrap_or("").trim().to_uppercase();
                    let desc = eval.get("description").and_then(|d| d.as_str()).unwrap_or("").trim().to_string();
                    if !title.is_empty() {
                        return (title, desc);
                    }
                }
            }
        }
    }

    (
        format!("REACTION SIGNAL AT {}", time_label),
        "Candidate title fallback: local detector signals met the configured threshold; AI evaluation was unavailable.".to_string(),
    )
}
