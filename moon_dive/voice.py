"""Voice commands for Moon Dive (Bangla + English, free).

Engine choice, honestly:
- Default is Google Web Speech through the SpeechRecognition library.
  It is free, needs no API key or card, runs fine on a weak PC, and
  understands Bangla (bn-BD) and English (en-US) well. The tradeoffs:
  it needs internet, and the short audio clip is sent to Google for
  transcription (the same free endpoint Chrome uses). It is an
  unofficial free service, so it can rate-limit or change.
- Offline Whisper (faster-whisper tiny/base) was evaluated and NOT made
  the default: the model download is 75-150 MB, Bangla accuracy on the
  tiny/base models is weak, and transcription on a weak CPU is slow.
  It stays a possible future option for fully offline use.

Recording (fixed Dec 21, 2026): we do NOT use SpeechRecognition's
listen() energy gate. The old code calibrated ambient noise for 0.5s
and then waited for speech louder than that threshold; in a room with
a fan/TV the threshold ended up above the user's voice, listen()
timed out, and the app wrongly said "No speech heard" even though
the mic worked fine in other apps. Now we record a fixed window of
raw audio from the moment Voice is pressed, stop after a pause once
speech is heard, and log the device name and audio level.

Second fix (same day, from a real PC test): the Windows default was
the Camo virtual mic, which recorded digital silence (peak 0) for
the full 8 seconds, while the real Realtek mic recorded extremely
quiet audio (peak RMS 283 of 32768) that Google could not hear, and
two other devices failed to open with PortAudio error -9999. So now:
real mics (Realtek/headset) are tried before virtual ones (Camo),
a device giving digital zero is abandoned after 2 seconds, quiet
but non-zero audio is cleaned up (DC removal, high-pass, gentle
noise gate) and gain-normalized before transcription, and a device
that fails to open is only logged; the user sees one summary popup
at the end only if every device failed.

Safety: this module only turns speech into text. It never runs a task.
The GUI puts the text in the task box and the user presses Run.
"""

from __future__ import annotations

import math
from array import array

# Settings value -> recognition languages to try, in order.
# "auto" tries Bangla first (mixed Bangla/English commands are common
# for our users), then English if Bangla hears nothing usable.
LANGUAGE_CANDIDATES = {
    "auto": ["bn-BD", "en-US"],
    "bn-BD": ["bn-BD"],
    "en-US": ["en-US"],
}

INSTALL_HINT = (
    "Voice needs two free packages. Open Command Prompt in the "
    "Moon Dive folder and run:\n"
    "py -3.12 -m pip install SpeechRecognition PyAudio\n"
    "Then restart Moon Dive."
)

# 16-bit audio levels (full scale 32768). Speech near a mic is
# usually RMS 500-8000; a silent/wrong device sits under ~100.
SPEECH_RMS = 180        # chunk counts as speech above this
SILENCE_PEAK_RMS = 120  # whole clip below this = wrong/silent device
QUIET_PEAK_RMS = 400    # clip below this may be the wrong device
MAX_RECORD_SECONDS = 8.0
MIN_RECORD_SECONDS = 2.5
PAUSE_AFTER_SPEECH = 1.2
MAX_DEVICES_TO_TRY = 4
ZERO_ABORT_SECONDS = 2.0  # digital-zero device: give up this fast

# Gain normalization: bring the (99.5th percentile) sample peak up
# to ~85% of full scale, but never amplify more than MAX_GAIN, so a
# clip that is pure faint noise does not become loud pure noise.
TARGET_PEAK = 0.85 * 32767
MAX_GAIN = 50.0

# Windows alias devices that just mirror the default input; trying
# them again after the default is pointless if real devices exist.
_ALIAS_NAMES = ("microsoft sound mapper", "primary sound capture")
# Inputs that rarely carry the user's voice; try them last, even if
# Windows has one of them set as the default. Camo is a virtual mic
# fed by a phone app; when the phone is not streaming it records
# perfect digital silence, which wasted a full window in testing.
_LOW_PRIORITY = ("stereo mix", "what u hear", "line in", "virtual",
                 "camo")


class VoiceError(Exception):
    """Friendly, user-facing voice failure."""


def candidate_languages(setting: str | None) -> list[str]:
    return list(LANGUAGE_CANDIDATES.get(str(setting or "auto"), ["bn-BD", "en-US"]))


def normalize_transcript(text: str) -> str:
    """Trim and collapse whitespace; keep the words exactly as heard."""
    return " ".join(str(text or "").split()).strip()


# ---------- audio level helpers (pure, unit-tested) ----------

def chunk_rms(data: bytes, channels: int = 1) -> float:
    """RMS level of 16-bit PCM bytes (first channel if multichannel)."""
    samples = array("h")
    samples.frombytes(data[: len(data) - (len(data) % 2)])
    if channels > 1:
        samples = samples[::channels]
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def to_mono(data: bytes, channels: int) -> bytes:
    if channels <= 1:
        return data
    samples = array("h")
    samples.frombytes(data[: len(data) - (len(data) % 2)])
    mono = array("h", samples[::channels])
    return mono.tobytes()


def sample_peak(data: bytes) -> int:
    """Largest absolute 16-bit sample value (0 = digital silence)."""
    samples = array("h")
    samples.frombytes(data[: len(data) - (len(data) % 2)])
    return max((abs(s) for s in samples), default=0)


def enhance_pcm(data: bytes, rate: int) -> tuple[bytes, dict]:
    """Clean up and gain-normalize mono 16-bit PCM (stdlib only).

    Steps: remove DC offset, one-pole high-pass at ~90 Hz (kills
    mains hum and fan rumble below speech), a gentle noise gate on
    quiet chunks when the clip has real dynamic range, then amplify
    so the 99.5th-percentile sample peak reaches TARGET_PEAK, with
    gain capped at MAX_GAIN and hard clipping as a last resort.

    This matters because some Windows mics record extremely quietly
    (peak RMS ~283 of 32768 in testing); sent raw, the recognizer
    hears almost nothing. Returns (pcm, info) where info carries
    gain and pre/post peaks for the log.
    """
    samples = array("h")
    samples.frombytes(data[: len(data) - (len(data) % 2)])
    info = {"gain": 1.0, "pre_peak": 0, "post_peak": 0,
            "pre_rms": 0, "post_rms": 0}
    if not samples:
        return data, info
    info["pre_peak"] = max(abs(s) for s in samples)
    info["pre_rms"] = int(chunk_rms(data))
    if info["pre_peak"] == 0:
        return data, info  # digital silence; nothing to amplify

    # DC removal + high-pass, in float.
    mean = sum(samples) / len(samples)
    rc = 1.0 / (2.0 * math.pi * 90.0)
    alpha = rc / (rc + 1.0 / float(rate or 16000))
    out: list[float] = []
    prev_x = 0.0
    prev_y = 0.0
    for s in samples:
        x = s - mean
        y = alpha * (prev_y + x - prev_x)
        out.append(y)
        prev_x, prev_y = x, y

    # Gentle noise gate: only when loud chunks are clearly louder
    # than the quiet floor, so steady speech is never gated away.
    chunk = max(1, int((rate or 16000) * 0.02))  # 20 ms
    levels = []
    for i in range(0, len(out), chunk):
        seg = out[i:i + chunk]
        levels.append(math.sqrt(sum(v * v for v in seg) / len(seg)))
    if levels:
        ordered = sorted(levels)
        floor = ordered[int(0.2 * (len(ordered) - 1))]
        loud = ordered[int(0.9 * (len(ordered) - 1))]
        if floor > 0 and loud > floor * 2.5:
            threshold = floor * 1.5
            for idx, level in enumerate(levels):
                if level < threshold:
                    start = idx * chunk
                    for j in range(start, min(start + chunk, len(out))):
                        out[j] *= 0.15

    # Gain from a robust peak (ignore the loudest 0.5% of samples,
    # so one click does not stop the voice being amplified).
    magnitudes = sorted(abs(v) for v in out)
    ref = magnitudes[int(0.995 * (len(magnitudes) - 1))] or magnitudes[-1]
    gain = min(MAX_GAIN, TARGET_PEAK / ref) if ref > 0 else 1.0
    info["gain"] = round(gain, 1)

    result = array("h", (
        max(-32768, min(32767, int(round(v * gain)))) for v in out))
    pcm = result.tobytes()
    info["post_peak"] = sample_peak(pcm)
    info["post_rms"] = int(chunk_rms(pcm))
    return pcm, info


def record_window(stream, rate: int, channels: int = 1,
                  max_seconds: float = MAX_RECORD_SECONDS,
                  min_seconds: float = MIN_RECORD_SECONDS,
                  pause_seconds: float = PAUSE_AFTER_SPEECH,
                  zero_abort_seconds: float = ZERO_ABORT_SECONDS,
                  chunk_frames: int = 1024) -> tuple[bytes, dict]:
    """Record raw audio from an open stream; no energy gate to start.

    Records from the first moment, keeps going for at least
    min_seconds, and stops pause_seconds after the last chunk that
    sounded like speech (or at max_seconds). A device that delivers
    perfect digital zero (virtual mic with nothing feeding it) is
    abandoned after zero_abort_seconds instead of wasting the whole
    window. Returns mono 16-bit PCM trimmed around the speech, plus
    level stats for the log.
    """
    chunks: list[bytes] = []
    levels: list[float] = []
    chunk_seconds = chunk_frames / float(rate)
    max_chunks = max(1, int(max_seconds / chunk_seconds))
    min_chunks = max(1, int(min_seconds / chunk_seconds))
    pause_chunks = max(1, int(pause_seconds / chunk_seconds))
    zero_chunks = max(1, int(zero_abort_seconds / chunk_seconds))
    last_speech = -1
    peak = 0.0
    digital_zero = True

    for i in range(max_chunks):
        try:
            data = stream.read(chunk_frames, exception_on_overflow=False)
        except TypeError:
            data = stream.read(chunk_frames)
        if not data:
            break
        rms = chunk_rms(data, channels)
        mono = to_mono(data, channels)
        if digital_zero and sample_peak(mono) > 0:
            digital_zero = False
        chunks.append(mono)
        levels.append(rms)
        peak = max(peak, rms)
        if digital_zero and i + 1 >= zero_chunks:
            break  # nothing is feeding this device; move on fast
        # Silence threshold adapts a little to how loud speech was,
        # but never gates the START of recording.
        if rms >= max(SPEECH_RMS, peak * 0.08):
            last_speech = i
        if (last_speech >= 0 and i >= min_chunks
                and i - last_speech >= pause_chunks):
            break

    if last_speech >= 0:
        keep_before = int(0.3 / chunk_seconds)
        keep_after = int(0.4 / chunk_seconds)
        first_speech = next(
            i for i, rms in enumerate(levels) if rms >= SPEECH_RMS)
        start = max(0, first_speech - keep_before)
        end = min(len(chunks), last_speech + 1 + keep_after)
        chunks, levels = chunks[start:end], levels[start:end]

    audio = b"".join(chunks)
    stats = {
        "seconds": round(len(audio) / 2 / float(rate), 1),
        "peak_rms": int(peak),
        "avg_rms": int(sum(levels) / len(levels)) if levels else 0,
        "sample_peak": sample_peak(audio),
        "digital_zero": digital_zero,
        "heard_speech": last_speech >= 0,
    }
    return audio, stats


# ---------- device enumeration (pure ordering, unit-tested) ----------

def order_input_devices(devices: list[dict],
                        default_index: int | None) -> list[dict]:
    """Order input devices to try.

    Real mics before virtual ones: a low-priority device (Camo,
    Stereo Mix, ...) goes last even when Windows has it as the
    default, because in testing the default Camo mic recorded
    digital silence while the real Realtek mic sat unused. Among
    real devices the Windows default goes first, then Realtek,
    then headset/AirPods, then other microphones. Aliases are
    dropped when real devices exist."""
    inputs = [d for d in devices if int(d.get("maxInputChannels") or 0) > 0]
    seen: set[str] = set()
    unique = []
    for d in inputs:
        key = str(d.get("name") or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(d)
    real = [d for d in unique
            if not any(a in str(d.get("name", "")).lower()
                       for a in _ALIAS_NAMES)]
    pool = real if real else unique

    def score(d: dict) -> tuple:
        name = str(d.get("name", "")).lower()
        if "realtek" in name:
            kind = 0
        elif any(w in name for w in ("headset", "airpods", "hands-free",
                                     "hands free")):
            kind = 1
        elif any(w in name for w in ("microphone", "mic")):
            kind = 2
        else:
            kind = 3
        return (
            1 if any(w in name for w in _LOW_PRIORITY) else 0,
            0 if d.get("index") == default_index else 1,
            kind,
            int(d.get("index") or 0),
        )

    return sorted(pool, key=score)


def _enumerate_devices() -> tuple[list[dict], int | None]:
    """All PyAudio devices + default input index. Raises VoiceError
    only when PyAudio itself is missing."""
    try:
        import pyaudio
    except ImportError as exc:
        raise VoiceError(INSTALL_HINT) from exc
    pa = pyaudio.PyAudio()
    try:
        try:
            default_index = pa.get_default_input_device_info()["index"]
        except Exception:
            default_index = None
        devices = []
        for i in range(pa.get_device_count()):
            try:
                devices.append(pa.get_device_info_by_index(i))
            except Exception:
                continue
        return devices, default_index
    finally:
        pa.terminate()


def list_microphones() -> list[str]:
    """Human-readable input device list for Settings / log."""
    try:
        devices, default_index = _enumerate_devices()
    except VoiceError:
        return ["PyAudio is not installed. " + INSTALL_HINT]
    ordered = order_input_devices(devices, default_index)
    if not ordered:
        return ["No input devices found by PyAudio."]
    lines = []
    for d in ordered:
        mark = " (Windows default)" if d.get("index") == default_index else ""
        lines.append(f"#{d.get('index')} {d.get('name')}{mark}")
    return lines


def _record_from_device(device: dict) -> tuple[bytes, int, dict]:
    """Open one input device and record a fixed window.
    Returns (mono PCM bytes, sample rate, stats)."""
    import pyaudio

    pa = pyaudio.PyAudio()
    try:
        rates = []
        for rate in (16000, int(device.get("defaultSampleRate") or 44100),
                     44100, 48000):
            if rate not in rates:
                rates.append(rate)
        last_exc = None
        for rate in rates:
            for channels in (1, 2):
                if channels > int(device.get("maxInputChannels") or 1):
                    continue
                try:
                    stream = pa.open(
                        format=pyaudio.paInt16, channels=channels,
                        rate=rate, input=True,
                        input_device_index=int(device["index"]),
                        frames_per_buffer=1024)
                except Exception as exc:  # try next rate/channels
                    last_exc = exc
                    # PortAudio -9999 (unanticipated host error) means
                    # the device itself cannot be opened right now
                    # (e.g. Bluetooth hands-free busy elsewhere);
                    # other rates/channels will fail the same way.
                    if "-9999" in str(exc):
                        raise VoiceError(
                            f"Could not open microphone "
                            f"'{device.get('name')}': {exc}") from exc
                    continue
                try:
                    audio, stats = record_window(stream, rate, channels)
                    return audio, rate, stats
                finally:
                    stream.stop_stream()
                    stream.close()
        raise VoiceError(
            f"Could not open microphone '{device.get('name')}': {last_exc}")
    finally:
        pa.terminate()


# ---------- transcription ----------

def transcribe(recognizer, audio, setting: str | None = "auto") -> str:
    """Transcribe recorded audio, trying candidate languages in order.

    `recognizer` is a speech_recognition.Recognizer (or a test double
    with recognize_google). Raises VoiceError with a friendly message.
    """
    try:
        import speech_recognition as sr
    except ImportError as exc:  # pragma: no cover - import guard
        raise VoiceError(INSTALL_HINT) from exc

    last_unknown = None
    for language in candidate_languages(setting):
        try:
            text = recognizer.recognize_google(audio, language=language)
        except sr.UnknownValueError as exc:
            last_unknown = exc
            continue
        except sr.RequestError as exc:
            raise VoiceError(
                "Voice service could not be reached. Check your internet "
                "connection and try again."
            ) from exc
        cleaned = normalize_transcript(text)
        if cleaned:
            return cleaned
    raise VoiceError(
        "Could not understand that. Speak closer to the mic, in Bangla "
        "or English, and try again."
    ) from last_unknown


def listen_once(setting: str | None = "auto", on_state=None,
                on_log=None) -> str:
    """Record one spoken command and transcribe it.

    Records a fixed window (no ambient-noise energy gate), real
    mics before virtual ones. Quiet but non-zero audio is amplified
    and sent for transcription before any other device is tried.
    A device that cannot be opened, or records digital silence, is
    logged and skipped; the user sees one summary error only if
    every device failed. on_state(state) reports GUI state;
    on_log(msg) gets device names, levels and gain for the log.
    """
    try:
        import speech_recognition as sr
    except ImportError as exc:
        raise VoiceError(INSTALL_HINT) from exc

    def log(msg: str) -> None:
        if on_log:
            on_log(msg)

    devices, default_index = _enumerate_devices()
    candidates = order_input_devices(devices, default_index)
    if not candidates:
        raise VoiceError(
            "No input device found. Connect a mic and try again.\n\n"
            + INSTALL_HINT)
    candidates = candidates[:MAX_DEVICES_TO_TRY]
    log("Voice: input devices to try: " + "; ".join(
        f"#{d.get('index')} {d.get('name')}" for d in candidates))

    recognizer = sr.Recognizer()
    tried: list[str] = []
    last_error: VoiceError | None = None
    for attempt, device in enumerate(candidates):
        name = str(device.get("name") or f"device {device.get('index')}")
        last = attempt == len(candidates) - 1
        if on_state:
            on_state("listening")
        if attempt:
            log(f"Voice: trying next microphone '{name}'. Speak again now.")
        else:
            log(f"Voice: recording from '{name}'. Speak now.")
        try:
            pcm, rate, stats = _record_from_device(device)
        except VoiceError as exc:
            # Log only, no popup per device; summary at the end.
            log(f"Voice: {exc} Skipping this device.")
            tried.append(f"{name}: could not open")
            last_error = exc
            continue
        log(f"Voice: recorded {stats['seconds']}s from '{name}', "
            f"level peak {stats['peak_rms']}, average {stats['avg_rms']} "
            f"(speech is usually peak 500+).")
        tried.append(f"{name}: peak level {stats['peak_rms']}")

        if stats["sample_peak"] == 0:
            log("Voice: that device recorded digital silence, so "
                "nothing is feeding it. Skipping it.")
            last_error = VoiceError(
                f"'{name}' recorded digital silence.")
            continue

        # Quiet or loud, clean up and amplify BEFORE deciding this
        # device failed: a real mic can record at peak RMS ~283,
        # which is inaudible raw but transcribes once normalized.
        enhanced, info = enhance_pcm(pcm, rate)
        log(f"Voice: amplified x{info['gain']} "
            f"(peak {info['pre_peak']} -> {info['post_peak']}, "
            f"level {info['pre_rms']} -> {info['post_rms']}).")
        if on_state:
            on_state("transcribing")
        try:
            return transcribe(
                recognizer, sr.AudioData(enhanced, rate, 2), setting)
        except VoiceError as exc:
            last_error = exc
            # Only move on when the clip was quiet (possibly the
            # wrong mic) and another device remains. A loud clip
            # that was not understood will not improve by cycling.
            if stats["peak_rms"] < QUIET_PEAK_RMS and not last:
                log("Voice: still not understood even after "
                    "amplifying, trying the next microphone.")
                continue
            raise

    raise VoiceError(
        "Voice could not get a usable command from any input device "
        "it tried (" + "; ".join(tried) + "). "
        + (f"Last problem: {last_error} " if last_error else "")
        + "Open Settings and press 'List microphones' to see the "
        "devices in try-order, then press Voice and speak right away.")
