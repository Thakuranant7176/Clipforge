export type Platform = "youtube" | "twitch" | "local";
export type AnalysisMode = "best-moments" | "streamer-reactions";
export type OutputAspectRatio = "vertical" | "horizontal";

export type SourceStatus =
  | "media-required"
  | "media-linked"
  | "media-missing"
  | "queued"
  | "analyzing"
  | "analyzed"
  | "waiting-for-processor"
  | "blocked";

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled" | "waiting-for-processor";

export type CandidateStatus =
  | "awaiting-analysis"
  | "saved"
  | "approved"
  | "rejected"
  | "rendering"
  | "rendered"
  | "export-planned";

export type Priority = "Normal" | "High" | "Critical";
export type RegionKind = "facecam" | "gameplay";

export interface ParsedSource {
  platform: Platform;
  videoId: string;
  canonicalUrl: string;
  label: string;
}

export interface ParseFailure {
  message: string;
}

export type ParseResult =
  | { ok: true; value: ParsedSource }
  | { ok: false; error: ParseFailure };

export interface MetadataLookupResult {
  state: "credentials-needed" | "not-configured";
  message: string;
  officialPath: string;
}

export interface MetadataConnector {
  platform: Platform;
  lookup(source: ParsedSource): Promise<MetadataLookupResult>;
}

export const getMetadataPlaceholder = (platform: Platform): MetadataLookupResult => {
  if (platform === "local") {
    return {
      state: "not-configured",
      message: "Local file source. Metadata comes from FFprobe on the selected video.",
      officialPath: "No platform connector is needed for a local video.",
    };
  }
  const isYouTube = platform === "youtube";
  return {
    state: "not-configured",
    message: isYouTube
      ? "YouTube metadata is not configured. Add an official Data API connector before lookup."
      : "Twitch metadata is not configured. Add an official Helix connector before lookup.",
    officialPath: isYouTube
      ? "Use YouTube Studio to download media you are authorized to use, then import it here."
      : "Use Twitch Video Producer to download media you are authorized to use, then import it here.",
  };
};

export const metadataConnectors: Record<Platform, MetadataConnector> = {
  youtube: {
    platform: "youtube",
    lookup: async () => getMetadataPlaceholder("youtube"),
  },
  twitch: {
    platform: "twitch",
    lookup: async () => getMetadataPlaceholder("twitch"),
  },
  local: {
    platform: "local",
    lookup: async () => getMetadataPlaceholder("local"),
  },
};

export interface NormalizedRegion {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface RegionProfile {
  facecam: NormalizedRegion;
  gameplay: NormalizedRegion;
  gameplayMode: "cover" | "fit-blurred";
}

export interface AuthorizedMedia {
  filePath: string;
  fileName: string;
  mimeType: string;
  sizeBytes: number;
  selectedAt: string;
  authorizationNote: string;
  durationSeconds?: number;
  width?: number;
  height?: number;
  videoCodec?: string;
  audioCodec?: string;
  fps?: number;
  bitRate?: number;
  previewFrame?: string; // base64 Data URL for Region Studio background
}

export interface StreamerProfile {
  id: string;
  name: string;
  folderName: string;
  storageRoot: string;
  notes: string;
  regionProfile: RegionProfile;
  createdAt: string;
}

export interface ClipArchive { folder: string; creator: string; startedAt: string; sessionId: string }

export interface SourceLink {
  archive?: ClipArchive;
  id: string;
  rawUrl: string;
  canonicalUrl: string;
  platform: Platform;
  videoId: string;
  label: string;
  analysisMode: AnalysisMode;
  streamerId: string | null;
  status: SourceStatus;
  metadata: MetadataLookupResult;
  media: AuthorizedMedia | null;
  regionProfile: RegionProfile;
  addedAt: string;
}

export interface DetectionWeight {
  name: string;
  value: number;
  enabled?: boolean;
}

export interface DetectionSettings {
  threshold: number;
  priority: Priority;
  weights: DetectionWeight[];
}

export interface ProcessingJob {
  id: string;
  sourceId: string;
  streamerId: string | null;
  status: JobStatus;
  createdAt: string;
  settingsSnapshot: DetectionSettings;
  regionSnapshot: RegionProfile;
  inputDescription: string;
}

export interface SignalBreakdown {
  voiceIntensity: number;
  facialExpression: number | null;
  chatReaction: number | null;
  gameplayEvent: number | null;
  twitchClipsDensity?: number | null;
  evidenceCoverage?: number;
  confidence?: "High" | "Medium" | "Low";
}

export interface Candidate {
  id: string;
  sourceId: string;
  jobId: string | null;
  title: string;
  inSeconds: number;
  outSeconds: number;
  peakSeconds?: number;
  score: number | null;
  priority: Priority;
  status: CandidateStatus;
  createdAt: string;
  note: string;
  signals?: SignalBreakdown;
  evidenceCoverage?: number;
  confidence?: "High" | "Medium" | "Low";
  previewFrame?: string;
  outputPath?: string;
  cleanOutputPath?: string;
  packageDir?: string;
  fcpxmlPath?: string;
  isMissingFile?: boolean;
}

export interface SystemStatus {
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  ffmpeg_path: string | null;
  ffprobe_path: string | null;
  storage_root: string;
  sidecar_healthy: boolean;
  sidecar_port?: number;
  sidecar_managed?: boolean;
  sqlite_path?: string;
}

export interface WorkspaceState {
  storageRoot: string;
  profiles: StreamerProfile[];
  sources: SourceLink[];
  jobs: ProcessingJob[];
  candidates: Candidate[];
  settings: DetectionSettings;
}

export const INITIAL_WEIGHTS: DetectionWeight[] = [
  { name: "Streamer voice intensity", value: 30 },
  { name: "Facial expression", value: 25 },
  { name: "Chat reaction", value: 25 },
  { name: "Gameplay event", value: 20 },
];

export const DEFAULT_SETTINGS: DetectionSettings = {
  threshold: 78,
  priority: "High",
  weights: INITIAL_WEIGHTS,
};

// The source-specific `Clip/` folder is created beneath this parent root.
export const DEFAULT_STORAGE_ROOT = "~/Clips";

export const createDefaultRegionProfile = (): RegionProfile => ({
  facecam: { x: 0.67, y: 0.04, width: 0.29, height: 0.28 },
  gameplay: { x: 0.04, y: 0.36, width: 0.92, height: 0.58 },
  gameplayMode: "cover",
});

export const initialWorkspace = (): WorkspaceState => ({
  storageRoot: DEFAULT_STORAGE_ROOT,
  profiles: [],
  sources: [],
  jobs: [],
  candidates: [],
  settings: {
    ...DEFAULT_SETTINGS,
    weights: DEFAULT_SETTINGS.weights.map((weight) => ({ ...weight })),
  },
});

export const makeId = (prefix: string) =>
  `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

const isYouTubeHost = (hostname: string) =>
  hostname === "youtube.com" ||
  hostname === "www.youtube.com" ||
  hostname === "m.youtube.com" ||
  hostname.endsWith(".youtube.com");

const isTwitchHost = (hostname: string) =>
  hostname === "twitch.tv" || hostname === "www.twitch.tv" || hostname === "m.twitch.tv" || hostname === "clips.twitch.tv";

const hasValidYouTubeId = (value: string | null): value is string =>
  Boolean(value && /^[A-Za-z0-9_-]{6,}$/.test(value));

export function parseSourceUrl(rawUrl: string): ParseResult {
  let url: URL;
  try {
    url = new URL(rawUrl.trim());
  } catch {
    return { ok: false, error: { message: "Enter a complete YouTube or Twitch video, clip, or live-channel URL." } };
  }

  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return { ok: false, error: { message: "Only http and https URLs can be added." } };
  }

  const hostname = url.hostname.toLowerCase();
  if (hostname === "youtu.be") {
    const id = url.pathname.split("/").filter(Boolean)[0] ?? null;
    if (!hasValidYouTubeId(id)) {
      return { ok: false, error: { message: "That shortened YouTube link does not contain a valid video ID." } };
    }
    return {
      ok: true,
      value: {
        platform: "youtube",
        videoId: id,
        canonicalUrl: `https://www.youtube.com/watch?v=${id}`,
        label: `YouTube video ${id}`,
      },
    };
  }

  if (isYouTubeHost(hostname)) {
    const parts = url.pathname.split("/").filter(Boolean);
    const first = parts[0];
    const isLiveChannelPath = parts[parts.length - 1] === "live";
    if (isLiveChannelPath) {
      let channelPath: string | null = null;
      if (parts.length === 2 && first.startsWith("@")) {
        channelPath = first;
      } else if (parts.length === 3 && ["channel", "c", "user"].includes(first)) {
        channelPath = `${first}/${parts[1]}`;
      }
      const channelId = channelPath?.slice(channelPath.lastIndexOf("/") + 1).replace(/^@/, "");
      if (!channelPath || !channelId || !/^[A-Za-z0-9._-]{3,64}$/.test(channelId)) {
        return { ok: false, error: { message: "That YouTube live-channel URL has an invalid channel handle." } };
      }
      return {
        ok: true,
        value: {
          platform: "youtube",
          videoId: `channel:${channelPath.toLowerCase()}`,
          canonicalUrl: `https://www.youtube.com/${channelPath}/live`,
          label: `YouTube live channel ${channelId.startsWith("UC") ? channelId : `@${channelId}`}`,
        },
      };
    }
    const id =
      url.searchParams.get("v") ??
      (["shorts", "live", "embed", "v"].includes(first) ? parts[1] ?? null : null);
    if (!hasValidYouTubeId(id)) {
      return {
        ok: false,
        error: {
          message:
            "Use a YouTube watch, youtu.be, /live, /shorts, or /embed URL with a video ID.",
        },
      };
    }
    return {
      ok: true,
      value: {
        platform: "youtube",
        videoId: id as string,
        canonicalUrl: `https://www.youtube.com/watch?v=${id}`,
        label: `YouTube video ${id}`,
      },
    };
  }

  if (isTwitchHost(hostname)) {
    const parts = url.pathname.split("/").filter(Boolean);
    const isVideosPath = parts[0] === "videos";
    const isChannelVodPath = parts.length >= 3 && parts[1] === "v";
    const isClipHost = hostname === "clips.twitch.tv";
    const isChannelClipPath = parts.length >= 3 && parts[1] === "clip";
    const reservedTwitchPaths = new Set([
      "clip", "clips", "downloads", "directory", "settings", "inventory", "subscriptions", "wallet", "search", "jobs", "p", "user", "videos", "v",
    ]);
    const isLiveChannelPath = hostname !== "clips.twitch.tv" && parts.length === 1 && !reservedTwitchPaths.has(parts[0].toLowerCase());
    if (isLiveChannelPath) {
      const channel = parts[0];
      if (!/^[A-Za-z0-9_]{4,25}$/.test(channel)) {
        return { ok: false, error: { message: "That Twitch live-channel URL has an invalid channel name." } };
      }
      return {
        ok: true,
        value: {
          platform: "twitch",
          videoId: `channel:${channel.toLowerCase()}`,
          canonicalUrl: `https://www.twitch.tv/${channel}`,
          label: `Twitch live channel ${channel}`,
        },
      };
    }
    const id = isVideosPath ? parts[1] : isChannelVodPath ? parts[2] : isClipHost ? parts[0] : isChannelClipPath ? parts[2] : null;
    if (!id || (!/^\d+$/.test(id) && !/^[A-Za-z0-9_-]{4,}$/.test(id))) {
      return {
        ok: false,
        error: {
          message: "Use a Twitch live-channel, VOD, or clip URL.",
        },
      };
    }
    const isClip = isClipHost || isChannelClipPath;
    return {
      ok: true,
      value: {
        platform: "twitch",
        videoId: id,
        canonicalUrl: isClip ? `https://clips.twitch.tv/${id}` : `https://www.twitch.tv/videos/${id}`,
        label: isClip ? `Twitch clip ${id}` : `Twitch VOD ${id}`,
      },
    };
  }

  return { ok: false, error: { message: "ClipForge currently accepts YouTube and Twitch video, clip, and live-channel links only." } };
}

export const sameSource = (first: SourceLink, second: ParsedSource) =>
  first.platform === second.platform && first.videoId === second.videoId;

export const sourceStatusLabel = (status: SourceStatus) => {
  const labels: Record<SourceStatus, string> = {
    "media-required": "Media required",
    "media-linked": "Media linked",
    "media-missing": "Media missing (Relink file)",
    queued: "Queued",
    analyzing: "Analyzing media...",
    analyzed: "Analyzed",
    "waiting-for-processor": "Waiting for processor",
    blocked: "Blocked",
  };
  return labels[status] ?? status;
};

export const candidateStatusLabel = (status: CandidateStatus) => {
  const labels: Record<CandidateStatus, string> = {
    "awaiting-analysis": "Awaiting analysis",
    saved: "Saved for review",
    approved: "Approved",
    rejected: "Rejected",
    rendering: "Rendering 9:16 clip...",
    rendered: "Rendered & DaVinci ready",
    "export-planned": "Export planned",
  };
  return labels[status] ?? status;
};

export const clampRegion = (region: NormalizedRegion): NormalizedRegion => {
  const width = Math.min(1, Math.max(0.05, region.width));
  const height = Math.min(1, Math.max(0.05, region.height));
  return {
    width,
    height,
    x: Math.min(1 - width, Math.max(0, region.x)),
    y: Math.min(1 - height, Math.max(0, region.y)),
  };
};

export const formatBytes = (size: number) => {
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
};

export const formatTimecode = (seconds: number) => {
  const safeSeconds = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(safeSeconds / 60)
    .toString()
    .padStart(2, "0");
  const remainder = (safeSeconds % 60).toString().padStart(2, "0");
  return `00:${minutes}:${remainder}`;
};
