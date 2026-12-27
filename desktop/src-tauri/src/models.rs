use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SystemStatus {
    pub ffmpeg_available: bool,
    pub ffprobe_available: bool,
    pub ffmpeg_path: Option<String>,
    pub ffprobe_path: Option<String>,
    pub storage_root: String,
    pub sidecar_healthy: bool,
    pub sidecar_port: u16,
    pub sidecar_managed: bool,
    pub sqlite_path: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MediaMetadata {
    pub path: String,
    pub file_name: String,
    pub size_bytes: u64,
    pub duration_seconds: f64,
    pub width: u32,
    pub height: u32,
    pub format_name: String,
    pub video_codec: String,
    pub audio_codec: String,
    pub fps: f64,
    pub bit_rate: u64,
    pub exists: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NormalizedRegion {
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RegionProfile {
    pub facecam: NormalizedRegion,
    pub gameplay: NormalizedRegion,
    #[serde(alias = "gameplay_mode")]
    pub gameplay_mode: String, // "cover" | "fit-blurred"
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DetectionWeight {
    pub name: String,
    pub value: f64,
    #[serde(default = "default_true")]
    pub enabled: bool,
}

fn default_true() -> bool { true }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DetectionSettings {
    pub threshold: f64,
    pub priority: String, // "Normal" | "High" | "Critical"
    pub weights: Vec<DetectionWeight>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignalBreakdown {
    pub voice_intensity: f64,
    pub facial_expression: Option<f64>,
    pub chat_reaction: Option<f64>,
    pub gameplay_event: Option<f64>,
    pub twitch_clips_density: Option<f64>,
    pub evidence_coverage: f64, // e.g. 75.0 (%)
    pub confidence: String,     // "High" | "Medium" | "Low"
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CandidateResult {
    pub id: String,
    pub source_id: String,
    pub title: String,
    pub in_seconds: f64,
    pub out_seconds: f64,
    pub peak_seconds: f64,
    pub score: f64,
    pub priority: String,
    pub signals: SignalBreakdown,
    pub explanation: String,
    pub preview_frame: Option<String>,
    pub transcript: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StreamerFolderInfo {
    pub streamer_name: String,
    pub folder_name: String,
    pub root_path: String,
    pub candidates_path: String,
    pub exports_path: String,
    pub davinci_path: String,
    pub metadata_path: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WordTimestamp {
    pub text: String,
    pub start: f64,
    pub end: f64,
    pub confidence: Option<f64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RenderClipRequest {
    pub archive_folder: String,
    pub archive_session_id: String,
    pub source_video_path: String,
    pub candidate_id: String,
    pub source_id: String,
    pub source_label: String,
    pub in_seconds: f64,
    pub out_seconds: f64,
    pub streamer_name: String,
    pub region_profile: RegionProfile,
    pub title: String,
    pub storage_root: String,
    #[serde(default = "default_vertical_aspect")]
    pub output_aspect_ratio: String, // "vertical" | "horizontal"
    #[serde(default)]
    pub full_frame: bool,
    pub subtitle_words: Option<Vec<WordTimestamp>>,
}

fn default_vertical_aspect() -> String { "vertical".to_string() }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RenderClipResponse {
    pub success: bool,
    pub output_path: String,
    pub clean_output_path: String,
    pub package_dir: String,
    pub timeline_fcpxml_path: String,
    pub subtitles_ass_path: String,
    pub subtitles_srt_path: String,
    pub duration_seconds: f64,
    pub word_count: usize,
}
