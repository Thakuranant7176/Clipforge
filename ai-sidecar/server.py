from fastapi.middleware.cors import CORSMiddleware
from editor_api import router as editor_router
import job_queue,render_engine,model_lab,system_api
from browser_session import router as browser_router
from quality_api import router as quality_router
from feedback import router as feedback_router
from live_capture import router as live_router, stop_all
from smart_capture import router as smart_router, stop_all as stop_smart
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from numbers import Real
import math
from threading import Lock
from fastapi import FastAPI, HTTPException
import model_setup,inference,overnight,distribution,social
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging
import time
import json
import re
import os
# Whisper launches ffmpeg by name, including when this service starts outside Tauri.
_managed_bin=Path(os.environ.get("CLIPFORGE_ENGINE",Path.home()/"Library/Application Support/ClipForge"))/"runtime/bin"
if (_managed_bin/"ffmpeg").is_file():os.environ["PATH"]=str(_managed_bin)+os.pathsep+os.environ.get("PATH","")

# MLX & Vision libraries
load = generate = None

try:
    import mlx_whisper
except ImportError:
    mlx_whisper = None

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("clipforge-sidecar")
from logging.handlers import RotatingFileHandler
class LocalLogFormatter(logging.Formatter):
    def format(self,record):
        return json.dumps({'time':record.created,'level':record.levelname,'component':record.name,'message':record.getMessage(),'exception':self.formatException(record.exc_info) if record.exc_info else None})
_log_dir=Path.home()/"Library/Application Support/ClipForge/Logs"
_log_dir.mkdir(parents=True,exist_ok=True)
_log_handler=RotatingFileHandler(_log_dir/'sidecar.jsonl',maxBytes=2*1024**2,backupCount=3)
_log_handler.setFormatter(LocalLogFormatter());logging.getLogger().addHandler(_log_handler)

_choice = model_setup.preference()
MODEL_ID = "mlx-community/" + model_setup.choices[_choice] if _choice else None
WHISPER_MODEL = "mlx-community/whisper-small-mlx"

model = None
processor = None
model_error = None
startup_fallback = None
model_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clipforge-mlx")
model_future = None
load_lock = Lock()
transcribe_lock = Lock()


def model_source(repo_id):
    """Open complete cached weights directly, including when the Mac is offline."""
    try:
        name = repo_id.split("/")[-1]
        folder = model_setup.snapshot(name)
        if any(model_setup.missing(name)):
            raise ValueError("Incomplete model")
        if repo_id == MODEL_ID:
            index = json.loads((folder / "model.safetensors.index.json").read_text())
            files = set(index["weight_map"].values()) | {"tokenizer.json", "config.json", "processor_config.json"}
            if all((folder / name).is_file() for name in files):
                return str(folder)
        elif (folder / "weights.npz").is_file() or (folder / "weights.safetensors").is_file():
            return str(folder)
    except (OSError, KeyError, ValueError):
        pass
    raise RuntimeError("Required model is not cached: "+repo_id+". Model downloads require explicit setup; existing footage is preserved.")


def load_qwen():
    global model, processor, model_error, load, generate
    try:
        if load is None:
            from mlx_vlm import load, generate
        if mlx_whisper is None:raise RuntimeError("Speech model loader unavailable")
        for name in (model_setup.voice,MODEL_ID.split("/")[-1]):
            model_setup.ensure(name)
        model_source(WHISPER_MODEL)
        loaded_model, loaded_processor = load(model_source(MODEL_ID))
        current=next(r for r in model_lab.registry() if r['id']==model_lab.selected())
        if current.get('adapter') and MODEL_ID==model_lab.MODEL_VERSION:
            from mlx_vlm.trainer.peft.utils import load_adapters
            try:loaded_model=load_adapters(loaded_model,current['adapter'])
            except Exception:
                logger.exception('Adapter unavailable; restoring baseline')
                with model_lab.connect() as db:db.execute("UPDATE model_selection SET model_id='ClipForge-Qwen-v0' WHERE id=1")
                del loaded_model
                import gc;gc.collect()
                loaded_model,loaded_processor=load(model_source(MODEL_ID))
        processor, model = loaded_processor, loaded_model
        inference.resident=MODEL_ID.split("/")[-1]
        model_error = None
        logger.info("Qwen model ready.")
    except Exception as exc:
        model_error = str(exc)
        logger.exception("Qwen model initialization failed.")


def unload_model():
    global model,processor
    model=None;processor=None
    inference.resident=None
    import gc;gc.collect()
    import mlx.core as mx;mx.clear_cache()


def reload_model(adapter=None):
    global model,processor,model_error
    unload_model()
    try:
        model,processor=load(model_source(MODEL_ID))
        if adapter:
            from mlx_vlm.trainer.peft.utils import load_adapters
            model=load_adapters(model,adapter)
        model_error=None
    except Exception as exc:
        unload_model();model,processor=load(model_source(MODEL_ID));model_error='Adapter failed; baseline restored: '+str(exc)
        with model_lab.connect() as db:db.execute("UPDATE model_selection SET model_id='ClipForge-Qwen-v0' WHERE id=1")


def boot_model():
    global MODEL_ID,startup_fallback
    load_qwen()
    if model is not None or model_lab.selected()!='ClipForge-Qwen-v0':return
    requested=MODEL_ID
    backup=model_setup.choices['small']
    if requested==model_setup.repo(backup) or any(model_setup.missing(backup)):return
    unload_model()
    MODEL_ID=model_setup.repo(backup)
    load_qwen()
    if model is None:
        MODEL_ID=requested
    else:
        startup_fallback='Could not load '+requested.split('/')[-1]+'. Using the installed '+backup+' until you repair or reselect the model.'

def start_qwen():
    global model_future
    if inference.switching.is_set() or not MODEL_ID or model_setup.progress['busy']:return
    with load_lock:
        if model is None and (model_future is None or model_future.done()):
            model_future = model_worker.submit(boot_model)


def generate_reply(prompt, max_tokens):
    if model_lab.active():raise HTTPException(409,"Model Lab exclusive mode is active; finish or cancel it before inference")
    if model is None:
        start_qwen()
        raise HTTPException(status_code=503, detail=model_error or "Qwen is loading.")

    job=inference.current_job.get()
    def infer():
        if inference.interrupted(job):raise InterruptedError('Source paused before review.')
        formatted = processor.apply_chat_template(
            [{"role": "user", "content": prompt}], tokenize=False,
            add_generation_prompt=True, enable_thinking=False,
        )
        budget=4096 if inference.resident==inference.small else 8192
        if inference.resident==model_setup.expert:
            store=model.language_model.model.layers[0].mlp.switch_mlp.store
            store.cancel=lambda:inference.interrupted(job)
            try:
                return generate(model, processor, formatted, max_tokens=max_tokens, max_kv_size=budget,
                                prefill_step_size=1024, verbose=False)
            finally:
                store.cancel=None
        return generate(model, processor, formatted, max_tokens=max_tokens, max_kv_size=budget, verbose=False)

    return model_worker.submit(infer).result()

@asynccontextmanager
async def lifespan(app: FastAPI):
    system_api.restore_on_start()
    import session_cleanup
    session_cleanup.recover()
    from quality_store import recover_exports
    recover_exports()
    start_qwen()
    job_queue.handlers["render"]=render_engine.render
    for kind in ("training","compatibility","model-evaluation"):
        job_queue.handlers[kind]=lambda p,c,u,k=kind:model_lab.run(p,c,u,k)
    job_queue.start()
    social.start()
    import threading
    threading.Thread(target=performance.loop,daemon=True,name='clipforge-metrics').start()
    overnight.launch()
    research.start()
    yield
    research.shutdown()
    overnight.shutdown()
    social.shutdown()
    job_queue.stop()
    stop_smart()
    stop_all()
    model_worker.shutdown(wait=False, cancel_futures=True)

app = FastAPI(
    title="ClipForge Local AI Sidecar",
    version="0.15.6",
    lifespan=lifespan
)

import research,scouting,report
app.include_router(report.router)
app.include_router(research.router)
app.include_router(model_setup.router)
app.include_router(system_api.router)
app.include_router(model_lab.router)
app.include_router(editor_router)
app.include_router(job_queue.router)
app.include_router(browser_router)
app.include_router(live_router)
app.include_router(quality_router)
app.include_router(feedback_router)
app.include_router(smart_router)
app.include_router(overnight.router)
app.include_router(distribution.router)
app.include_router(social.router)
import preferences, model_library, performance
app.include_router(performance.router)
app.include_router(preferences.router)
app.include_router(model_library.router)
import music_api,creative
app.include_router(creative.router)
app.include_router(music_api.router)

from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
origins=[
        "tauri://localhost",
        "http://tauri.localhost",
        "http://localhost:1420",
        "http://127.0.0.1:1420",
    ]

@app.middleware("http")
async def local_only(request,call_next):
    origin=request.headers.get("origin")
    if origin and origin not in origins and origin!="http://"+request.headers.get("host",""):
        return JSONResponse({"detail":"Unknown origin"},status_code=403)
    return await call_next(request)

app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
app.add_middleware(
    CORSMiddleware,allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)
    max_tokens: int = Field(default=256, ge=1, le=2048)

class EvaluateReactionRequest(BaseModel):
    streamer: str = Field(default="Streamer")
    time_label: str = Field(default="00:00")
    vocal_score: float = Field(default=80.0, ge=0.0, le=100.0)
    facecam_motion: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    gameplay_activity: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    overall_score: float = Field(default=80.0, ge=0.0, le=100.0)
    transcript: Optional[str] = Field(default=None)
    context: Optional[str] = Field(default=None)
    max_tokens: int = Field(default=200, ge=20, le=512)

class TranscribeRequest(BaseModel):
    audio_path: str = Field(description="Path to local 16kHz WAV or audio file")
    in_seconds: Optional[float] = Field(default=None, ge=0.0)
    out_seconds: Optional[float] = Field(default=None, ge=0.0)
    model_name: str = Field(default=WHISPER_MODEL)

class VisualMotionRequest(BaseModel):
    video_path: str
    facecam_norm: Dict[str, float]  # {x, y, width, height}
    timestamps: List[float]  # Sample timestamps around reaction

@app.get("/hardware")
def hardware():return inference.hardware()

@app.get("/health")
def health():
    return {
        "status": ("loading" if model_setup.progress['busy'] else "setup" if not MODEL_ID or any(model_setup.missing(model_setup.voice))
                   else "ready" if model is not None or inference.switching.is_set() else "error" if model_error else "loading"),
        "detail": model_error,
        "service": "clipforge-ai",
        "model": MODEL_ID,
        "engine": "MLX",
        "resident":inference.resident,
        "fallback":startup_fallback,
        "mlx_whisper_available": mlx_whisper is not None,
        "opencv_available": cv2 is not None
    }

@app.post("/generate")
def generate_text(request: GenerateRequest):
    try:
        start = time.time()
        result = generate_reply(request.prompt, request.max_tokens)
        elapsed = round(time.time() - start, 2)
        return {
            "success": True,
            "response": result.text,
            "elapsed_seconds": elapsed,
            "model": MODEL_ID
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Text generation failed")
        raise HTTPException(status_code=500, detail=str(exc))

@app.post("/transcribe")
def transcribe_audio(request: TranscribeRequest):
    if model_lab.active():raise HTTPException(409,"Model Lab exclusive mode is active")
    with transcribe_lock:
        return model_worker.submit(_transcribe_audio,request).result()


def _asr_number(value, places):
    # MLX alignment uses NumPy scalars. round(np.float64(...)) still returns
    # a NumPy value, while the JSON cache always decodes a native float.
    if isinstance(value,bool) or not isinstance(value,Real) or not math.isfinite(value):
        raise ValueError('Speech recognition returned a missing or invalid numeric value.')
    return round(float(value),places)


def _transcribe_audio(request: TranscribeRequest):
    """
    Stage D: Real Local ASR with word-level timestamps using mlx-whisper on Apple Silicon Metal.
    """
    if mlx_whisper is None:
        raise HTTPException(
            status_code=501,
            detail="mlx-whisper is not installed in the sidecar environment."
        )

    if not os.path.exists(request.audio_path):
        raise HTTPException(status_code=404, detail=f"Audio file not found: {request.audio_path}")

    try:
        start = time.time()
        logger.info(f"Transcribing {request.audio_path} using {request.model_name}...")

        # Transcribe with word-level timestamps
        result = mlx_whisper.transcribe(
            request.audio_path,
            path_or_hf_repo=model_source(request.model_name),
            word_timestamps=True,
        )
        elapsed = round(time.time() - start, 2)

        # Normalize words output
        words_out = []
        full_text = result.get("text", "").strip()

        for seg in result.get("segments", []):
            seg_words = seg.get("words", [])
            for w in seg_words:
                cleaned_word = w.get("word", "").strip()
                if cleaned_word:
                    words_out.append({
                        "text": cleaned_word,
                        "start": _asr_number(w.get("start"), 3),
                        "end": _asr_number(w.get("end"), 3),
                        "confidence": _asr_number(w.get("probability", 1.0), 2)
                    })

        return {
            "success": True,
            "text": full_text,
            "words": words_out,
            "segment_count": len(result.get("segments", [])),
            "elapsed_seconds": elapsed
        }

    except Exception as exc:
        logger.exception("Transcription failed")
        raise HTTPException(status_code=500, detail=str(exc))

@app.post("/evaluate_reaction")
def evaluate_reaction(request: EvaluateReactionRequest):
    """
    Stage E: Contextual AI Moment Evaluation using MLX Qwen 3.5 9B 4-bit.
    Grounded in real transcript words and measured facecam/gameplay/vocal signals.
    """
    evidence_context = []
    evidence_context.append(f"- Streamer: {request.streamer}")
    evidence_context.append(f"- Timestamp: {request.time_label}")
    evidence_context.append(f"- Measured Vocal Surge: {request.vocal_score:.1f}/100")
    if request.facecam_motion is not None:
        evidence_context.append(f"- Measured Facecam Activity: {request.facecam_motion:.1f}/100")
    if request.gameplay_activity is not None:
        evidence_context.append(f"- Gameplay Action Level: {request.gameplay_activity:.1f}/100")
    evidence_context.append(f"- Combined Detection Score: {request.overall_score:.1f}/100")

    if request.transcript:
        evidence_context.append(f"- Recognized Speech Transcript: \"{request.transcript}\"")
    if request.context:
        evidence_context.append(f"- Additional Context: {request.context}")

    context_str = "\n".join(evidence_context)

    prompt = (
        f"You are ClipForge AI, an expert YouTube Shorts and Instagram Reels video editor for gaming streamers.\n"
        f"Analyze this streamer reaction moment using the genuine measured signals below:\n"
        f"{context_str}\n\n"
        f"Provide a concise JSON response strictly formatted as:\n"
        f"```json\n"
        f"{{\n"
        f"  \"title\": \"HIGH-CTR PUNCHY TITLE IN ALL CAPS (5 to 8 words)\",\n"
        f"  \"description\": \"1 engaging sentence explaining what happened and the streamer's reaction.\",\n"
        f"  \"viral_hook\": \"3 to 5 words for opening caption hook\",\n"
        f"  \"moment_category\": \"Rage | Clutch | Laughter | Jumpscare | Insane Reaction | Victory\",\n"
        f"  \"tags\": [\"#gaming\", \"#streamer\", \"#shorts\"]\n"
        f"}}\n"
        f"```\n"
        f"Response (valid JSON only):"
    )

    try:
        start = time.time()
        result = generate_reply(prompt, request.max_tokens)
        elapsed = round(time.time() - start, 2)
        raw_text = result.text.strip()

        # Parse JSON from response
        parsed_json = None
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            try:
                parsed_json = json.loads(match.group(0))
            except Exception:
                pass

        if not parsed_json or not isinstance(parsed_json, dict):
            # Fallback grounded title
            speech_kicker = f": \"{request.transcript[:30]}...\"" if request.transcript else ""
            parsed_json = {
                "title": f"{request.streamer.upper()} INSANE REACTION AT {request.time_label}",
                "description": f"{request.streamer} reacts with {request.overall_score:.0f}% intensity at {request.time_label}{speech_kicker}.",
                "viral_hook": "WAIT FOR THE REACTION",
                "moment_category": "Insane Reaction",
                "tags": ["#gaming", f"#{request.streamer.lower().replace(' ', '')}", "#streamer", "#shorts"]
            }

        return {
            "success": True,
            "evaluation": parsed_json,
            "raw_response": raw_text,
            "elapsed_seconds": elapsed
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Reaction evaluation failed")
        raise HTTPException(status_code=500, detail=str(exc))

@app.post("/analyze_facecam_motion")
def analyze_facecam_motion(request: VisualMotionRequest):
    """
    Stage B3: Genuine Facecam Optical/Pixel Motion Analysis using OpenCV.
    Samples frames around the peak timestamp strictly inside the Facecam crop region.
    """
    if cv2 is None or np is None:
        raise HTTPException(status_code=501, detail="OpenCV not installed in sidecar environment.")

    if not os.path.exists(request.video_path):
        raise HTTPException(status_code=404, detail="Video file not found.")

    try:
        cap = cv2.VideoCapture(request.video_path)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Could not open video file.")

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        total_h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)

        # Calculate pixel coordinates for facecam crop
        fc = request.facecam_norm
        fx = int(fc.get("x", 0.67) * total_w)
        fy = int(fc.get("y", 0.04) * total_h)
        fw = int(fc.get("width", 0.29) * total_w)
        fh = int(fc.get("height", 0.28) * total_h)

        # Clamping
        fx = max(0, min(int(total_w) - 10, fx))
        fy = max(0, min(int(total_h) - 10, fy))
        fw = max(10, min(int(total_w) - fx, fw))
        fh = max(10, min(int(total_h) - fy, fh))

        scores = []
        for ts in request.timestamps:
            # Sample 3 frames: ts - 0.5s, ts, ts + 0.5s
            frames = []
            for delta in [-0.5, 0.0, 0.5]:
                sample_t = max(0.0, ts + delta)
                cap.set(cv2.CAP_PROP_POS_MSEC, sample_t * 1000.0)
                ret, frame = cap.read()
                if ret and frame is not None:
                    # Crop facecam region and resize to 160x160 for fast optical diff
                    crop = frame[fy:fy+fh, fx:fx+fw]
                    if crop.size > 0:
                        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                        small = cv2.resize(gray, (160, 160))
                        frames.append(small)

            if len(frames) >= 2:
                # Compute absolute frame difference between consecutive frames
                diff1 = cv2.absdiff(frames[0], frames[1])
                diff_val = np.mean(diff1)
                if len(frames) == 3:
                    diff2 = cv2.absdiff(frames[1], frames[2])
                    diff_val = (diff_val + np.mean(diff2)) / 2.0

                # A still facecam contributes little evidence. Do not invent a
                # minimum score merely because a frame was readable.
                norm_score = min(100.0, max(0.0, (diff_val - 3.0) * 4.0))
                scores.append(round(norm_score, 1))

        cap.release()
        return {
            "success": True,
            "motion_scores": scores,
            "average_motion": round(sum(scores) / len(scores), 1) if scores else None
        }

    except Exception as exc:
        logger.exception("Facecam motion analysis failed")
        raise HTTPException(status_code=500, detail=str(exc))
