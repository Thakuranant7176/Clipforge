use std::fs;
use crate::models::StreamerFolderInfo;
use crate::system::resolve_path;

pub fn slugify(text: &str, max_len: usize) -> String {
    let mut slug = String::new();
    let mut last_dash = false;

    for ch in text.chars() {
        if ch.is_ascii_alphanumeric() {
            slug.push(ch.to_ascii_lowercase());
            last_dash = false;
        } else if !last_dash && !slug.is_empty() {
            slug.push('-');
            last_dash = true;
        }
    }

    let trimmed = slug.trim_matches('-');
    let end = trimmed.len().min(max_len);
    let mut result = trimmed[..end].trim_matches('-').to_string();
    if result.is_empty() {
        result = "unknown".to_string();
    }
    result
}

pub fn streamer_folder_name(display_name: &str) -> String {
    let bad_chars = ['<', '>', ':', '"', '/', '\\', '|', '?', '*'];
    let cleaned: String = display_name
        .chars()
        .filter(|c| !bad_chars.contains(c) && !c.is_control())
        .collect();

    let parts: Vec<&str> = cleaned.split_whitespace().filter(|s| !s.is_empty()).collect();
    if parts.is_empty() {
        return "Streamer".to_string();
    }

    let mut name = if parts.len() == 1 {
        parts[0].to_string()
    } else {
        parts
            .into_iter()
            .map(|p| {
                let mut chars = p.chars();
                match chars.next() {
                    None => String::new(),
                    Some(first) => first.to_uppercase().collect::<String>() + chars.as_str(),
                }
            })
            .collect::<String>()
    };

    if name.len() > 64 {
        name = name.chars().take(64).collect();
    }

    let trimmed = name.trim_matches(|c| c == '.' || c == ' ');
    if trimmed.is_empty() || trimmed == "." || trimmed == ".." {
        "Streamer".to_string()
    } else {
        trimmed.to_string()
    }
}

pub fn ensure_streamer_folders(
    storage_root: &str,
    streamer_display_name: &str,
) -> Result<StreamerFolderInfo, String> {
    let base_root = resolve_path(storage_root);
    fs::create_dir_all(&base_root).map_err(|e| format!("Failed to create storage root: {}", e))?;
    let base_name = streamer_folder_name(streamer_display_name);
    let normalized_display = streamer_display_name.trim().to_lowercase();
    let mut folder_name = base_name.clone();
    let mut suffix = 2_u32;

    loop {
        let candidate_root = base_root.join(&folder_name);
        if !candidate_root.exists() {
            break;
        }

        let identity_file = candidate_root.join("Metadata").join("streamer_identity.txt");
        let same_streamer = fs::read_to_string(identity_file)
            .ok()
            .map(|saved| saved.trim().to_lowercase() == normalized_display)
            .unwrap_or(false);
        if same_streamer {
            break;
        }

        folder_name = format!("{}-{}", base_name, suffix);
        suffix += 1;
    }

    let streamer_root = base_root.join(&folder_name);
    let candidates_path = streamer_root.join("Candidates");
    let exports_path = streamer_root.join("Exports");
    let davinci_path = streamer_root.join("DaVinci");
    let metadata_path = streamer_root.join("Metadata");

    fs::create_dir_all(&candidates_path).map_err(|e| format!("Failed to create Candidates dir: {}", e))?;
    fs::create_dir_all(&exports_path).map_err(|e| format!("Failed to create Exports dir: {}", e))?;
    fs::create_dir_all(&davinci_path).map_err(|e| format!("Failed to create DaVinci dir: {}", e))?;
    fs::create_dir_all(&metadata_path).map_err(|e| format!("Failed to create Metadata dir: {}", e))?;
    fs::write(metadata_path.join("streamer_identity.txt"), streamer_display_name.trim())
        .map_err(|e| format!("Failed to write streamer identity: {}", e))?;

    Ok(StreamerFolderInfo {
        streamer_name: streamer_display_name.to_string(),
        folder_name,
        root_path: streamer_root.to_string_lossy().to_string(),
        candidates_path: candidates_path.to_string_lossy().to_string(),
        exports_path: exports_path.to_string_lossy().to_string(),
        davinci_path: davinci_path.to_string_lossy().to_string(),
        metadata_path: metadata_path.to_string_lossy().to_string(),
    })
}

#[derive(Debug, Clone, serde::Serialize)]
pub struct SourceClipFolders {
    pub root_path: String,
    pub exports_path: String,
    pub davinci_path: String,
    pub metadata_path: String,
}

/// Every input source receives one stable local project folder:
/// `<storage root>/Clip/<sanitized-label>-<source-id>/`.
/// This deliberately groups every rendered clip and its editable handoff files
/// by the original video rather than by streamer profile.
pub fn ensure_source_clip_folders(
    storage_root: &str,
    source_label: &str,
    source_id: &str,
) -> Result<SourceClipFolders, String> {
    let base_root = resolve_path(storage_root).join("Clip");
    let stable_id = slugify(source_id, 18);
    let folder_name = format!("{}-{}", slugify(source_label, 48), stable_id);
    let root = base_root.join(folder_name);
    let exports = root.join("Exports");
    let davinci = root.join("DaVinci");
    let metadata = root.join("Metadata");
    let candidates = root.join("Candidates");

    for path in [&exports, &davinci, &metadata, &candidates] {
        fs::create_dir_all(path).map_err(|e| format!("Failed to create Clip folder: {}", e))?;
    }

    fs::write(
        metadata.join("source_identity.txt"),
        format!("source_id={}\nlabel={}\n", source_id, source_label),
    )
    .map_err(|e| format!("Failed to write Clip source metadata: {}", e))?;

    Ok(SourceClipFolders {
        root_path: root.to_string_lossy().to_string(),
        exports_path: exports.to_string_lossy().to_string(),
        davinci_path: davinci.to_string_lossy().to_string(),
        metadata_path: metadata.to_string_lossy().to_string(),
    })
}

pub fn generate_clip_filename(
    streamer: &str,
    category: &str,
    date_iso: &str,
    sequence: u32,
    ext: &str,
) -> String {
    let s_slug = slugify(streamer, 30);
    let c_slug = slugify(category, 20);
    format!("{}_{}_{}_{:03}.{}", s_slug, c_slug, date_iso, sequence, ext.trim_start_matches('.'))
}

/// Destination is allocated once, then stored with the source, never recomputed at export.
pub fn prepare_clip_archive(storage_root: &str, creator: &str, identity: &str, started_at: &str) -> Result<String, String> {
    let day = started_at.get(..10).ok_or("Missing source start date")?;
    if day.len() != 10 || !day.chars().enumerate().all(|(i,c)| if i==4 || i==7 {c=='-'} else {c.is_ascii_digit()}) { return Err("Invalid source start date".into()); }
    // Stable identity suffix avoids collisions between creators with equal display names.
    let hash = identity.as_bytes().iter().fold(14695981039346656037_u64, |hash, byte| (hash ^ (*byte as u64)).wrapping_mul(1099511628211));
    let identity = format!("{hash:016x}");
    let root = resolve_path(storage_root).join(day).join(format!("{}--{}", streamer_folder_name(creator), identity));
    fs::create_dir_all(&root).map_err(|e| e.to_string())?;
    Ok(root.to_string_lossy().into_owned())
}

pub fn ensure_archive_folders(folder: &str, session: &str) -> Result<SourceClipFolders, String> {
    let root = std::path::PathBuf::from(folder);
    if !root.is_absolute() || session.is_empty() { return Err("Missing saved stream destination".into()); }
    let session_root = root.join(".sessions").join(slugify(session, 120));
    let davinci = session_root.join("DaVinci");
    let metadata = session_root.join("Metadata");
    for path in [&root, &davinci, &metadata] { fs::create_dir_all(path).map_err(|e| e.to_string())?; }
    Ok(SourceClipFolders { root_path: root.to_string_lossy().into_owned(), exports_path: root.to_string_lossy().into_owned(), davinci_path: davinci.to_string_lossy().into_owned(), metadata_path: metadata.to_string_lossy().into_owned() })
}
