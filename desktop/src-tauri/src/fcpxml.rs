use std::path::Path;

fn xml_escape(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

fn file_uri(path: &Path) -> String {
    // FCPXML expects a URI rather than an unescaped POSIX path. Percent-encode
    // bytes that are unsafe in a URI while keeping common path punctuation.
    let raw = path.to_string_lossy();
    let mut encoded = String::new();
    for byte in raw.bytes() {
        if byte.is_ascii_alphanumeric() || matches!(byte, b'/' | b'.' | b'-' | b'_' | b'~') {
            encoded.push(byte as char);
        } else {
            encoded.push_str(&format!("%{:02X}", byte));
        }
    }
    format!("file://{}", encoded)
}

pub fn build_fcpxml(
    clip_id: &str,
    duration_s: f64,
    media_dir: &Path,
    width: u32,
    height: u32,
    split: Option<(u32, u32, u32, u32)>,
    has_audio: bool,
) -> String {
    let frames = (duration_s * 30.0).round().max(1.0) as u64;
    let duration = format!("{frames}/30s");
    let project = xml_escape(clip_id);
    let media = media_dir.canonicalize().unwrap_or_else(|_| media_dir.to_owned());
    let mut resources = String::new();
    let mut clips = String::new();
    let mut picture = |id: &str, filename: &str, name: &str, w: u32, h: u32, lane: i32, x: f64, y: f64| {
        let uri = file_uri(&media.join(filename));
        resources.push_str(&format!(
            r#"<format id="fmt{id}" frameDuration="1/30s" width="{w}" height="{h}"/>
    <asset id="{id}" name="{name}" src="{uri}" start="0s" duration="{duration}" hasVideo="1" format="fmt{id}"/>
    "#));
        clips.push_str(&format!(
            r#"<asset-clip ref="{id}" name="{name}" lane="{lane}" offset="0s" start="0s" duration="{duration}">
                  <adjust-conform type="none"/>
                  <adjust-transform position="{x} {y}"/>
                </asset-clip>
                "#));
    };
    if let Some((cam_w, cam_h, game_w, game_h)) = split {
        // FCPXML transforms express both coordinates as percentages of frame height.
        let unit = 50.0 / height as f64;
        let (cam_x, cam_y, game_x, game_y) = if width > height {
            (-((width - cam_w) as f64) * unit, 0.0, (width - game_w) as f64 * unit, 0.0)
        } else {
            (0.0, (height - cam_h) as f64 * unit, 0.0, -((height - game_h) as f64) * unit)
        };
        picture("game", "gameplay.mov", "Gameplay", game_w, game_h, 1, game_x, game_y);
        picture("cam", "webcam.mov", "Facecam", cam_w, cam_h, 2, cam_x, cam_y);
    } else {
        picture("video", "picture.mov", "Picture", width, height, 1, 0.0, 0.0);
    }
    if has_audio {
        let uri = file_uri(&media.join("audio.wav"));
        resources.push_str(&format!(r#"<asset id="audio" name="Audio" src="{uri}" start="0s" duration="{duration}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>"#));
        clips.push_str(&format!(r#"<asset-clip ref="audio" name="Audio" lane="-1" offset="0s" start="0s" duration="{duration}" audioRole="dialogue"/>"#));
    }
    format!(r#"<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.8">
  <resources>
    <format id="sequence" frameDuration="1/30s" width="{width}" height="{height}" colorSpace="1-1-1 (Rec. 709)"/>
    {resources}
  </resources>
  <library>
    <event name="ClipForge">
      <project name="{project}">
        <sequence format="sequence" duration="{duration}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">
          <spine>
            <gap name="Clip" offset="0s" start="0s" duration="{duration}">
                {clips}
            </gap>
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"#)
}
