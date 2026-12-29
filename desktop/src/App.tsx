import {MusicSettings} from './Music';
import Creative from './Creative';
import LocalModels from './LocalModels';
import CreatorBrowser from './CreatorBrowser';
import Social from './Social';
import Upload from './Upload';
import ExpertSettings from './ExpertSettings';
import ModelSetup, {useSetup} from "./ModelSetup";
import StudioClips from './StudioClips';
import ModelLab from './ModelLab';
import SystemHealth from './SystemHealth';
import ProcessingQueue from "./ProcessingQueue";
import QualityReview from "./QualityReview";
import QualityControl from "./QualityControl";
import LiveCapture, { LiveChunk } from "./LiveCapture";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { open as openFileDialog } from "@tauri-apps/plugin-dialog";
import {
  Candidate,
  CandidateStatus,
  AnalysisMode,
  DetectionSettings,
  NormalizedRegion,
  Platform,
  OutputAspectRatio,
  Priority,
  RegionKind,
  RegionProfile,
  SourceLink,
  StreamerProfile,
  SystemStatus,
  WorkspaceState,
  candidateStatusLabel,
  clampRegion,
  createDefaultRegionProfile,
  formatBytes,
  formatTimecode,
  getMetadataPlaceholder,
  initialWorkspace,
  makeId,
  parseSourceUrl,
  sameSource,
  sourceStatusLabel,
} from "./clipforge";
import "./App.css";
import "./Studio.css";
import "./Workspace.css";
import {motion} from 'motion/react';
import {LearningPanel} from './Preferences';
import {Icon,Mark} from "./StudioIcons";

type Tab = "Models" | "Model Lab" | "System Health" | "Processing Queue" | "Quality Control" | "Dashboard" | "Stream Monitor" | "Region Studio" | "Clip Library" | "Social" | "Music" | "Upload" | "Trends" | "Settings";

interface RustMediaMetadata {
  path: string;
  file_name: string;
  size_bytes: number;
  duration_seconds: number;
  width: number;
  height: number;
  format_name: string;
  video_codec: string;
  audio_codec: string;
  fps: number;
  bit_rate: number;
}

interface RustCandidateResult {
  id: string;
  source_id: string;
  title: string;
  in_seconds: number;
  out_seconds: number;
  peak_seconds: number;
  score: number;
  priority: string;
  signals: {
    voice_intensity: number;
    facial_expression?: number;
    chat_reaction?: number;
    gameplay_event?: number;
    twitch_clips_density?: number;
    evidence_coverage: number;
    confidence: string;
  };
  explanation: string;
  preview_frame?: string;
}

interface RustRenderResponse {
  success: boolean;
  output_path: string;
  clean_output_path: string;
  package_dir: string;
  timeline_fcpxml_path: string;
  subtitles_ass_path: string;
  subtitles_srt_path: string;
  duration_seconds: number;
  word_count: number;
}

interface DbWorkspaceResponse {
  settings?: DetectionSettings | null;
  storage_root?: string | null;
  streamers: Array<{
    id: string;
    name: string;
    folder_name: string;
    storage_root: string;
    notes?: string;
    facecam_x?: number;
    facecam_y?: number;
    facecam_w?: number;
    facecam_h?: number;
    gameplay_x?: number;
    gameplay_y?: number;
    gameplay_w?: number;
    gameplay_h?: number;
    gameplay_mode?: "cover" | "fit-blurred";
    created_at?: string;
  }>;
  sources: Array<{
    id: string;
    raw_url: string;
    canonical_url: string;
    platform: Platform;
    video_id: string;
    label: string;
    analysis_mode?: AnalysisMode;
    region_profile?: string | null;
    archive?: string | null;
    streamer_id?: string;
    status: string;
    file_path?: string;
    file_name?: string;
    size_bytes?: number;
    duration_seconds?: number;
    width?: number;
    height?: number;
    video_codec?: string;
    audio_codec?: string;
    fps?: number;
    bit_rate?: number;
    preview_frame?: string;
    added_at?: string;
  }>;
  candidates: Array<{
    id: string;
    source_id: string;
    job_id?: string;
    title: string;
    in_seconds: number;
    out_seconds: number;
    peak_seconds?: number;
    score: number;
    priority: Priority;
    status: CandidateStatus;
    voice_score?: number;
    facial_score?: number;
    gameplay_score?: number;
    chat_score?: number;
    evidence_coverage?: number;
    note?: string;
    preview_frame?: string;
    output_path?: string;
    clean_output_path?: string;
    package_dir?: string;
    fcpxml_path?: string;
    created_at?: string;
  }>;
}

const WORKSPACE_STORAGE_KEY = "clipforge-workspace-v1";
const mainTabs = ["Dashboard", "Clip Library", "Processing Queue", "Music", "Upload", "Social", "Settings"] as const satisfies readonly Tab[];
const advancedTabs: Tab[] = ["Stream Monitor", "Region Studio", "Quality Control", "Model Lab", "System Health"];
const tabNames: Record<Tab,string> = {Models:"Models",Dashboard:"Create", "Clip Library":"My clips", "Processing Queue":"Activity", Music:"Music", Upload:"Upload", Trends:"Trends", Social:"Social", Settings:"Settings", "Stream Monitor":"Manual workspace", "Region Studio":"Saved camera areas", "Quality Control":"Highlight selection", "Model Lab":"Model Lab", "System Health":"System & storage"};

const readWorkspace = (): WorkspaceState => {
  const fallback = initialWorkspace();
  try {
    const stored = window.localStorage.getItem(WORKSPACE_STORAGE_KEY);
    if (!stored) return fallback;
    const parsed = JSON.parse(stored) as Partial<WorkspaceState>;
    return {
      ...fallback,
      ...parsed,
      storageRoot:
        parsed.storageRoot === "~/Movies/ClipForge/Streamers"
          ? fallback.storageRoot
          : typeof parsed.storageRoot === "string"
            ? parsed.storageRoot
            : fallback.storageRoot,
      profiles: Array.isArray(parsed.profiles) ? parsed.profiles : [],
      sources: Array.isArray(parsed.sources)
        ? parsed.sources.map((source) => ({ ...source, analysisMode: source.analysisMode ?? "best-moments" }))
        : [],
      jobs: Array.isArray(parsed.jobs) ? parsed.jobs : [],
      candidates: Array.isArray(parsed.candidates) ? parsed.candidates : [],
      settings: {
        ...fallback.settings,
        ...(parsed.settings ?? {}),
        weights: Array.isArray(parsed.settings?.weights)
          ? parsed.settings.weights
          : fallback.settings.weights,
      },
    };
  } catch {
    return fallback;
  }
};

function readRegions(value: string | null | undefined, fallback: RegionProfile): RegionProfile {
  try {
    const profile = JSON.parse(value ?? "null") as RegionProfile | null;
    if (!profile || ![profile.facecam, profile.gameplay].every(region =>
      region && [region.x, region.y, region.width, region.height].every(Number.isFinite))) return fallback;
    return {
      facecam: clampRegion(profile.facecam),
      gameplay: clampRegion(profile.gameplay),
      gameplayMode: profile.gameplayMode === "fit-blurred" ? "fit-blurred" : "cover",
    };
  } catch {
    return fallback;
  }
}

const platformLabel = (platform: Platform) =>
  platform === "youtube" ? "YouTube" : platform === "twitch" ? "Twitch" : "Local video";
const platformClass = (platform: Platform) =>
  platform === "youtube" ? "platform-youtube" : platform === "twitch" ? "platform-twitch" : "platform-local";
const sourceForCandidate = (candidate: Candidate, sources: SourceLink[]) =>
  sources.find((source) => source.id === candidate.sourceId);

function App() {
  const [workspace, setWorkspace] = useState<WorkspaceState>(readWorkspace);
  const [tab, setTab] = useState<Tab>("Dashboard");
  const [intakeUrl, setIntakeUrl] = useState("");
  const [intakeError, setIntakeError] = useState("");
  const [notice, setNotice] = useState("");
  const [activeSourceId, setActiveSourceId] = useState<string | null>(null);
  const [newProfileName, setNewProfileName] = useState("");
  const [newProfileNotes, setNewProfileNotes] = useState("");

  const [aiPrompt, setAiPrompt] = useState(
    "Explain how ClipForge can identify an exciting streamer reaction."
  );
  const [aiResponse, setAiResponse] = useState("");
  const [aiBusy, setAiBusy] = useState(false);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [isProcessingSourceId, setIsProcessingSourceId] = useState<string | null>(null);
  const [renderingCandidateId, setRenderingCandidateId] = useState<string | null>(null);

  // Sync to local storage
  useEffect(() => {
    try {
      // Preview frames already live in the native database and quickly exceed WebKit's quota.
      const backup = JSON.stringify(workspace, (key, value) => key === "previewFrame" ? undefined : value);
      window.localStorage.setItem(WORKSPACE_STORAGE_KEY, backup);
    } catch (error) {
      console.warn("Could not write the browser workspace backup:", error);
    }
  }, [workspace]);

  // SQLite DB initialization and workspace hydration on startup
  useEffect(() => {
    async function initWorkspaceData() {
      try {
        await invoke("db_init");
        const dbData = await invoke<DbWorkspaceResponse>("db_load_workspace");

        if (dbData && (dbData.sources.length > 0 || dbData.streamers.length > 0 || dbData.candidates.length > 0 || dbData.settings || dbData.storage_root)) {
          const profiles: StreamerProfile[] = dbData.streamers.map((s) => ({
            id: s.id,
            name: s.name,
            folderName: s.folder_name,
            storageRoot: s.storage_root,
            notes: s.notes || "",
            regionProfile: {
              facecam: {
                x: s.facecam_x ?? 0.67,
                y: s.facecam_y ?? 0.04,
                width: s.facecam_w ?? 0.29,
                height: s.facecam_h ?? 0.28,
              },
              gameplay: {
                x: s.gameplay_x ?? 0.04,
                y: s.gameplay_y ?? 0.36,
                width: s.gameplay_w ?? 0.92,
                height: s.gameplay_h ?? 0.58,
              },
              gameplayMode: s.gameplay_mode || "cover",
            },
            createdAt: s.created_at || new Date().toISOString(),
          }));

          const sources: SourceLink[] = dbData.sources.map((src) => {
            const assignedProfile = profiles.find((p) => p.id === src.streamer_id);
            return {
              id: src.id,
              rawUrl: src.raw_url,
              canonicalUrl: src.canonical_url,
              platform: src.platform,
              videoId: src.video_id,
              label: src.label,
              analysisMode: src.analysis_mode === "streamer-reactions" ? "streamer-reactions" : "best-moments",
              streamerId: src.streamer_id || null,
              status: src.status as SourceLink["status"],
              metadata: getMetadataPlaceholder(src.platform),
              media: src.file_path
                ? {
                    filePath: src.file_path,
                    fileName: src.file_name || "",
                    mimeType: `video/${src.video_codec || "mp4"}`,
                    sizeBytes: src.size_bytes || 0,
                    durationSeconds: src.duration_seconds || 0,
                    width: src.width || 1920,
                    height: src.height || 1080,
                    videoCodec: src.video_codec || "",
                    audioCodec: src.audio_codec || "",
                    fps: src.fps || 30.0,
                    bitRate: src.bit_rate || 0,
                    previewFrame: src.preview_frame || undefined,
                    selectedAt: src.added_at || new Date().toISOString(),
                    authorizationNote: "Authorized media loaded from local database.",
                  }
                : null,
              archive: src.archive ? JSON.parse(src.archive) : undefined,
              regionProfile: readRegions(src.region_profile, assignedProfile?.regionProfile ?? createDefaultRegionProfile()),
              addedAt: src.added_at || new Date().toISOString(),
            };
          });

          const candidates: Candidate[] = dbData.candidates.map((c) => {
            const evidenceCoverage = c.evidence_coverage ?? 0;
            const confidence = evidenceCoverage >= 75 ? "High" : evidenceCoverage >= 50 ? "Medium" : "Low";
            return {
              id: c.id,
              sourceId: c.source_id,
              jobId: c.job_id || null,
              title: c.title,
              inSeconds: c.in_seconds,
              outSeconds: c.out_seconds,
              peakSeconds: c.peak_seconds,
              score: c.id.startsWith("manual-") ? null : c.score,
              priority: c.priority,
              status: c.status,
              createdAt: c.created_at || new Date().toISOString(),
              note: c.note || "",
              signals: c.id.startsWith("manual-") ? undefined : {
                voiceIntensity: c.voice_score || 0,
                facialExpression: c.facial_score !== null && c.facial_score !== undefined ? c.facial_score : null,
                gameplayEvent: c.gameplay_score !== null && c.gameplay_score !== undefined ? c.gameplay_score : null,
                chatReaction: c.chat_score !== null && c.chat_score !== undefined ? c.chat_score : null,
                evidenceCoverage,
                confidence,
              },
              evidenceCoverage: c.id.startsWith("manual-") ? undefined : evidenceCoverage,
              confidence: c.id.startsWith("manual-") ? undefined : confidence,
              previewFrame: c.preview_frame || undefined,
              outputPath: c.output_path || undefined,
              cleanOutputPath: c.clean_output_path || undefined,
              packageDir: c.package_dir || undefined,
              fcpxmlPath: c.fcpxml_path || undefined,
            };
          });

          setWorkspace((current) => ({
            ...current,
            profiles: profiles.length > 0 ? profiles : current.profiles,
            sources: sources.length > 0 ? sources : current.sources,
            candidates: candidates.length > 0 ? candidates : current.candidates,
            settings: dbData.settings ?? current.settings,
            storageRoot: dbData.storage_root ?? current.storageRoot,
          }));
        }
      } catch (err) {
        console.warn("Could not hydrate workspace from SQLite:", err);
      }
    }

    initWorkspaceData();
  }, []);

  const setup=useSetup(systemStatus?.sidecar_port);
  const [reduceMotion,reduce]=useState(()=>matchMedia('(prefers-reduced-motion: reduce)').matches);
  useEffect(()=>{
    const media=matchMedia('(prefers-reduced-motion: reduce)');
    const update=()=>reduce(media.matches);
    media.addEventListener('change',update);
    return()=>media.removeEventListener('change',update);
  },[]);
  const [palette,setPalette]=useState(()=>localStorage.getItem('clipforge-palette')||'Royal blue');
  useEffect(()=>{document.documentElement.dataset.palette=palette;localStorage.setItem('clipforge-palette',palette);},[palette]);
  const [theme,setTheme]=useState(()=>localStorage.getItem('clipforge-theme')||'system');
  useEffect(()=>{
    const query=window.matchMedia('(prefers-color-scheme: dark)');
    const apply=()=>{document.documentElement.dataset.theme=theme==='system'?(query.matches?'dark':'light'):theme;};
    localStorage.setItem('clipforge-theme',theme);apply();
    query.addEventListener('change',apply);
    return()=>query.removeEventListener('change',apply);
  },[theme]);
  const aiStatus=setup.ready?'Connected':setup.offline?'Offline':'Loading';
  function connectEngine(){
    void invoke<SystemStatus>("check_system_status").then(setSystemStatus).catch(e=>setNotice(String(e)));
  }
  useEffect(connectEngine,[]);

  // Proactive file existence check for all imported media
  useEffect(() => {
    async function verifyMediaFiles() {
      let anyChanged = false;
      const updatedSources = await Promise.all(
        workspace.sources.map(async (source) => {
          if (!source.media?.filePath) return source;
          try {
            const exists = await invoke<boolean>("verify_file_exists", {
              filePath: source.media.filePath,
            });
            if (!exists && source.status !== "media-missing") {
              anyChanged = true;
              return { ...source, status: "media-missing" as const };
            } else if (exists && source.status === "media-missing") {
              anyChanged = true;
              return { ...source, status: "media-linked" as const };
            }
          } catch {
            // Ignore error
          }
          return source;
        })
      );

      if (anyChanged) {
        setWorkspace((current) => ({
          ...current,
          sources: updatedSources,
          candidates: current.candidates.map((c) => {
            const src = updatedSources.find((s) => s.id === c.sourceId);
            return { ...c, isMissingFile: src?.status === "media-missing" };
          }),
        }));
      }
    }

    if (workspace.sources.length > 0) {
      verifyMediaFiles();
    }
  }, [workspace.sources.length, tab]);

  useEffect(() => {
    if (!activeSourceId && workspace.sources[0]) setActiveSourceId(workspace.sources[0].id);
    if (activeSourceId && !workspace.sources.some((source) => source.id === activeSourceId)) {
      setActiveSourceId(workspace.sources[0]?.id ?? null);
    }
  }, [activeSourceId, workspace.sources]);

  const activeSource = useMemo(
    () => workspace.sources.find((source) => source.id === activeSourceId) ?? null,
    [activeSourceId, workspace.sources]
  );
  const activeProfile = useMemo(
    () => workspace.profiles.find((profile) => profile.id === activeSource?.streamerId) ?? null,
    [activeSource?.streamerId, workspace.profiles]
  );

  const updateWorkspace = (updater: (current: WorkspaceState) => WorkspaceState) => {
    setWorkspace((current) => updater(current));
  };

  const [liveQueue, setLiveQueue] = useState<string[]>([]);
  const ingestLiveChunk = async (chunk: LiveChunk, title: string, url: string) => {
    if (workspace.sources.some(source => source.id === chunk.id)) return;
    const meta = await invoke<RustMediaMetadata>("inspect_media", { filePath: chunk.path });
    const source: SourceLink = {
      archive: chunk.archive,
      id: chunk.id, rawUrl: url, canonicalUrl: url + "#capture=" + chunk.id,
      platform: "local", videoId: chunk.id,
      label: title + " · " + formatTimecode(chunk.start),
      analysisMode: "best-moments", streamerId: null, status: "media-linked",
      metadata: getMetadataPlaceholder("local"), regionProfile: chunk.composed ? {
        facecam: { x: 0, y: 0, width: 1, height: .35 },
        gameplay: { x: 0, y: .35, width: 1, height: .65 }, gameplayMode: "cover",
      } : createDefaultRegionProfile(),
      addedAt: new Date().toISOString(),
      media: {
        filePath: meta.path, fileName: meta.file_name, mimeType: "video/mp4",
        sizeBytes: meta.size_bytes, durationSeconds: meta.duration_seconds,
        width: meta.width, height: meta.height, fps: meta.fps,
        videoCodec: meta.video_codec, audioCodec: meta.audio_codec, bitRate: meta.bit_rate,
        selectedAt: new Date().toISOString(), authorizationNote: "User-started live recording.",
      },
    };
    await invoke("db_save_source", { source });
    setWorkspace(current => ({ ...current, sources: current.sources.some(item => item.id === source.id)
      ? current.sources : [...current.sources, source] }));
    setActiveSourceId(source.id);
    setLiveQueue(current => current.includes(source.id) ? current : [...current, source.id]);
  };
  useEffect(() => {
    if (isProcessingSourceId || liveQueue.length === 0) return;
    const id = liveQueue[0];
    if (!workspace.sources.some(source => source.id === id)) return;
    setLiveQueue(current => current.slice(1));
    void queueProcessing(id);
  }, [liveQueue, isProcessingSourceId, workspace.sources]);

  const addSource = async () => {
    setNotice("");
    const parsed = parseSourceUrl(intakeUrl);
    if (!parsed.ok) {
      setIntakeError(parsed.error.message);
      return;
    }
    if (workspace.sources.filter((source) => source.platform !== "local").length >= 3) {
      setIntakeError("ClipForge accepts at most three source links in this MVP queue.");
      return;
    }
    if (workspace.sources.some((source) => sameSource(source, parsed.value))) {
      setIntakeError("That source is already in the intake queue.");
      return;
    }

    const newSource: SourceLink = {
      id: makeId("source"),
      rawUrl: intakeUrl.trim(),
      canonicalUrl: parsed.value.canonicalUrl,
      platform: parsed.value.platform,
      videoId: parsed.value.videoId,
      label: parsed.value.label,
      analysisMode: "best-moments",
      streamerId: null,
      status: "media-required",
      metadata: getMetadataPlaceholder(parsed.value.platform),
      media: null,
      regionProfile: createDefaultRegionProfile(),
      addedAt: new Date().toISOString(),
    };

    updateWorkspace((current) => ({ ...current, sources: [...current.sources, newSource] }));
    setActiveSourceId(newSource.id);
    setIntakeUrl("");
    setIntakeError("");
    setNotice("Source link added. Download a video you are allowed to use, then import the local file to analyze and render clips.");

    try {
      await invoke("db_save_source", { source: newSource });
    } catch (err) {
      console.warn("Failed to persist source or create its Clip folder:", err);
    }
  };

  const addLocalVideo = async () => {
    setNotice("");
    try {
      const selected = await openFileDialog({
        multiple: false,
        directory: false,
        title: "Open a local video for ClipForge",
        filters: [{ name: "Video Files", extensions: ["mp4", "mov", "mkv", "webm", "m4v"] }],
      });
      if (!selected || typeof selected !== "string") return;

      const meta = await invoke<RustMediaMetadata>("inspect_media", { filePath: selected });
      let previewFrame: string | undefined;
      try {
        previewFrame = await invoke<string>("extract_frame", {
          videoPath: selected,
          timestamp: Math.min(10, Math.max(1, meta.duration_seconds / 4)),
        });
      } catch (error) {
        console.warn("Could not extract a local-video preview frame:", error);
      }

      const source: SourceLink = {
        id: makeId("local"),
        rawUrl: `file://${meta.path}`,
        canonicalUrl: `file://${meta.path}`,
        platform: "local",
        videoId: makeId("video"),
        label: meta.file_name,
        analysisMode: "best-moments",
        streamerId: null,
        status: "media-linked",
        metadata: getMetadataPlaceholder("local"),
        media: {
          filePath: meta.path,
          fileName: meta.file_name,
          mimeType: `video/${meta.format_name}`,
          sizeBytes: meta.size_bytes,
          durationSeconds: meta.duration_seconds,
          width: meta.width,
          height: meta.height,
          videoCodec: meta.video_codec,
          audioCodec: meta.audio_codec,
          fps: meta.fps,
          bitRate: meta.bit_rate,
          previewFrame,
          selectedAt: new Date().toISOString(),
          authorizationNote: "User-selected local video file.",
        },
        regionProfile: createDefaultRegionProfile(),
        addedAt: new Date().toISOString(),
      };

      updateWorkspace((current) => ({ ...current, sources: [...current.sources, source] }));
      setActiveSourceId(source.id);
      await invoke("db_save_source", { source });
      setNotice(`${meta.file_name} is ready. Find moments automatically or choose a time range.`);
    } catch (error) {
      setNotice(`Could not open local video: ${error instanceof Error ? error.message : String(error)}`);
    }
  };

  const removeSource = async (sourceId: string) => {
    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.filter((source) => source.id !== sourceId),
      jobs: current.jobs.filter((job) => job.sourceId !== sourceId),
      candidates: current.candidates.filter((candidate) => candidate.sourceId !== sourceId),
    }));
    try {
      await invoke("db_delete_source", { sourceId });
    } catch (err) {
      console.warn("Failed to remove source from SQLite:", err);
    }
    setNotice("Source removed. Local original media files were preserved.");
  };

  const assignProfile = async (sourceId: string, streamerId: string) => {
    const profile = workspace.profiles.find((item) => item.id === streamerId);
    const source = workspace.sources.find((item) => item.id === sourceId);
    if (!source) return;
    const updatedSource: SourceLink = {
      ...source,
      streamerId: streamerId || null,
      regionProfile: profile ? profile.regionProfile : source.regionProfile,
    };

    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.map((source) => {
        if (source.id === sourceId) {
          return updatedSource;
        }
        return source;
      }),
    }));

    try {
      await invoke("db_save_source", { source: updatedSource });
    } catch (err) {
      console.warn("Failed to update source streamer in SQLite:", err);
    }
  };

  const updateAnalysisMode = async (sourceId: string, analysisMode: AnalysisMode) => {
    const source = workspace.sources.find((item) => item.id === sourceId);
    if (!source) return;
    const updatedSource = { ...source, analysisMode };
    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.map((item) => item.id === sourceId ? updatedSource : item),
    }));
    try {
      await invoke("db_save_source", { source: updatedSource });
    } catch (error) {
      console.warn("Failed to save source analysis mode:", error);
    }
  };

  const chooseAuthorizedMedia = async (sourceId: string) => {
    try {
      const selected = await openFileDialog({
        multiple: false,
        directory: false,
        title: "Select Authorized Creator Media File",
        filters: [
          {
            name: "Video Files",
            extensions: ["mp4", "mov", "mkv", "webm", "m4v"],
          },
        ],
      });

      if (!selected || typeof selected !== "string") {
        return;
      }

      setNotice("Inspecting native video metadata with FFprobe...");

      const meta = await invoke<RustMediaMetadata>("inspect_media", {
        filePath: selected,
      });

      let previewFrame: string | undefined = undefined;
      try {
        const frameTs = Math.min(10.0, Math.max(1.0, meta.duration_seconds / 4.0));
        previewFrame = await invoke<string>("extract_frame", {
          videoPath: selected,
          timestamp: frameTs,
        });
      } catch (frameErr) {
        console.warn("Could not extract initial preview frame:", frameErr);
      }

      const existingSource = workspace.sources.find((source) => source.id === sourceId);
      if (!existingSource) return;
      const updatedSource: SourceLink = {
        ...existingSource,
        status: "media-linked",
        media: {
          filePath: meta.path,
          fileName: meta.file_name,
          mimeType: `video/${meta.format_name}`,
          sizeBytes: meta.size_bytes,
          durationSeconds: meta.duration_seconds,
          width: meta.width,
          height: meta.height,
          videoCodec: meta.video_codec,
          audioCodec: meta.audio_codec,
          fps: meta.fps,
          bitRate: meta.bit_rate,
          previewFrame,
          selectedAt: new Date().toISOString(),
          authorizationNote: "Authorized native local media file verified via FFprobe.",
        },
      };
      updateWorkspace((current) => ({
        ...current,
        sources: current.sources.map((source) => {
          if (source.id === sourceId) {
            return updatedSource;
          }
          return source;
        }),
        candidates: current.candidates.map((c) =>
          c.sourceId === sourceId ? { ...c, isMissingFile: false } : c
        ),
      }));

      try {
        await invoke("db_save_source", { source: updatedSource });
      } catch (err) {
        console.warn("Failed to persist media link to SQLite:", err);
      }

      setNotice(
        `Authorized media linked: ${meta.file_name} (${meta.width}x${meta.height}, ${formatTimecode(meta.duration_seconds)}, ${formatBytes(meta.size_bytes)}). Ready for reaction analysis.`
      );
    } catch (err) {
      setNotice(`Media import failed: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const queueProcessing = async (sourceId: string) => {
    if (isProcessingSourceId !== null) return;
    const source = workspace.sources.find((item) => item.id === sourceId);
    if (!source?.media?.filePath) {
      setNotice("Import an authorized local video before running reaction analysis.");
      return;
    }

    const profile = workspace.profiles.find((item) => item.id === source.streamerId);
    setIsProcessingSourceId(sourceId);
    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.map((item) => item.id === sourceId ? { ...item, status: "analyzing" } : item),
    }));
    setNotice("Analyzing audio energy profile, speech volume surges, and visual reaction moments...");

    try {
      const detectedResults = await invoke<RustCandidateResult[]>("analyze_video_reactions", {
        videoPath: source.media.filePath,
        sourceId: source.id,
        durationSeconds: source.media.durationSeconds ?? 60.0,
        settings: {
          threshold: workspace.settings.threshold,
          priority: workspace.settings.priority,
          // Preserve the creator's enabled/disabled signal choices. The Rust
          // contract defaults missing legacy values to true.
          weights: workspace.settings.weights.map((weight) => ({ ...weight })),
        },
        streamerName: profile?.name ?? null,
        analysisMode: source.analysisMode,
        regionProfile: {
          facecam: source.regionProfile.facecam,
          gameplay: source.regionProfile.gameplay,
          gameplay_mode: source.regionProfile.gameplayMode,
        },
      });
      const analyzedSource: SourceLink = { ...source, status: "analyzed" };
      void invoke("db_save_source", { source: analyzedSource }).catch((err) => {
        console.warn("Failed to persist analyzed source state:", err);
      });

      if (detectedResults.length === 0) {
        updateWorkspace((current) => ({
          ...current,
          sources: current.sources.map((item) => item.id === sourceId ? analyzedSource : item),
        }));
        setNotice(
          "No moments matched these settings. Choose a time range on the dashboard or lower the detection threshold and scan again."
        );
      } else {
        const newCandidates: Candidate[] = detectedResults.map((r) => ({
          id: r.id,
          sourceId: r.source_id,
          jobId: makeId("job"),
          title: r.title,
          inSeconds: r.in_seconds,
          outSeconds: r.out_seconds,
          peakSeconds: r.peak_seconds,
          score: r.score,
          priority: r.priority as Priority,
          status: "saved",
          createdAt: new Date().toISOString(),
          note: r.explanation,
          signals: {
            voiceIntensity: r.signals.voice_intensity,
            facialExpression: r.signals.facial_expression ?? null,
            chatReaction: r.signals.chat_reaction ?? null,
            gameplayEvent: r.signals.gameplay_event ?? null,
            evidenceCoverage: r.signals.evidence_coverage,
            confidence: r.signals.confidence as "High" | "Medium" | "Low",
          },
          evidenceCoverage: r.signals.evidence_coverage,
          confidence: r.signals.confidence as "High" | "Medium" | "Low",
          previewFrame: r.preview_frame,
          isMissingFile: false,
        }));

        updateWorkspace((current) => ({
          ...current,
          candidates: [...newCandidates, ...current.candidates.filter((candidate) => !newCandidates.some((next) => next.id === candidate.id))],
          sources: current.sources.map((item) =>
            item.id === sourceId ? analyzedSource : item
          ),
        }));

        // Persist all newly discovered candidates into SQLite
        for (const cand of newCandidates) {
          try {
            await invoke("db_save_candidate", { candidate: cand });
          } catch (err) {
            console.warn("Failed to persist candidate to SQLite:", err);
          }
        }

        setTab("Clip Library");
        setNotice(`Found ${newCandidates.length} moment${newCandidates.length === 1 ? "" : "s"} in ${source.label}. Select a moment to export.`);
      }
    } catch (err) {
      updateWorkspace((current) => ({
        ...current,
        sources: current.sources.map((item) =>
          item.id === sourceId ? { ...item, status: "media-linked" } : item
        ),
      }));
      setNotice(`Reaction detection failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setIsProcessingSourceId(null);
    }
  };

  const addManualMoment = async (source: SourceLink, start: number, end: number) => {
    const candidate: Candidate = {
      id: makeId("manual"), sourceId: source.id, jobId: null,
      title: `${source.media?.fileName ?? source.label} · ${formatTimecode(start)}`,
      inSeconds: start, outSeconds: end, score: null, priority: "Normal",
      status: "saved", createdAt: new Date().toISOString(), note: "Time range selected by you.",
    };
    try {
      await invoke("db_save_candidate", { candidate });
      updateWorkspace(current => ({ ...current, candidates: [candidate, ...current.candidates] }));
      setTab("Clip Library");
      setNotice("Time range saved. Choose a format and export your MP4.");
    } catch (error) {
      setNotice(`Could not save the time range: ${String(error)}`);
    }
  };

  const renderVerticalClip = async (candidateId: string, outputAspectRatio: OutputAspectRatio, fullFrame: boolean) => {
    const candidate = workspace.candidates.find((c) => c.id === candidateId);
    if (!candidate) return;

    const source = workspace.sources.find((s) => s.id === candidate.sourceId);
    if (!source?.media?.filePath) {
      setNotice("Original source video file is missing. Re-import the media before rendering.");
      return;
    }

    const profile = workspace.profiles.find((p) => p.id === source.streamerId);
    const streamerName = source.archive?.creator ?? profile?.name ?? source.label;

    setRenderingCandidateId(candidateId);
    setNotice(
      `Rendering ${outputAspectRatio === "vertical" ? "1080x1920 vertical" : "1920x1080 horizontal"} MP4...`
    );

    try {
      let archive = source.archive;
      if (!archive) {
        const started = new Date(source.addedAt);
        const localDate = `${started.getFullYear()}-${String(started.getMonth()+1).padStart(2,"0")}-${String(started.getDate()).padStart(2,"0")}`;
        const folder = await invoke<string>("prepare_clip_archive", { storageRoot: workspace.storageRoot, creator: streamerName, identity: source.streamerId ?? source.id, startedAt: localDate });
        archive = { folder, creator: streamerName, startedAt: source.addedAt, sessionId: source.id };
        const updatedSource = { ...source, archive };
        await invoke("db_save_source", { source: updatedSource });
        updateWorkspace(current => ({ ...current, sources: current.sources.map(item => item.id === source.id ? updatedSource : item) }));
      }
      const renderRes = await invoke<RustRenderResponse>("render_candidate_clip", {
        request: {
          archive_folder: archive.folder,
          archive_session_id: archive.sessionId,
          source_video_path: source.media.filePath,
          candidate_id: candidate.id,
          source_id: source.id,
          source_label: source.label,
          in_seconds: candidate.inSeconds,
          out_seconds: candidate.outSeconds,
          streamer_name: streamerName,
          region_profile: source.regionProfile,
          title: candidate.title,
          storage_root: workspace.storageRoot,
          output_aspect_ratio: outputAspectRatio,
          full_frame: fullFrame,
          subtitle_words: null,
        },
      });

      const updatedCandidate: Candidate = {
        ...candidate,
        status: "rendered",
        outputPath: renderRes.output_path,
        cleanOutputPath: renderRes.clean_output_path,
        packageDir: renderRes.package_dir,
        fcpxmlPath: renderRes.timeline_fcpxml_path,
      };
      updateWorkspace((current) => ({
        ...current,
        candidates: current.candidates.map((c) => {
          if (c.id === candidateId) {
            return updatedCandidate;
          }
          return c;
        }),
      }));

      try {
        await invoke("db_save_candidate", { candidate: updatedCandidate });
      } catch (err) {
        console.warn("Failed to persist rendered candidate to SQLite:", err);
      }

      setNotice(
        `Your ${outputAspectRatio} MP4 is ready. Choose Show MP4 in Finder to select it.${renderRes.word_count === 0 ? " No spoken captions were added." : ""}`
      );
    } catch (err) {
      setNotice(`Render failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setRenderingCandidateId(null);
    }
  };

  const trimCandidate = async (candidateId: string, inDelta: number, outDelta: number) => {
    const candidate = workspace.candidates.find((c) => c.id === candidateId);
    if (!candidate) return;

    const source = sourceForCandidate(candidate, workspace.sources);
    const limit = source?.media?.durationSeconds || Number.POSITIVE_INFINITY;
    const minimum = Math.min(1, limit);
    const newIn = Math.min(candidate.outSeconds - minimum,
      Math.max(0, candidate.outSeconds - 90, candidate.inSeconds + inDelta));
    const newOut = Math.min(limit, newIn + 90, Math.max(newIn + minimum, candidate.outSeconds + outDelta));
    if (newIn === candidate.inSeconds && newOut === candidate.outSeconds) return;

    updateWorkspace((current) => ({
      ...current,
      candidates: current.candidates.map((c) =>
        c.id === candidateId ? { ...c, inSeconds: newIn, outSeconds: newOut } : c
      ),
    }));

    try {
      await invoke("db_update_candidate_bounds", {
        candidateId,
        inSeconds: newIn,
        outSeconds: newOut,
      });
    } catch (err) {
      console.warn("Failed to update candidate bounds in DB:", err);
    }
  };

  const revealInFinder = async (pathStr?: string) => {
    if (!pathStr) return;
    try {
      await invoke("open_in_finder", { path: pathStr });
    } catch (err) {
      setNotice(`Could not open Finder: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const updateSettings = (nextSettings: DetectionSettings) => {
    updateWorkspace((current) => ({ ...current, settings: nextSettings }));
    void invoke("db_save_detection_settings", { settings: nextSettings }).catch((err) => {
      console.warn("Failed to save detection settings to SQLite:", err);
    });
  };

  const updateRegion = (kind: RegionKind, field: keyof NormalizedRegion, value: number) => {
    if (!activeSource) return;
    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.map((source) => {
        if (source.id !== activeSource.id) return source;
        const region = clampRegion({ ...source.regionProfile[kind], [field]: value / 100 });
        return { ...source, regionProfile: { ...source.regionProfile, [kind]: region } };
      }),
    }));
  };

  const setGameplayMode = (mode: "cover" | "fit-blurred") => {
    if (!activeSource) return;
    updateWorkspace((current) => ({
      ...current,
      sources: current.sources.map((source) =>
        source.id === activeSource.id
          ? { ...source, regionProfile: { ...source.regionProfile, gameplayMode: mode } }
          : source
      ),
    }));
  };

  const saveRegionProfile = async () => {
    if (!activeSource?.streamerId) {
      setNotice("Assign a streamer profile before saving reusable regions.");
      return;
    }
    const profile = workspace.profiles.find((item) => item.id === activeSource.streamerId);
    if (!profile) {
      setNotice("The assigned streamer profile no longer exists. Assign a profile again before saving regions.");
      return;
    }
    const updatedProfile: StreamerProfile = { ...profile, regionProfile: activeSource.regionProfile };
    updateWorkspace((current) => ({
      ...current,
      profiles: current.profiles.map((profile) => {
        if (profile.id === activeSource.streamerId) {
          return updatedProfile;
        }
        return profile;
      }),
    }));

    try {
      await invoke("db_save_streamer", { profile: updatedProfile });
      // The source carries the active region snapshot too. Persist it with
      // the profile so a restart cannot restore stale source coordinates.
      await invoke("db_save_source", { source: activeSource });
    } catch (err) {
      console.warn("Failed to persist saved region coordinates to SQLite:", err);
    }
    setNotice("Manual regions were saved to the assigned streamer profile.");
  };

  const createProfile = async () => {
    const name = newProfileName.trim();
    if (!name) {
      setNotice("A streamer profile needs a name.");
      return;
    }
    try {
      const folderInfo = await invoke<{ folder_name: string }>("create_streamer_folders", {
        storageRoot: workspace.storageRoot,
        streamerName: name,
      });

      const profile: StreamerProfile = {
        id: makeId("streamer"),
        name,
        folderName: folderInfo.folder_name,
        storageRoot: workspace.storageRoot,
        notes: newProfileNotes.trim(),
        regionProfile: createDefaultRegionProfile(),
        createdAt: new Date().toISOString(),
      };

      updateWorkspace((current) => ({ ...current, profiles: [...current.profiles, profile] }));
      setNewProfileName("");
      setNewProfileNotes("");

      try {
        await invoke("db_save_streamer", { profile });
      } catch (dbErr) {
        console.warn("Failed to save streamer to SQLite:", dbErr);
      }

      setNotice(`Streamer profile '${name}' created. Dedicated folders (Candidates, Exports, DaVinci, Metadata) established.`);
    } catch (err) {
      setNotice(`Folder creation error: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const updateCandidateStatus = async (candidateId: string, status: CandidateStatus) => {
    updateWorkspace((current) => ({
      ...current,
      candidates: current.candidates.map((c) =>
        c.id === candidateId ? { ...c, status } : c
      ),
    }));

    try {
      await invoke("db_update_candidate_status", { candidateId, status });
    } catch (err) {
      console.warn("Failed to update candidate status in DB:", err);
    }
  };

  const testAI = async () => {
    setAiBusy(true);
    setAiResponse("");
    try {
      const port = systemStatus?.sidecar_port ?? 8765;
      const response = await fetch(`http://127.0.0.1:${port}/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: aiPrompt, max_tokens: 150 }),
      });
      if (!response.ok) throw new Error("AI request failed");
      const data = (await response.json()) as { response?: string };
      setAiResponse(data.response ?? "The sidecar returned no response text.");
    } catch (error) {
      setAiResponse(`Connection error: ${error instanceof Error ? error.message : String(error)}`);
    } finally {
      setAiBusy(false);
    }
  };

  const mainIcons = {Dashboard:'home', 'Clip Library':'clips', 'Processing Queue':'activity', Music:'music', Upload:'upload', Social:'social', Settings:'settings'} as const;
  const settingsPage = tab === 'Models' || tab === 'Trends' || advancedTabs.includes(tab);
  const activeTab = settingsPage ? 'Settings' : tab;
  const [libraryFilter,setLibraryFilter]=useState<'ready'|'review'|'missing'>('ready');
  const showLibrary=(filter:'ready'|'review'|'missing'='ready')=>{setLibraryFilter(filter);setTab('Clip Library');};
  const [attention,setAttention]=useState(0);
  const [reviewOpen,setReviewOpen] = useState(false);
  useEffect(()=>{window.scrollTo(0,0);setReviewOpen(false);},[tab]);
  return (
    <div className="app-shell studio">
      <a className="skip-content" href="#workspace">Skip to workspace</a>
      <header className="studio-rail">
        <div className="rail-inner">
          <div className="rail-brand"><Mark/><h1>ClipForge</h1></div>
          <nav aria-label="Workspace sections">
            {mainTabs.map(item=><button key={item} title={tabNames[item]} aria-current={activeTab===item?'page':undefined}
              className={activeTab===item?'current':''} onClick={()=>item==='Clip Library'?showLibrary():setTab(item)}>
              {activeTab===item&&<motion.span className="rail-marker" layoutId={reduceMotion?undefined:'active-tab'} transition={{duration:0.18,ease:'easeOut'}}/>}
              <Icon name={mainIcons[item]} size={19}/><span className="rail-text">{tabNames[item]}</span>{item==='Processing Queue'&&attention>0&&<span className="attention-count" aria-label={attention+(attention===1?' source needs attention':' sources need attention')}>{attention}</span>}
            </button>)}
          </nav>
          <button className="rail-folder" title="Clips folder" onClick={()=>void revealInFinder(workspace.storageRoot)}>
            <Icon name="folder" size={19}/><span className="rail-text">Clips folder</span>
          </button>
          <div className="engine-status" role="status" data-state={aiStatus} title={'Local engine · '+aiStatus}>
            <span className="rail-text">Local engine · {setup.ready?'Ready':aiStatus}</span>
          </div>
        </div>
      </header>
      <main id="workspace" className="main-content" tabIndex={-1}>
        <div className="page">
          {tab!=="Dashboard"&&<header className="studio-header">
            <h2>{tab==='Social'?'Social':tabNames[tab]}</h2>
            {tab==='Settings'&&<div className="button-row">
              <button className="secondary-button" onClick={()=>setTab('Models')}><Icon name="models"/>Models<Icon name="arrow" size={16}/></button>
              <button className="secondary-button" onClick={()=>setTab('Trends')}><Icon name="trends"/>Trends<Icon name="arrow" size={16}/></button>
            </div>}
            {settingsPage&&<button className="text-button" onClick={()=>setTab('Settings')}>Back to settings</button>}
          </header>}
          {((tab==='Dashboard'||tab==='Settings')&&!setup.ready)&&<ModelSetup setup={setup} retry={connectEngine}/>}
          {/* System status pill bar */}
          {tab === "System Health" && <div className="system-status-banner">
            <span>SYSTEM ENGINES</span>
            <div className="system-status-pills">
              <span className={`sys-pill ${systemStatus?.ffmpeg_available ? "ok" : "missing"}`}>
                <span className="sys-pill-dot" />
                FFMPEG: {systemStatus ? systemStatus.ffmpeg_available ? "AVAILABLE" : "NOT FOUND" : "CHECKING"}
              </span>
              <span className={`sys-pill ${systemStatus?.ffprobe_available ? "ok" : "missing"}`}>
                <span className="sys-pill-dot" />
                FFPROBE: {systemStatus ? systemStatus.ffprobe_available ? "READY" : "NOT FOUND" : "CHECKING"}
              </span>
              <span className={`sys-pill ${aiStatus === "Connected" ? "ok" : ""}`}>
                <span className="sys-pill-dot" />
                MLX QWEN: {aiStatus.toUpperCase()}
              </span>
            </div>
          </div>

          }

          {notice && (
            <div className="notice-banner" role="status">
              <span>ⓘ</span>
              <p>{notice}</p>
              <button onClick={() => setNotice("")} aria-label="Dismiss notice">×</button>
            </div>
          )}

          {tab === "Model Lab" && <ModelLab port={systemStatus?.sidecar_port ?? 8765} />}
          {tab === "System Health" && <SystemHealth port={systemStatus?.sidecar_port ?? 8765} />}
          
          {tab === "Quality Control" && <QualityControl advanced port={systemStatus?.sidecar_port ?? 8765} />}
          {setup.ready&&<div hidden={tab !== "Dashboard" && tab !== "Processing Queue"}><LiveCapture onSocial={()=>setTab('Social')} port={systemStatus?.sidecar_port ?? 8765}
            onAttention={setAttention} onCreate={()=>setTab("Dashboard")} onQueue={()=>setTab("Processing Queue")} activity={tab === "Processing Queue"} onPreferences={()=>setTab("Settings")} onLibrary={showLibrary}
            storageRoot={workspace.storageRoot} onChunk={ingestLiveChunk} /></div>}
          {!setup.ready&&tab==="Processing Queue"&&<p>Finish setup on the Create tab to start clipping.</p>}
          {tab === "Dashboard" && setup.ready && <StudioClips compact port={systemStatus?.sidecar_port ?? 8765} onLibrary={showLibrary}/>}
          {tab === "Processing Queue" && <details className="disclosure panel"><summary>Export queue & history</summary><ProcessingQueue port={systemStatus?.sidecar_port ?? 8765}/></details>}
          {tab === "Stream Monitor" && (
            <details className="disclosure panel"><summary>Manual cuts & detection tools</summary><Dashboard
              workspace={workspace}
              activeSource={activeSource}
              isProcessingSourceId={isProcessingSourceId}
              onImport={chooseAuthorizedMedia}
              onFind={queueProcessing}
              onManualMoment={addManualMoment}
              onLibrary={() => setTab("Clip Library")}
              onRegions={() => setTab("Region Studio")}
              intakeUrl={intakeUrl}
              intakeError={intakeError}
              aiStatus={aiStatus}
              aiPrompt={aiPrompt}
              aiResponse={aiResponse}
              aiBusy={aiBusy}
              onIntakeUrlChange={(value) => {
                setIntakeUrl(value);
                setIntakeError("");
              }}
              onAddSource={addSource}
              onAddLocalVideo={addLocalVideo}
              onSelectSource={setActiveSourceId}
              onUpdateSettings={updateSettings}
              onAiPromptChange={setAiPrompt}
              onTestAi={testAI}
            /></details>
          )}

          {tab === "Stream Monitor" && (
            <StreamMonitor
              workspace={workspace}
              intakeUrl={intakeUrl}
              intakeError={intakeError}
              activeSourceId={activeSourceId}
              isProcessingSourceId={isProcessingSourceId}
              onIntakeUrlChange={(value) => {
                setIntakeUrl(value);
                setIntakeError("");
              }}
              onAddSource={addSource}
              onAddLocalVideo={addLocalVideo}
              onSelectSource={(id) => { setActiveSourceId(id); setTab("Region Studio"); }}
              onAssignProfile={assignProfile}
              onUpdateAnalysisMode={updateAnalysisMode}
              onImportMedia={chooseAuthorizedMedia}
              onQueue={queueProcessing}
              onRemove={removeSource}
            />
          )}

          {tab === "Region Studio" && (
            <RegionStudio
              sources={workspace.sources}
              profiles={workspace.profiles}
              activeSource={activeSource}
              activeProfile={activeProfile}
              onSelectSource={setActiveSourceId}
              onUpdateRegion={updateRegion}
              onSetGameplayMode={setGameplayMode}
              onSaveProfile={saveRegionProfile}
            />
          )}

          {tab === "Clip Library" && <><StudioClips initial={libraryFilter} port={systemStatus?.sidecar_port ?? 8765}/><details className="disclosure panel" onToggle={e=>setReviewOpen(e.currentTarget.open)}><summary>Detailed review & feedback</summary>{reviewOpen&&<QualityReview port={systemStatus?.sidecar_port ?? 8765}/>}</details></>}
          {tab === "Clip Library" && workspace.candidates.length > 0 && (
            <details className="disclosure panel"><summary>Manually selected clips ({workspace.candidates.length})</summary><ClipLibrary
              candidates={workspace.candidates}
              sources={workspace.sources}
              renderingCandidateId={renderingCandidateId}
              onUpdateStatus={updateCandidateStatus}
              onTrimCandidate={trimCandidate}
              onRenderClip={renderVerticalClip}
              onReveal={revealInFinder}
            /></details>
          )}

          {tab === "Music" && <MusicSettings port={systemStatus?.sidecar_port??8765}/>}
          {tab === "Upload" && <Upload port={systemStatus?.sidecar_port??8765} onSocial={()=>setTab('Social')} onLibrary={()=>showLibrary()} onCreate={()=>setTab('Dashboard')}/>}
          {tab === "Trends" && <Creative port={systemStatus?.sidecar_port??8765}/>}
          {tab === "Social" && <Social root={workspace.storageRoot} onCreate={()=>setTab('Dashboard')} port={systemStatus?.sidecar_port ?? 8765}/>}
          {tab === "Models" && <>
            {!setup.ready&&<ModelSetup setup={setup} retry={connectEngine}/>}
            <LocalModels port={systemStatus?.sidecar_port??8765}/>
          </>}
          {tab === "Settings" && <>
            <section className="panel appearance">
              <div className="appearance-header">
                <h3>Appearance</h3>
                <div className="category-bar" role="group" aria-label="Appearance">
                  {['light','dark','system'].map(t=><button key={t} aria-pressed={theme===t} onClick={()=>setTheme(t)}>{t[0].toUpperCase()+t.slice(1)}</button>)}
                </div>
              </div>
              <div className="palette-grid" role="group" aria-label="Color palette">
                {['Royal blue','Coastal cream','Ocean','Silver ivory','Plum','Champagne'].map(p=>
                  <button className="palette-option" key={p} aria-pressed={palette===p} onClick={()=>setPalette(p)}>
                    <span className="swatch" data-palette={p} aria-hidden="true"><i/><i/><i/><i/></span>
                    <span>{p}</span>
                    {palette===p&&<Icon name="check" size={15}/>}
                  </button>)}
              </div>
            </section>

            <LearningPanel port={systemStatus?.sidecar_port??8765}/>
            {setup.ready&&<>
              <QualityControl port={systemStatus?.sidecar_port ?? 8765}/>
            </>}
            {(setup.ready||setup.offline)&&<CreatorBrowser/>}
            <details className="disclosure panel"><summary>Advanced Settings</summary>
              {setup.ready&&<details className="disclosure"><summary>Startup model</summary><ModelSetup setup={setup} retry={connectEngine}/></details>}
              {setup.ready&&<ExpertSettings port={systemStatus?.sidecar_port ?? 8765}/>}
              <h3>Tools</h3>
              <div className="button-row">{advancedTabs.map(t=><button className="secondary-button" key={t} onClick={()=>setTab(t)}>{tabNames[t]}</button>)}</div>
            <Settings
              profiles={workspace.profiles}
              storageRoot={workspace.storageRoot}
              newProfileName={newProfileName}
              newProfileNotes={newProfileNotes}
              onStorageRootChange={(value) => {
                updateWorkspace((current) => ({ ...current, storageRoot: value }));
                void invoke("db_save_storage_root", { path: value }).catch(reason => setNotice(String(reason)));
              }}
              onNameChange={setNewProfileName}
              onNotesChange={setNewProfileNotes}
              onCreateProfile={createProfile}
              onUpdateSettings={updateSettings}
              settings={workspace.settings}
              onOpenRoot={() => revealInFinder(workspace.storageRoot)}
            /></details>
          </>}


        </div>
      </main>
    </div>
  );
}

function ManualRange({ source, onAdd }: {
  source: SourceLink;
  onAdd: (source: SourceLink, start: number, end: number) => Promise<void>;
}) {
  const duration = source.media?.durationSeconds ?? 0;
  const [start, setStart] = useState("0");
  const [end, setEnd] = useState(String(Math.min(30, duration)));
  const [saving, setSaving] = useState(false);
  const first = Number(start);
  const last = Number(end);
  const length = last - first;
  const valid = start.trim() !== "" && end.trim() !== "" && first >= 0 && last <= duration &&
    length >= Math.min(duration, 1) && length <= 90 && duration >= 1 / 30;
  return (
    <details className="manual-range">
      <summary>Choose a time range</summary>
      <form onSubmit={async event => {
        event.preventDefault();
        if (!valid || saving) return;
        setSaving(true);
        try { await onAdd(source, first, last); } finally { setSaving(false); }
      }}>
        <label>Start (seconds)<input type="number" min="0" max={duration} step="any" required value={start} onChange={e => setStart(e.target.value)} /></label>
        <label>End (seconds)<input type="number" min="0" max={duration} step="any" required value={end} onChange={e => setEnd(e.target.value)} /></label>
        <small>{duration < 1 ? "Select the whole video." : `Choose 1–90 seconds from this ${formatTimecode(duration)} video.`}</small>
        <button className="secondary-button" disabled={!valid || saving}>{saving ? "SAVING…" : "USE THIS MOMENT"}</button>
      </form>
    </details>
  );
}

function Dashboard({
  workspace, activeSource, isProcessingSourceId, intakeUrl, intakeError, aiStatus, aiPrompt, aiResponse,
  aiBusy, onIntakeUrlChange, onAddSource, onAddLocalVideo, onSelectSource, onUpdateSettings,
  onImport, onFind, onManualMoment, onRegions, onLibrary, onAiPromptChange, onTestAi,
}: {
  workspace: WorkspaceState;
  activeSource: SourceLink | null;
  isProcessingSourceId: string | null;
  intakeUrl: string;
  intakeError: string;
  aiStatus: string;
  aiPrompt: string;
  aiResponse: string;
  aiBusy: boolean;
  onIntakeUrlChange: (value: string) => void;
  onAddSource: () => void;
  onAddLocalVideo: () => void;
  onSelectSource: (id: string) => void;
  onUpdateSettings: (settings: DetectionSettings) => void;
  onImport: (id: string) => void;
  onFind: (id: string) => void;
  onManualMoment: (source: SourceLink, start: number, end: number) => Promise<void>;
  onRegions: () => void;
  onLibrary: () => void;
  onAiPromptChange: (value: string) => void;
  onTestAi: () => void;
}) {
  const renderedClipsCount = workspace.candidates.filter(c => c.outputPath).length;
  const candidateCount = workspace.candidates.filter(c => c.status !== "rejected").length;
  const linkedSourceCount = workspace.sources.filter(source => source.platform !== "local").length;
  const mediaReady = Boolean(activeSource?.media && activeSource.status !== "media-missing");
  return (
    <>
      <div className="content-grid dashboard-workflow">
        <section className="panel intake-panel">
          <PanelHeading index="SOURCE" title="Add a video" badge={`${linkedSourceCount} / 3 LINKS`}
            detail="Open a file, or save a YouTube or Twitch link and attach your downloaded video. Use Live Capture above for active streams." />
          <button className="primary-button full-button" onClick={onAddLocalVideo}>OPEN LOCAL VIDEO</button>
          <IntakeForm value={intakeUrl} error={intakeError} disabled={linkedSourceCount >= 3} onChange={onIntakeUrlChange} onAdd={onAddSource} />
        </section>
        <section className="panel moment-panel">
          <h3>Find moments</h3>
          {activeSource ? (
            <>
              <label className="field-label" htmlFor="dashboard-source">Selected source</label>
              <select id="dashboard-source" value={activeSource.id} onChange={event => onSelectSource(event.target.value)}>
                {workspace.sources.map(source => <option key={source.id} value={source.id}>{source.label}</option>)}
              </select>
              {mediaReady ? <>
                <p className="source-summary">{activeSource.media?.fileName} · {formatTimecode(activeSource.media?.durationSeconds ?? 0)}</p>
                <div className="card-actions">
                  <button className="primary-button" disabled={isProcessingSourceId !== null} onClick={() => onFind(activeSource.id)}>
                    {isProcessingSourceId === activeSource.id ? "FINDING MOMENTS…" : "FIND MOMENTS"}
                  </button>
                  <button className="text-button" onClick={onRegions}>Edit framing</button>
                </div>
                <ManualRange key={activeSource.id + activeSource.media?.selectedAt} source={activeSource} onAdd={onManualMoment} />
              </> : <>
                <p className="source-summary">{activeSource.media ? "Locate the video to continue." : "Select the downloaded video for this link."}</p>
                <button className="primary-button full-button" onClick={() => onImport(activeSource.id)}>{activeSource.media ? "RELINK VIDEO" : "IMPORT MEDIA"}</button>
              </>}
            </>
          ) : <p className="source-summary">Add a video to search for highlights or select a time range yourself.</p>}
        </section>
      </div>
      <section className="panel library-shortcut">
        <div><h3>Clip Library</h3><p>{candidateCount} moments · {renderedClipsCount} exported MP4s</p></div>
        <button className="secondary-button" onClick={onLibrary}>OPEN CLIP LIBRARY</button>
      </section>

      <div className="content-grid lower-grid">
        <SettingsCard settings={workspace.settings} onChange={onUpdateSettings} />
        <AiCard
          aiStatus={aiStatus}
          aiPrompt={aiPrompt}
          aiResponse={aiResponse}
          aiBusy={aiBusy}
          onPromptChange={onAiPromptChange}
          onTest={onTestAi}
        />
      </div>
    </>
  );
}

function StreamMonitor({
  workspace,
  intakeUrl,
  intakeError,
  activeSourceId,
  isProcessingSourceId,
  onIntakeUrlChange,
  onAddSource,
  onAddLocalVideo,
  onSelectSource,
  onAssignProfile,
  onUpdateAnalysisMode,
  onImportMedia,
  onQueue,
  onRemove,
}: {
  workspace: WorkspaceState;
  intakeUrl: string;
  intakeError: string;
  activeSourceId: string | null;
  isProcessingSourceId: string | null;
  onIntakeUrlChange: (value: string) => void;
  onAddSource: () => void;
  onAddLocalVideo: () => void;
  onSelectSource: (id: string) => void;
  onAssignProfile: (sourceId: string, streamerId: string) => void;
  onUpdateAnalysisMode: (sourceId: string, analysisMode: AnalysisMode) => void;
  onImportMedia: (sourceId: string) => void;
  onQueue: (sourceId: string) => void;
  onRemove: (sourceId: string) => void;
}) {
  const linkedSourceCount = workspace.sources.filter((source) => source.platform !== "local").length;
  return (
    <div className="stream-monitor-layout">
      <section className="panel">
        <PanelHeading
          index="01 / SOURCE INTAKE"
          title="Add a video source"
          detail="Paste up to three YouTube or Twitch video, clip, or live-channel links. Download a video you are allowed to use, then import it here."
          badge={`${linkedSourceCount} / 3 LINKS`}
        />
        <button className="secondary-button" onClick={onAddLocalVideo}>OPEN LOCAL VIDEO</button>
        <IntakeForm
          value={intakeUrl}
          error={intakeError}
          disabled={linkedSourceCount >= 3}
          onChange={onIntakeUrlChange}
          onAdd={onAddSource}
        />
      </section>

      <section className="source-cards-grid">
        {workspace.sources.length === 0 ? (
          <section className="panel full-width">
            <EmptyState
              title="Your intake queue is empty"
              detail="Add a YouTube or Twitch link above, then import a downloaded video you are allowed to use. Live-channel links identify the source."
            />
          </section>
        ) : (
          workspace.sources.map((source) => {
            const selected = source.id === activeSourceId;
            const profile = workspace.profiles.find((item) => item.id === source.streamerId);
            const isAnalyzing = isProcessingSourceId === source.id;
            const isMissing = source.status === "media-missing";

            return (
              <article className={`panel source-card ${selected ? "selected" : ""}`} key={source.id}>
                <div className="source-card-top">
                  <button className="source-title" onClick={() => onSelectSource(source.id)}>
                    <span className={`platform-dot ${platformClass(source.platform)}`} />
                    <span>{platformLabel(source.platform)}</span>
                  </button>
                  <StatusPill status={source.status} />
                </div>
                <h3>{source.label}</h3>
                {source.platform === "local" ? (
                  <p className="source-url">LOCAL FILE · {source.media?.filePath}</p>
                ) : (
                  <a href={source.canonicalUrl} target="_blank" rel="noreferrer" className="source-url">
                    {source.canonicalUrl}
                  </a>
                )}

                {isMissing && (
                  <div className="missing-file-warning">
                    ⚠️ Media file not found at original path: {source.media?.filePath}. Please click &quot;RELINK MEDIA&quot; to restore processing.
                  </div>
                )}

                <dl className="metadata-list">
                  <div>
                    <dt>VIDEO ID</dt>
                    <dd>{source.videoId}</dd>
                  </div>
                  {source.media && (
                    <>
                      <div>
                        <dt>RESOLUTION</dt>
                        <dd>
                          {source.media.width} × {source.media.height} ({source.media.fps} fps)
                        </dd>
                      </div>
                      <div>
                        <dt>DURATION</dt>
                        <dd>{formatTimecode(source.media.durationSeconds ?? 0)}</dd>
                      </div>
                      <div>
                        <dt>CODECS</dt>
                        <dd>
                          {source.media.videoCodec} / {source.media.audioCodec}
                        </dd>
                      </div>
                    </>
                  )}
                </dl>

                <label className="field-label">Streamer profile</label>
                <select
                  value={source.streamerId ?? ""}
                  onChange={(event) => onAssignProfile(source.id, event.target.value)}
                >
                  <option value="">Unassigned</option>
                  {workspace.profiles.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>

                <label className="field-label">Moment-finding mode</label>
                <select
                  value={source.analysisMode}
                  onChange={(event) => onUpdateAnalysisMode(source.id, event.target.value as AnalysisMode)}
                >
                  <option value="best-moments">Best moments (recorded video)</option>
                  <option value="streamer-reactions">Streamer reactions (stricter)</option>
                </select>
                <p className="micro-copy">
                  Best moments uses a wider local-signal window for recorded videos. ClipForge analyzes the local file you import.
                </p>

                {profile ? (
                  <p className="micro-copy">
                    Storage: {profile.storageRoot}/{profile.folderName}
                  </p>
                ) : (
                  <p className="micro-copy">Create a profile in Settings to organize clips into dedicated folders.</p>
                )}

                <div className="authorization-box">
                  <strong>
                    {source.media ? (isMissing ? "Media path unmounted or moved" : "Authorized native media linked") : "Local media file required"}
                  </strong>
                  <span>
                    {source.media
                      ? `${source.media.fileName} · ${formatBytes(source.media.sizeBytes)}`
                      : "Download a video you are allowed to use, then click 'IMPORT MEDIA' and select that local file. A live link identifies the source but does not record the stream."}
                  </span>
                </div>

                <div className="card-actions">
                  <button className="secondary-button" onClick={() => onImportMedia(source.id)}>
                    {isMissing ? "RELINK MEDIA" : source.media ? "REPLACE MEDIA" : "IMPORT MEDIA"}
                  </button>
                  <button
                    className="primary-button"
                    disabled={!source.media || isMissing || isProcessingSourceId !== null}
                    onClick={() => onQueue(source.id)}
                  >
                    {isAnalyzing ? "ANALYZING..." : "ANALYZE REACTIONS"}
                  </button>
                </div>

                <div className="card-actions compact-actions">
                  <button className="text-button" onClick={() => onSelectSource(source.id)}>
                    EDIT REGIONS
                  </button>
                  <button className="danger-button" onClick={() => onRemove(source.id)}>
                    REMOVE LINK
                  </button>
                </div>
              </article>
            );
          })
        )}
      </section>
    </div>
  );
}

function RegionStudio({
  sources,
  profiles: _profiles,
  activeSource,
  activeProfile,
  onSelectSource,
  onUpdateRegion,
  onSetGameplayMode,
  onSaveProfile,
}: {
  sources: SourceLink[];
  profiles: StreamerProfile[];
  activeSource: SourceLink | null;
  activeProfile: StreamerProfile | null;
  onSelectSource: (sourceId: string) => void;
  onUpdateRegion: (kind: RegionKind, field: keyof NormalizedRegion, value: number) => void;
  onSetGameplayMode: (mode: "cover" | "fit-blurred") => void;
  onSaveProfile: () => void;
}) {
  const canvasRef = useRef<HTMLDivElement | null>(null);

  if (!activeSource) {
    return (
      <section className="panel">
        <EmptyState
          title="Region Studio needs an active source"
          detail="Add a source link or open a local video, select it, and set facecam and gameplay regions."
        />
      </section>
    );
  }

  const sourceProfileName = activeProfile?.name ?? "Unassigned source";

  return (
    <div className="region-layout">
      <section className="panel region-preview-panel">
        <PanelHeading
          index="01 / REGION STUDIO"
          title="Manual region framing"
          detail="Drag or resize the Facecam box and Gameplay box directly on the video frame, or adjust via the coordinate sliders."
          badge={activeSource.media ? "MEDIA FRAME LOADED" : "NO MEDIA"}
        />

        <label className="field-label">Active Source</label>
        <select value={activeSource.id} onChange={(event) => onSelectSource(event.target.value)}>
          {sources.map((source) => (
            <option key={source.id} value={source.id}>
              {platformLabel(source.platform)} · {source.videoId}
            </option>
          ))}
        </select>

        {/* Region canvas with interactive direct-mouse drag & resize */}
        <div className="region-canvas" ref={canvasRef} aria-label="Normalized source canvas">
          {activeSource.media?.previewFrame && (
            <img
              src={activeSource.media.previewFrame}
              alt="Video frame preview"
              className="region-canvas-img"
            />
          )}
          <div className="canvas-label">
            SOURCE FRAME · {activeSource.media?.fileName ?? "IMPORT MEDIA FOR FRAME PREVIEW"}
          </div>
          <InteractiveRegionBox
            title="FACECAM"
            region={activeSource.regionProfile.facecam}
            kind="facecam"
            onUpdate={onUpdateRegion}
            canvasRef={canvasRef}
          />
          <InteractiveRegionBox
            title="GAMEPLAY"
            region={activeSource.regionProfile.gameplay}
            kind="gameplay"
            onUpdate={onUpdateRegion}
            canvasRef={canvasRef}
          />
          <div className="canvas-grid" />
        </div>

        {/* Live 9:16 vertical composition preview */}
        <div className="vertical-preview-container">
          <div className="vertical-preview-label">
            <span>9:16 VERTICAL OUTPUT PREVIEW (1080×1920)</span>
            <span>SHORTS & REELS</span>
          </div>
          <div className="vertical-916-box">
            <div className="vertical-box-top">STREAMER FACECAM (35%)</div>
            <div className="vertical-box-bottom">GAMEPLAY (65%)</div>
            <div className="vertical-box-captions">
              ANIMATED <span>GAMING BOLD</span> CAPTIONS
            </div>
          </div>
        </div>
      </section>

      <section className="panel region-controls">
        <PanelHeading
          index="02 / REGION CONTROLS"
          title="Coordinate sliders"
          detail={`Reusable profile: ${sourceProfileName}`}
          badge={activeSource.media ? "READY" : "SETUP"}
        />
        <RegionControls
          kind="facecam"
          region={activeSource.regionProfile.facecam}
          onChange={onUpdateRegion}
        />
        <RegionControls
          kind="gameplay"
          region={activeSource.regionProfile.gameplay}
          onChange={onUpdateRegion}
        />

        <div className="setting-block mode-block">
          <label className="field-label">Gameplay composition</label>
          <div className="priority-options">
            <button
              className={activeSource.regionProfile.gameplayMode === "cover" ? "priority active" : "priority"}
              onClick={() => onSetGameplayMode("cover")}
            >
              Cover crop
            </button>
            <button
              className={activeSource.regionProfile.gameplayMode === "fit-blurred" ? "priority active" : "priority"}
              onClick={() => onSetGameplayMode("fit-blurred")}
            >
              Fit + blur
            </button>
          </div>
          <span className="helper-text">
            Cover crop expands gameplay to fill the lower frame without black letterboxes.
          </span>
        </div>

        <button
          className="primary-button full-button"
          disabled={!activeSource.streamerId}
          onClick={onSaveProfile}
        >
          SAVE TO STREAMER PROFILE
        </button>
        {!activeSource.streamerId && (
          <p className="micro-copy">Assign a profile in Stream Monitor before saving reusable regions.</p>
        )}
      </section>
    </div>
  );
}

function InteractiveRegionBox({
  title,
  region,
  kind,
  onUpdate,
  canvasRef,
}: {
  title: string;
  region: NormalizedRegion;
  kind: RegionKind;
  onUpdate: (kind: RegionKind, field: keyof NormalizedRegion, value: number) => void;
  canvasRef: React.RefObject<HTMLDivElement | null>;
}) {
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).classList.contains("region-resize-handle")) return;

    e.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const startRegX = region.x;
    const startRegY = region.y;

    const onPointerMove = (moveEvt: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      const dx = (moveEvt.clientX - startX) / rect.width;
      const dy = (moveEvt.clientY - startY) / rect.height;

      const newX = Math.min(1 - region.width, Math.max(0, startRegX + dx));
      const newY = Math.min(1 - region.height, Math.max(0, startRegY + dy));

      onUpdate(kind, "x", Math.round(newX * 100));
      onUpdate(kind, "y", Math.round(newY * 100));
    };

    const onPointerUp = () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    };

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
  };

  const handleResizePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    e.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const startW = region.width;
    const startH = region.height;

    const onPointerMove = (moveEvt: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      const dw = (moveEvt.clientX - startX) / rect.width;
      const dh = (moveEvt.clientY - startY) / rect.height;

      const newW = Math.min(1 - region.x, Math.max(0.05, startW + dw));
      const newH = Math.min(1 - region.y, Math.max(0.05, startH + dh));

      onUpdate(kind, "width", Math.round(newW * 100));
      onUpdate(kind, "height", Math.round(newH * 100));
    };

    const onPointerUp = () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    };

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
  };

  return (
    <div
      className={`region-box ${kind}`}
      style={{
        left: `${region.x * 100}%`,
        top: `${region.y * 100}%`,
        width: `${region.width * 100}%`,
        height: `${region.height * 100}%`,
      }}
      onPointerDown={handlePointerDown}
    >
      <span>{title}</span>
      <span className="region-coords-badge">
        {Math.round(region.width * 100)}% × {Math.round(region.height * 100)}%
      </span>
      <div className="region-resize-handle" onPointerDown={handleResizePointerDown} />
    </div>
  );
}

function ClipPreview({ filePath, start, end, onClose }: {
  filePath: string;
  start: number;
  end: number;
  onClose: () => void;
}) {
  const [preview, setPreview] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setPreview("");
    setError("");
    invoke<string>("preview_clip", { videoPath: filePath, inSeconds: start, outSeconds: end })
      .then(data => { if (active) setPreview(data); })
      .catch(reason => { if (active) setError(String(reason)); });
    return () => { active = false; };
  }, [filePath, start, end, attempt]);
  return (
    <div className="clip-preview">
      {error ? <p role="alert">{error} <button className="text-button" onClick={() => setAttempt(n => n + 1)}>Retry</button></p>
        : preview ? <video src={preview} controls playsInline preload="metadata" aria-label="Preview selected time range"
            onError={() => setError("The preview could not be played.")} />
        : <p role="status">Preparing preview…</p>}
      <button className="text-button" onClick={onClose}>Close preview</button>
    </div>
  );
}

function ClipLibrary({
  candidates,
  sources,
  renderingCandidateId,
  onUpdateStatus,
  onTrimCandidate,
  onRenderClip,
  onReveal,
}: {
  candidates: Candidate[];
  sources: SourceLink[];
  renderingCandidateId: string | null;
  onUpdateStatus: (candidateId: string, status: CandidateStatus) => void;
  onTrimCandidate: (candidateId: string, inDelta: number, outDelta: number) => void;
  onRenderClip: (candidateId: string, outputAspectRatio: OutputAspectRatio, fullFrame: boolean) => void;
  onReveal: (path?: string) => void;
}) {
  const [outputAspectRatio, setOutputAspectRatio] = useState<OutputAspectRatio>("vertical");
  const [fullFrame, setFullFrame] = useState(true);
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  return (
    <section className="panel library-panel">
      <PanelHeading
        index="REVIEW / EXPORT"
        title="Candidate review queue"
        detail="Review moments, adjust IN/OUT boundaries, then render either a 9:16 vertical or 16:9 horizontal edit."
        badge={`${candidates.length} CANDIDATES`}
      />

      <div className="export-aspect-control">
        <span className="field-label">Output aspect ratio</span>
        <div className="priority-options">
          <button
            className={outputAspectRatio === "vertical" ? "priority active" : "priority"}
            onClick={() => setOutputAspectRatio("vertical")}
          >
            Vertical 9:16
          </button>
          <button
            className={outputAspectRatio === "horizontal" ? "priority active" : "priority"}
            onClick={() => setOutputAspectRatio("horizontal")}
          >
            Horizontal 16:9
          </button>
        </div>
      </div>

      <label className="field-label" htmlFor="export-layout">Video layout</label>
      <select id="export-layout" value={fullFrame ? "original" : "split"} onChange={e => setFullFrame(e.target.value === "original")}>
        <option value="original">Full video frame</option>
        <option value="split">Facecam and gameplay split</option>
      </select>

      {candidates.length === 0 ? (
        <EmptyState
          title="No candidate moments detected yet"
          detail="Open a video on the dashboard. Choose Find moments or select a time range."
        />
      ) : (
        <div className="candidate-grid">
          {candidates.map((candidate) => {
            const source = sourceForCandidate(candidate, sources);
            const isRendering = renderingCandidateId === candidate.id;
            const rangeKey = JSON.stringify([candidate.id, source?.media?.filePath, candidate.inSeconds, candidate.outSeconds]);
            const duration = Math.max(1, Math.round(candidate.outSeconds - candidate.inSeconds));

            return (
              <article className="candidate-card" key={candidate.id}>
                <div className="candidate-top">
                  <span className="candidate-id">{candidate.id.toUpperCase()}</span>
                  <span className={`candidate-status status-${candidate.status}`}>
                    {candidateStatusLabel(candidate.status)}
                  </span>
                </div>

                {/* Candidate preview frame thumbnail */}
                {candidate.previewFrame && (
                  <div className="candidate-thumbnail">
                    <img src={candidate.previewFrame} alt="Reaction preview" />
                    {candidate.score !== null && (
                      <span className="candidate-score-badge">{candidate.score}% SCORE</span>
                    )}
                  </div>
                )}

                <h3>{candidate.title}</h3>
                <p>{source?.label ?? "Source removed"}</p>

                {candidate.isMissingFile && (
                  <div className="missing-file-warning">
                    ⚠️ Source video file missing from disk. Relink file in Stream Monitor before rendering.
                  </div>
                )}

                {source?.media && !candidate.isMissingFile && (
                  previewKey === rangeKey ? (
                    <ClipPreview key={rangeKey} filePath={source.media.filePath} start={candidate.inSeconds}
                      end={candidate.outSeconds} onClose={() => setPreviewKey(null)} />
                  ) : <button className="secondary-button" onClick={() => setPreviewKey(rangeKey)}>PREVIEW MOMENT</button>
                )}

                {/* IN/OUT Trimming Controls */}
                <div className="candidate-trim-controls">
                  <div className="trim-group">
                    <span>IN:</span>
                    <button className="trim-btn" onClick={() => { setPreviewKey(null); onTrimCandidate(candidate.id, -1, 0); }}>-1s</button>
                    <span className="trim-timecode">{formatTimecode(candidate.inSeconds)}</span>
                    <button className="trim-btn" onClick={() => { setPreviewKey(null); onTrimCandidate(candidate.id, 1, 0); }}>+1s</button>
                  </div>
                  <div className="trim-group">
                    <span>OUT:</span>
                    <button className="trim-btn" onClick={() => { setPreviewKey(null); onTrimCandidate(candidate.id, 0, -1); }}>-1s</button>
                    <span className="trim-timecode">{formatTimecode(candidate.outSeconds)}</span>
                    <button className="trim-btn" onClick={() => { setPreviewKey(null); onTrimCandidate(candidate.id, 0, 1); }}>+1s</button>
                  </div>
                  <div className="trim-group">
                    <span>{duration}s DURATION</span>
                  </div>
                  {candidate.confidence && (
                    <span className={`confidence-badge confidence-${candidate.confidence.toLowerCase()}`}>
                      {candidate.confidence} CONFIDENCE
                    </span>
                  )}
                  {candidate.evidenceCoverage !== undefined && (
                    <span className="evidence-chip">
                      EVIDENCE: {candidate.evidenceCoverage}%
                    </span>
                  )}
                </div>

                {candidate.signals && (
                  <div className="signals-breakdown">
                    <div className="signal-chip">
                      <span>VOICE SURGE</span>
                      <strong>{candidate.signals.voiceIntensity}%</strong>
                    </div>
                    {candidate.signals.facialExpression !== null && (
                      <div className="signal-chip">
                        <span>FACIAL REACT</span>
                        <strong>{candidate.signals.facialExpression}%</strong>
                      </div>
                    )}
                    {candidate.signals.gameplayEvent !== null && (
                      <div className="signal-chip">
                        <span>GAMEPLAY ACT</span>
                        <strong>{candidate.signals.gameplayEvent}%</strong>
                      </div>
                    )}
                    <div className="signal-chip">
                      <span>CHAT SIGNAL</span>
                      <strong>{candidate.signals.chatReaction !== null ? `${candidate.signals.chatReaction}%` : "REDISTRIBUTED"}</strong>
                    </div>
                  </div>
                )}

                <div className="candidate-note">{candidate.note}</div>

                <div className="candidate-actions">
                  <button
                    className="secondary-button"
                    disabled={candidate.status === "rejected"}
                    onClick={() => onUpdateStatus(candidate.id, "rejected")}
                  >
                    REJECT
                  </button>
                  <button
                    className="secondary-button"
                    disabled={candidate.status === "approved" || candidate.status === "rendered"}
                    onClick={() => onUpdateStatus(candidate.id, "approved")}
                  >
                    APPROVE
                  </button>
                  <button
                    className="primary-button"
                    disabled={renderingCandidateId !== null || candidate.status === "rejected" || candidate.isMissingFile || !source?.media}
                    onClick={() => onRenderClip(candidate.id, outputAspectRatio, fullFrame)}
                  >
                    {isRendering ? "RENDERING..." : candidate.status === "rendered" ? `RE-RENDER ${outputAspectRatio === "vertical" ? "9:16" : "16:9"}` : `RENDER ${outputAspectRatio === "vertical" ? "9:16" : "16:9"} CLIP`}
                  </button>
                </div>

                {candidate.outputPath && (
                  <button className="primary-button full-button" onClick={() => onReveal(candidate.outputPath)}>
                    SHOW MP4 IN FINDER
                  </button>
                )}
                {candidate.packageDir && (
                  <div className="card-actions compact-actions">
                    <button
                      className="text-button"
                      onClick={() => onReveal(candidate.packageDir)}
                    >
                      📁 REVEAL DAVINCI PACKAGE IN FINDER
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <div className="pipeline-notice library-notice">
        <span>ⓘ</span>
        <strong>DaVinci Resolve Free 21.1 Workflow:</strong> When you render a clip, ClipForge creates a complete package with <code>timeline.fcpxml</code>, clean 48kHz audio, separated webcam/gameplay tracks, and animated ASS/SRT subtitles. In DaVinci Resolve, select <em>File &gt; Import &gt; Timeline...</em> and choose the generated <code>timeline.fcpxml</code>.
      </div>
    </section>
  );
}

function Settings({
  profiles,
  storageRoot,
  newProfileName,
  newProfileNotes,
  settings,
  onStorageRootChange,
  onNameChange,
  onNotesChange,
  onCreateProfile,
  onUpdateSettings,
  onOpenRoot,
}: {
  profiles: StreamerProfile[];
  storageRoot: string;
  newProfileName: string;
  newProfileNotes: string;
  settings: DetectionSettings;
  onStorageRootChange: (value: string) => void;
  onNameChange: (value: string) => void;
  onNotesChange: (value: string) => void;
  onCreateProfile: () => void;
  onUpdateSettings: (settings: DetectionSettings) => void;
  onOpenRoot: () => void;
}) {
  return (
    <div className="settings-layout">
      <section className="panel">
        <PanelHeading
          index="01 / PROFILES"
          title="Streamer profiles"
          detail="Each profile owns dedicated folders on disk (Candidates, Exports, DaVinci, Metadata) and custom region crops."
          badge={`${profiles.length} ACTIVE`}
        />

        <div className="setting-block">
          <label className="field-label">Streamer name</label>
          <input
            value={newProfileName}
            onChange={(event) => onNameChange(event.target.value)}
            placeholder="e.g. Kai Cenat, xQc, Tarik..."
          />
        </div>

        <div className="setting-block">
          <label className="field-label">Streamer notes</label>
          <textarea
            value={newProfileNotes}
            onChange={(event) => onNotesChange(event.target.value)}
            placeholder="Layout notes, facecam positioning, audio quirks..."
            rows={2}
          />
        </div>

        <button className="primary-button full-button" onClick={onCreateProfile}>
          CREATE STREAMER PROFILE
        </button>

        <div className="profile-list">
          {profiles.length === 0 ? (
            <p className="micro-copy">No profiles created yet. Create one above to organize clips on disk.</p>
          ) : (
            profiles.map((p) => (
              <div key={p.id} className="profile-row">
                <div>
                  <strong>{p.name}</strong>
                  <small>Folder: {p.folderName} · Facecam: {Math.round(p.regionProfile.facecam.width * 100)}% wide</small>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

      <section className="panel">
        <PanelHeading
          index="02 / STORAGE"
          title="Storage root path"
            detail="Main clip folder. New captures are grouped by start date and creator; destinations stay fixed for the session."
          badge="LOCAL SSD"
        />

        <div className="setting-block">
          <label className="field-label">Storage root directory</label>
          <div className="input-row">
            <input
              value={storageRoot}
              onChange={(event) => onStorageRootChange(event.target.value)}
            />
            <button className="secondary-button" onClick={onOpenRoot}>
              OPEN IN FINDER
            </button>
          </div>
          <span className="helper-text">
            Default: <code>~/Clips</code>. Layout: <code>YYYY-MM-DD/Creator/</code>. Existing sessions keep their original destination.
          </span>
        </div>

        <details className="disclosure"><summary>Manual detection settings</summary><SettingsCard settings={settings} onChange={onUpdateSettings} /></details>
      </section>
    </div>
  );
}

function SettingsCard({
  settings,
  onChange,
}: {
  settings: DetectionSettings;
  onChange: (settings: DetectionSettings) => void;
}) {
  const updateWeight = (index: number, value: number) => {
    const nextWeights = settings.weights.map((weight, i) =>
      i === index ? { ...weight, value: Math.max(0, Math.min(100, value)) } : weight
    );
    onChange({ ...settings, weights: nextWeights });
  };

  return (
    <section className="panel settings-panel">
      <PanelHeading
        index="ENGINE / TUNING"
        title="Detection threshold & priority"
        detail="Adjust the sensitivity of streamer reaction moment detection."
        badge={`${settings.threshold}% THRESHOLD`}
      />

      <div className="setting-block">
        <label className="field-label">Reaction threshold ({settings.threshold}%)</label>
        <input
          type="range"
          min="40"
          max="95"
          step="1"
          value={settings.threshold}
          onChange={(event) => onChange({ ...settings, threshold: Number(event.target.value) })}
        />
        <div className="range-labels">
          <span>40% (More clips)</span>
          <span>78% (Balanced)</span>
          <span>95% (Extreme reactions only)</span>
        </div>
      </div>

      <div className="setting-block">
        <label className="field-label">Detection priority</label>
        <div className="priority-options">
          {(["Normal", "High", "Critical"] as Priority[]).map((priority) => (
            <button
              key={priority}
              className={settings.priority === priority ? "priority active" : "priority"}
              onClick={() => onChange({ ...settings, priority })}
            >
              {priority}
            </button>
          ))}
        </div>
        <span className="helper-text">High (default: 78%) prioritizes strong streamer reactions.</span>
      </div>

      <div className="setting-block weights-block">
        <div className="setting-title">
          <label>Signal weights</label>
          <span className="editable-tag">EDITABLE</span>
        </div>
        {settings.weights.map((weight, index) => (
          <div className="weight-row" key={weight.name}>
            <span>{weight.name}</span>
            <input
              type="number"
              min="0"
              max="100"
              value={weight.value}
              onChange={(event) => updateWeight(index, Number(event.target.value))}
            />
            <span>%</span>
          </div>
        ))}
        <span className="helper-text">
          If a signal (e.g. chat) is not present in the media, its weight is automatically redistributed proportionately across active signals.
        </span>
      </div>
    </section>
  );
}

function AiCard({
  aiStatus,
  aiPrompt,
  aiResponse,
  aiBusy,
  onPromptChange,
  onTest,
}: {
  aiStatus: string;
  aiPrompt: string;
  aiResponse: string;
  aiBusy: boolean;
  onPromptChange: (value: string) => void;
  onTest: () => void;
}) {
  return (
    <section className="panel ai-panel">
      <PanelHeading
        index="AI / LOCAL ENGINE"
        title="Qwen 3.5 9B sidecar"
        detail="Local MLX inference engine running on Apple Silicon. Assists with clip title generation and reaction descriptions."
        badge={aiStatus.toUpperCase()}
      />
      <textarea
        value={aiPrompt}
        onChange={(event) => onPromptChange(event.target.value)}
        placeholder="Enter a prompt..."
        rows={3}
      />
      <button
        className="primary-button"
        onClick={onTest}
        disabled={aiBusy || aiStatus !== "Connected"}
      >
        {aiBusy ? "RUNNING..." : "TEST LOCAL AI"}
      </button>
      {aiResponse && <pre className="ai-response">{aiResponse}</pre>}
    </section>
  );
}

function IntakeForm({
  value,
  error,
  disabled,
  onChange,
  onAdd,
}: {
  value: string;
  error: string;
  disabled: boolean;
  onChange: (value: string) => void;
  onAdd: () => void;
}) {
  return (
    <div className="intake-wrap">
      <div className="input-row">
        <input
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && onAdd()}
          aria-label="YouTube or Twitch source link"
          placeholder="Paste a YouTube or Twitch link…"
          aria-invalid={Boolean(error)}
        />
        <button className="add-button" onClick={onAdd} disabled={disabled || !value.trim()}>
          + ADD LINK
        </button>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function PanelHeading({
  index,
  title,
  detail,
  badge,
}: {
  index: string;
  title: string;
  detail: string;
  badge: string;
}) {
  return (
    <div className="panel-heading">
      <div>
        <span className="section-index">{index}</span>
        <h3>{title}</h3>
        <p>{detail}</p>
      </div>
      <span className="live-indicator">{badge}</span>
    </div>
  );
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">↗</div>
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  );
}

function StatusPill({ status }: { status: SourceLink["status"] }) {
  return <span className={`status-pill status-${status}`}>{sourceStatusLabel(status)}</span>;
}

function RegionControls({
  kind,
  region,
  onChange,
}: {
  kind: RegionKind;
  region: NormalizedRegion;
  onChange: (kind: RegionKind, field: keyof NormalizedRegion, value: number) => void;
}) {
  const label = kind === "facecam" ? "Facecam region" : "Gameplay region";
  return (
    <div className="region-control-group">
      <h4>{label}</h4>
      {(["x", "y", "width", "height"] as Array<keyof NormalizedRegion>).map((field) => (
        <label className="coordinate-control" key={field}>
          <span>{field.toUpperCase()}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            value={Math.round(region[field] * 100)}
            onChange={(event) => onChange(kind, field, Number(event.target.value))}
          />
          <output>{Math.round(region[field] * 100)}%</output>
        </label>
      ))}
    </div>
  );
}

export default App;
