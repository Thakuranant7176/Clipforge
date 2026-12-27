use std::fs;
use std::path::Path;
use crate::models::WordTimestamp;

#[derive(Debug, Clone)]
pub struct CaptionStyle {
    pub font: String,
    pub size: u32,
    pub base_bgr: String,
    pub highlight_bgr: String,
    pub outline_bgr: String,
    pub outline: u32,
    pub shadow: u32,
    pub margin_v: u32,
    pub canvas_width: u32,
    pub canvas_height: u32,
}

impl Default for CaptionStyle {
    fn default() -> Self {
        Self {
            font: "Poppins".to_string(),
            size: 110,
            base_bgr: "&H00FFFFFF".to_string(),       // Pure white
            highlight_bgr: "&H004DD8FF".to_string(),  // Gold/Yellow #FFD84D in BGR
            outline_bgr: "&H00101010".to_string(),    // Deep charcoal outline
            outline: 8,
            shadow: 3,
            margin_v: 520,                           // Placed safely above UI/safe area
            canvas_width: 1080,
            canvas_height: 1920,
        }
    }
}

impl CaptionStyle {
    pub fn for_canvas(width: u32, height: u32) -> Self {
        let mut style = Self::default();
        style.canvas_width = width;
        style.canvas_height = height;
        if width > height {
            style.size = 72;
            style.margin_v = 110;
        }
        style
    }
}

pub fn format_ass_timestamp(seconds: f64) -> String {
    let total_cs = (seconds.max(0.0) * 100.0).round() as u64;
    let cs = total_cs % 100;
    let total_s = total_cs / 100;
    let s = total_s % 60;
    let total_m = total_s / 60;
    let m = total_m % 60;
    let h = total_m / 60;
    format!("{}:{:02}:{:02}.{:02}", h, m, s, cs)
}

pub fn format_srt_timestamp(seconds: f64) -> String {
    let total_ms = (seconds.max(0.0) * 1000.0).round() as u64;
    let ms = total_ms % 1000;
    let total_s = total_ms / 1000;
    let s = total_s % 60;
    let total_m = total_s / 60;
    let m = total_m % 60;
    let h = total_m / 60;
    format!("{:02}:{:02}:{:02},{:03}", h, m, s, ms)
}

fn safe_caption_text(text: &str) -> String {
    text.chars()
        .map(|ch| match ch {
            '{' => '(',
            '}' => ')',
            '\\' => '/',
            '\r' | '\n' => ' ',
            _ => ch,
        })
        .collect::<String>()
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

pub fn generate_ass_karaoke(
    words: &[WordTimestamp],
    style: &CaptionStyle,
    clip_duration: f64,
) -> String {
    let mut header = String::new();
    header.push_str("[Script Info]\n");
    header.push_str("Title: ClipForge Gaming Bold Karaoke Subtitles\n");
    header.push_str("ScriptType: v4.00+\n");
    header.push_str("WrapStyle: 0\n");
    header.push_str("ScaledBorderAndShadow: yes\n");
    header.push_str(&format!("PlayResX: {}\n", style.canvas_width));
    header.push_str(&format!("PlayResY: {}\n\n", style.canvas_height));

    header.push_str("[V4+ Styles]\n");
    header.push_str("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n");
    header.push_str(&format!(
        "Style: GamingBold,{},{},{},{},{},&H80000000,-1,0,0,0,100,100,0,0,1,{},{},2,90,90,{},1\n\n",
        style.font,
        style.size,
        style.base_bgr,
        style.highlight_bgr,
        style.outline_bgr,
        style.outline,
        style.shadow,
        style.margin_v
    ));

    header.push_str("[Events]\n");
    header.push_str("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n");

    if words.is_empty() {
        return header;
    }

    // Group words into pages (max 14 chars per line, max 2 lines per page, or gap > 0.8s)
    let mut pages: Vec<Vec<WordTimestamp>> = Vec::new();
    let mut current_page: Vec<WordTimestamp> = Vec::new();
    let mut current_page_chars = 0;

    for w in words {
        let w_len = safe_caption_text(&w.text).len();
        let gap = if let Some(last) = current_page.last() {
            w.start - last.end
        } else {
            0.0
        };

        if !current_page.is_empty() && (current_page_chars + w_len > 24 || current_page.len() >= 6 || gap > 0.8) {
            pages.push(current_page);
            current_page = Vec::new();
            current_page_chars = 0;
        }

        current_page_chars += w_len + 1;
        current_page.push(w.clone());
    }
    if !current_page.is_empty() {
        pages.push(current_page);
    }

    let mut events = String::new();

    for page in &pages {
        for (i, active_word) in page.iter().enumerate() {
            let start_t = active_word.start.max(0.0).min(clip_duration);
            let end_t = if i + 1 < page.len() {
                page[i + 1].start.max(start_t + 0.05).min(clip_duration)
            } else {
                (active_word.end + 0.2).min(clip_duration)
            };

            if end_t <= start_t {
                continue;
            }

            // Assemble page text with active word highlighted
            let mut line = String::new();
            for (j, w) in page.iter().enumerate() {
                let upper_text = safe_caption_text(&w.text).to_uppercase();
                if j == i {
                    // Highlight active word with pop-in scale effect
                    line.push_str(&format!(
                        "{{\\c{}\\fscx108\\fscy108\\t(0,80,\\fscx100\\fscy100)}}{}{{\\c{}}}",
                        style.highlight_bgr, upper_text, style.base_bgr
                    ));
                } else {
                    line.push_str(&upper_text);
                }
                if j + 1 < page.len() {
                    line.push(' ');
                }
            }

            events.push_str(&format!(
                "Dialogue: 0,{},{},GamingBold,,0,0,0,,{}\n",
                format_ass_timestamp(start_t),
                format_ass_timestamp(end_t),
                line
            ));
        }
    }

    format!("{}{}", header, events)
}

pub fn generate_srt(words: &[WordTimestamp]) -> String {
    if words.is_empty() {
        return String::new();
    }

    let mut srt = String::new();
    let mut page_idx = 1;

    let mut current_words: Vec<&WordTimestamp> = Vec::new();
    let mut current_chars = 0;

    for w in words {
        let w_len = safe_caption_text(&w.text).len();
        if !current_words.is_empty() && (current_chars + w_len > 28 || current_words.len() >= 6) {
            let start_t = current_words.first().unwrap().start;
            let end_t = current_words.last().unwrap().end;
            let text = current_words.iter().map(|item| safe_caption_text(&item.text)).collect::<Vec<_>>().join(" ");

            srt.push_str(&format!("{}\n{} --> {}\n{}\n\n", page_idx, format_srt_timestamp(start_t), format_srt_timestamp(end_t), text.to_uppercase()));
            page_idx += 1;
            current_words.clear();
            current_chars = 0;
        }

        current_chars += w_len + 1;
        current_words.push(w);
    }

    if !current_words.is_empty() {
        let start_t = current_words.first().unwrap().start;
        let end_t = current_words.last().unwrap().end;
        let text = current_words.iter().map(|item| safe_caption_text(&item.text)).collect::<Vec<_>>().join(" ");
        srt.push_str(&format!("{}\n{} --> {}\n{}\n\n", page_idx, format_srt_timestamp(start_t), format_srt_timestamp(end_t), text.to_uppercase()));
    }

    srt
}

pub fn save_subtitles_package(
    captions_dir: &Path,
    words: &[WordTimestamp],
    duration: f64,
    canvas_width: u32,
    canvas_height: u32,
) -> Result<(String, String), String> {
    fs::create_dir_all(captions_dir).map_err(|e| format!("Failed to create Captions dir: {}", e))?;

    let style = CaptionStyle::for_canvas(canvas_width, canvas_height);
    let ass_content = generate_ass_karaoke(words, &style, duration);
    let srt_content = generate_srt(words);

    let ass_path = captions_dir.join("subtitles.ass");
    let srt_path = captions_dir.join("subtitles.srt");
    let timing_path = captions_dir.join("word_timing.json");

    fs::write(&ass_path, &ass_content).map_err(|e| format!("Failed to write subtitles.ass: {}", e))?;
    fs::write(&srt_path, &srt_content).map_err(|e| format!("Failed to write subtitles.srt: {}", e))?;

    let timing_json = serde_json::to_string_pretty(words).unwrap_or_else(|_| "[]".to_string());
    fs::write(&timing_path, timing_json).map_err(|e| format!("Failed to write word_timing.json: {}", e))?;

    Ok((
        ass_path.to_string_lossy().to_string(),
        srt_path.to_string_lossy().to_string(),
    ))
}
