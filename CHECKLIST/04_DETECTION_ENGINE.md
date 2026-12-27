# ClipForge Multi-Signal Reaction Detection Engine Specification

## 1. Executive Overview

The ClipForge Detection Engine is a local-first, multi-modal signal processing architecture designed specifically for gaming livestream VODs where streamer webcam and gameplay are multiplexed into a single video stream.

Unlike naive clipping tools that rely solely on raw audio loudness (which falsely triggers on gameplay explosions, gunshots, or loud cutscenes), ClipForge evaluates **three independent physical signals** plus optional platform chat corroboration:

1. **Vocal Energy & Speech-Band Surge**: Streaming 16-bit mono 16kHz PCM audio analyzed in 500ms sliding windows using Zero-Crossing Rate (ZCR) filtering to isolate human vocal tract frequencies (150 Hz – 3500 Hz) and reject sub-bass game explosions (< 120 Hz).
2. **Facecam Visual Motion Dynamics**: Optical frame-difference analysis using OpenCV (`cv2.absdiff` and adaptive thresholding) targeted exclusively within the normalized Facecam bounding box defined in Region Studio.
3. **Gameplay Scene Action Density**: FFmpeg scene cut and visual entropy analysis (`select='gt(scene,0.30)'`) targeted exclusively within the normalized Gameplay bounding box.
4. **Platform Chat Density (Optional/Redistributed)**: External chat log or Twitch clips density when available.

---

## 2. Signal Mathematics & Extraction

### 2.1 Voice Intensity with Speech-Band Zero-Crossing Rate (ZCR)

Raw RMS volume alone causes false positives during loud game action. The ClipForge detector processes uncompressed PCM audio extracted via FFmpeg (`-vn -ac 1 -ar 16000 -f s16le`):

$$\text{RMS} = \sqrt{\frac{1}{N} \sum_{i=1}^{N} s_i^2}$$

$$\text{ZCR} = \frac{1}{N-1} \sum_{i=1}^{N-1} \mathbb{I}\left(\operatorname{sgn}(s_i) \neq \operatorname{sgn}(s_{i+1})\right)$$

Where:
- $N = 8000$ samples per 0.5-second chunk.
- For speech audio sampled at 16,000 Hz, human vocal sounds typically produce $\text{ZCR} \in [0.03, 0.40]$ (corresponding to frequencies between $\sim 240\text{ Hz}$ and $3200\text{ Hz}$).
- Sub-bass game rumble (< 120 Hz) yields $\text{ZCR} < 0.015$.
- If $\text{ZCR} < 0.015$, the energy is classified as low-frequency rumble, and the voice intensity is penalized by a scaling factor of $0.15$.
- When $\text{ZCR} \ge 0.03$, the normalized speech score is computed as:
  $$S_{\text{voice}} = \min\left(100.0, \frac{\text{RMS}}{1200.0} \times 100.0\right)$$

### 2.2 Facecam Optical Motion Analysis

When a streamer reacts to an unexpected game event (jump scare, clutch victory, funny glitch), their physical posture and facial features exhibit sudden displacement (head movements, hands on face, laughing, leaning back).

To measure this without incurring the 300+ ms latency of heavy 3D facial landmark networks on 6-hour streams, ClipForge utilizes normalized spatial optical differencing via OpenCV:

1. Target frames at $t - 0.5\text{s}$, $t$, and $t + 0.5\text{s}$ are extracted from the source media.
2. The frames are cropped to the normalized Facecam region:
   $$\text{ROI} = \left[y \cdot H : (y + h) \cdot H, \; x \cdot W : (x + w) \cdot W\right]$$
3. Grayscale conversion and Gaussian blur ($\sigma = 21$) eliminate sensor noise.
4. Absolute frame differencing computes pixel displacement:
   $$\Delta(x, y) = \left| I_t(x, y) - I_{t-1}(x, y) \right|$$
5. Binary thresholding ($\tau = 25$) yields active motion pixels:
   $$\text{Motion Score} = \min\left(100.0, \frac{\sum \mathbb{I}(\Delta > \tau)}{\text{Area}_{\text{ROI}}} \times 400.0\right)$$

### 2.3 Gameplay Scene Action Density

Gameplay events (explosions, respawn screens, victory animations) produce rapid color distribution shifts and scene cuts.

ClipForge invokes FFmpeg with the `scene` detection filter confined strictly to the Gameplay ROI:
$$\text{Filter} = \text{crop}=w:h:x:y, \text{select}='gt(scene, 0.30)'$$
The number of scene cuts per 10-second candidate window maps to:
$$S_{\text{gameplay}} = \min(100.0, \text{scene\_cuts} \times 25.0)$$

---

## 3. Dynamic Weight Redistribution

When an external signal is unavailable (such as live chat logs or Twitch clip API data for offline video files), ClipForge **does not** assume 0% or inject synthetic random values. Instead, it dynamically redistributes the missing signal's weight proportionately among the verified active signals.

Let active signals have weights $w_i \in \mathcal{W}_{\text{active}}$ and inactive signals have weights $w_j \in \mathcal{W}_{\text{inactive}}$.

$$\text{Scale Factor } \gamma = \frac{100.0}{\sum_{i \in \text{active}} w_i}$$

$$w_i' = w_i \times \gamma \quad \implies \quad \sum_{i \in \text{active}} w_i' = 100.0$$

The composite score is then strictly bounded and grounded in actual media evidence:
$$S_{\text{composite}} = \sum_{i \in \text{active}} \left(\frac{w_i'}{100.0} \times S_i\right)$$

---

## 4. D-007 Corroboration Rule (False Positive Prevention)

In single-signal clipping architectures, loud in-game combat noise creates dozens of low-value clips. Under the ClipForge **D-007 Corroboration Rule**:

1. A candidate can **only** receive **High** or **Critical** priority if at least **two independent signals** meet or exceed $60.0$:
   $$\text{Priority} \in \{\text{High}, \text{Critical}\} \iff \left| \{i \in \{\text{voice}, \text{facecam}, \text{gameplay}\} : S_i \ge 60.0\} \right| \ge 2$$
2. If only one signal spikes (e.g. gameplay explosion $S_{\text{gameplay}} = 92$ while streamer voice $S_{\text{voice}} = 24$ and facial motion $S_{\text{face}} = 18$), the candidate is strictly capped at **Normal priority** and flagged with explanatory notes:
   *`"High gameplay action detected, but streamer vocal and physical reaction remained low."`*
3. Every candidate outputs an **Evidence Availability** percentage reflecting the share of enabled signal weight that was actually measured:
   $$\text{Evidence Availability} = \frac{\text{Available Enabled Weight}}{\text{Configured Enabled Weight}} \times 100\%$$
   This is not temporal media coverage.

---

## 5. Streaming Memory Safety on Apple Silicon (16 GB Unified Memory)

To ensure ClipForge runs continuously on a 16 GB MacBook Pro M5 without swap memory contention or thermal throttling:

1. **No In-Memory Media Buffering**: FFmpeg PCM audio is consumed via a streaming Rust `BufReader` in 8,192-byte chunks (0.5-second windows). Peak memory during audio scanning is $< 5\text{ MB}$.
2. **Sequential Frame Inspection**: OpenCV facecam analysis inspects discrete keyframes on demand rather than loading full video streams into RAM.
3. **Hardware-Accelerated VideoToolbox**: Render pipelines use macOS VideoToolbox (`h264_videotoolbox -b:v 6500k`) which offloads 1080x1920 encoding to Apple Silicon's dedicated Media Engine hardware, consuming zero CPU cycles and $< 80\text{ MB}$ working RAM.
4. **Isolated MLX Process**: The MLX Qwen 3.5 9B sidecar operates in a separate process with Metal memory cache cleanup after each inference call.
