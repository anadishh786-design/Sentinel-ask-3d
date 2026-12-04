# Day 02 - Demo laptop check

Date: 2026-12-03

## Device and tools

- OS: Windows 11 Pro N, 64-bit, version 10.0.26200
- CPU: 13th Gen Intel(R) Core(TM) i3-1315U, 8 logical processors
- RAM: 7.7 GB visible
- Browser: VS Code Browser, Electron 43.8.10, Chrome 150.0.7871.250
- Python: 3.11.9
- Audio input: Intel Smart Sound Technology for Digital Microphones; the browser
  exposed `Default - Microphone Array (Intel(R) Smart Sound Technology for
  Digital Microphones)`.
- Local speech voices: Microsoft David, Ravi, Heera, Mark, and Zira; all were
  reported as local voices by browser speech synthesis.

## Checks

### 1. Microphone recording and playback

- **Tool/version:** Browser `getUserMedia` and `MediaRecorder` in the browser
  above.
- **Input:** Five-second recording prompt: “Check code zero zero zero one
  seven.”
- **Observed:** The initial microphone permission query reported `denied`, but
  the capture request was granted; a denied-request error was not observed. The
  first MediaRecorder/WebM attempt captured 5.02 seconds (80,474 bytes) but
  could not be played by the browser (`NotSupportedError: The element has no
  supported sources`). On recheck, Web Audio captured 237,568 samples at
  48,000 Hz (475,180-byte PCM/WAV; 5.03 seconds wall time; RMS 0.0013, peak
  0.0344). The user confirmed the PCM playback was audible and could be
  stopped.
- **Elapsed:** 5.03 seconds for the recheck recording.
- **Result:** **PASS** using PCM/WAV playback. The earlier WebM playback path
  remains unsupported in this browser.
- **Fallback:** Use typed input if recording is unavailable; use a WAV/Web
  Audio path rather than WebM playback in this browser.
- **Permission reset:** The user reported restoring the prior denied setting,
  but the embedded browser's Permissions API continued to report `granted`
  before and after the recheck, including after reload. The denied-request path
  and restoration could not be independently verified.

### 2. Local transcription

- **Tool/version:** faster-whisper 1.2.1, CTranslate2 4.9.1, `tiny.en` on CPU
  with int8; installed in a temporary environment, not the project.
- **Input:** The recheck's 4.949-second PCM/WAV recording; expected text:
  “Check code zero zero zero one seven.”
- **Observed:** The WebM attempt returned an empty transcript. On the PCM/WAV
  recheck, both runs returned `0 0 1 7`. This differs from the spoken example:
  the expected identifier `00017` was transcribed as `0017`, and “Check code”
  was omitted.
- **Elapsed:** Recheck model download 109.119 seconds; model startup 0.876
  seconds; first inference 1.008 seconds; repeat inference 0.706 seconds.
  Download and inference times are reported separately.
- **Result:** **FAIL** - the identifier changed, so the transcript is not safe
  to use as an exact code.
- **Fallback:** Continue with typed fixtures and require confirmation of
  identifiers before using transcription in a live demo.

### 3. Speech output

- **Tool/version:** Browser speech synthesis; selected local voice Microsoft
  David - English (United States) (`en-US`).
- **Input:** “Sentinel test complete.”
- **Observed:** On recheck, the user confirmed that speech was audible and
  could be stopped. The selected voice is reported as a local voice; the
  browser exposed five local voices.
- **Elapsed:** Not measured.
- **Result:** **PASS**.
- **Fallback:** Display the phrase as text if audio output is unavailable.

### 4. Local model

- **Tool/version:** Ollama was not found on PATH; no Ollama version or model was
  available.
- **Input:** Intended check: `ollama run qwen2.5:0.5b`, asking for a one-line
  reply to “Reply with SENTINEL_OK.”
- **Observed:** The Ollama executable was not found, so the command was not
  run. No model download or inference time/output is available.
- **Elapsed:** Not applicable.
- **Result:** **BLOCKED** - Ollama is not installed or available on PATH.
- **Fallback:** Use typed fixtures until Ollama is available.

### 5. 3D sample

- **Tool/version:** CSS 3D rotating-cube sample in the browser above; WebGL 2
  capability checked in the same browser.
- **Input:** Open and observe the rotating cube.
- **Observed:** Recheck confirmed the cube's rotation animation was running and
  a WebGL 2 context was available.
- **Elapsed:** Not measured.
- **Result:** **PASS**.
- **Fallback:** Use a static figure if the sample fails on the demo browser.

## App smoke check

- The home page displayed the “Sentinel Ask 3D” heading.
- `GET http://127.0.0.1:8000/health` returned HTTP 200 with
  `{"status":"ok"}`.
