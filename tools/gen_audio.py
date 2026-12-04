#!/usr/bin/env python3
"""Synthesize clean, original 16-bit 44.1kHz WAV audio assets for Midnight Relay:
  - engine_loop.wav          (4.0s seamless coupe engine purr)
  - tire_road_loop.wav       (3.0s seamless asphalt rolling rumble)
  - ocean_wind_loop.wav      (6.0s gentle Pacific coastal surf & breeze)
  - sfx_door_thud.wav        (0.38s crisp cabin door latch + thud)
  - sfx_chime.wav            (0.26s soft two-tone cruise/self-driving chime)
  - radio_midnight_synth.wav (16.0s 100 BPM late-night synthwave loop)
  - radio_pacific_lofi.wav   (16.0s 84 BPM warm Rhodes chill lo-fi loop)
  - radio_sunset_ambient.wav (16.0s lush ambient coastal pad loop)
"""

import math
import os
import subprocess
import tempfile
import wave
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "audio")
CC0_DIR = os.path.join(ROOT_DIR, "tools", "cc0_sources")
SR = 44100


def _write_wav(filename: str, samples: np.ndarray, stereo: bool = True) -> None:
    path = os.path.join(OUT_DIR, filename)
    clipped = np.clip(samples, -0.94, 0.94)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2 if stereo else 1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _loop_crossfade(arr: np.ndarray, xf_samples: int = 2205) -> np.ndarray:
    """Blend tail into head cleanly so seamless loops have zero click."""
    n = arr.shape[0]
    if xf_samples * 2 >= n:
        return arr
    out = arr.copy()
    w = np.linspace(0.0, 1.0, xf_samples, dtype=np.float32)
    if arr.ndim == 2:
        w = w[:, None]
    out[:xf_samples] = arr[:xf_samples] * w + arr[-xf_samples:] * (1.0 - w)
    return out[:-xf_samples]


def _moving_avg(x: np.ndarray, k: int) -> np.ndarray:
    kernel = np.ones(k, dtype=np.float32) / float(k)
    return np.convolve(x, kernel, mode="same")


def _load_cc0_wav(filename: str) -> np.ndarray | None:
    src_path = os.path.join(CC0_DIR, filename)
    if not os.path.isfile(src_path):
        return None
    ffmpeg_bin = "/usr/local/bin/ffmpeg"
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_path = tf.name
    try:
        if os.path.isfile(ffmpeg_bin):
            res = subprocess.run(
                [ffmpeg_bin, "-y", "-i", src_path, "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", tmp_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            read_path = tmp_path if res.returncode == 0 and os.path.isfile(tmp_path) else src_path
        else:
            read_path = src_path
        with wave.open(read_path, "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            fr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw != 2 or fr != SR or len(raw) == 0:
            return None
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        arr = arr - float(np.mean(arr))
        peak = float(np.max(np.abs(arr))) if arr.size > 0 else 0.0
        if peak < 1e-4:
            return None
        return arr / peak
    finally:
        if os.path.isfile(tmp_path):
            os.remove(tmp_path)


def _tile_seamless_mono(clip: np.ndarray, target_dur: float = 3.85) -> np.ndarray:
    target_n = int(SR * target_dur)
    if clip.size < 512:
        return clip
    xf = min(1320, clip.size // 5)
    step = clip.size - xf
    out = np.zeros(target_n + clip.size, dtype=np.float32)
    w_in = np.linspace(0.0, 1.0, xf, dtype=np.float32)
    w_out = 1.0 - w_in
    pos = 0
    first = True
    while pos < target_n:
        chunk = clip.copy()
        if not first and xf > 0:
            out[pos:pos + xf] = out[pos:pos + xf] * w_out + chunk[:xf] * w_in
            out[pos + xf:pos + clip.size] = chunk[xf:]
        else:
            out[pos:pos + clip.size] = chunk
            first = False
        pos += step
    trimmed = out[:target_n + 4410]
    return _loop_crossfade(trimmed, 4410)


def gen_engine_loop() -> None:
    dur = 3.85
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    f0 = 55.0
    warm_body = (
        0.52 * np.sin(2.0 * math.pi * f0 * t)
        + 0.30 * np.sin(2.0 * math.pi * (f0 * 2.0) * t + 0.3)
        + 0.14 * np.sin(2.0 * math.pi * (f0 * 3.0) * t + 0.7)
    )
    cc0_low = _load_cc0_wav("cc0_engine_low.wav")
    if cc0_low is not None:
        tiled_low = _tile_seamless_mono(cc0_low, dur)
        warm_loop = _loop_crossfade(warm_body, 4410)
        m = min(tiled_low.size, warm_loop.size)
        mono_low = tiled_low[:m] * 0.78 + warm_loop[:m] * 0.24
    else:
        rng = np.random.default_rng(1)
        rumble = _moving_avg(rng.normal(0.0, 0.14, n).astype(np.float32), 24)
        mono_low = _loop_crossfade((warm_body + rumble) * 0.48, 4410)
    peak_low = float(np.max(np.abs(mono_low)))
    if peak_low > 1e-4:
        mono_low = (mono_low / peak_low) * 0.78
    stereo_low = np.stack([mono_low, np.roll(mono_low, 19)], axis=1)
    _write_wav("engine_loop.wav", stereo_low, stereo=True)

    # High-RPM redline layer mastered from CC0 high-rev recordings + harmonic saturation
    cc0_hi1 = _load_cc0_wav("cc0_engine_high1.wav")
    cc0_hi2 = _load_cc0_wav("cc0_engine_high2.wav")
    if cc0_hi1 is not None:
        tiled_hi1 = _tile_seamless_mono(cc0_hi1, dur)
        if cc0_hi2 is not None:
            tiled_hi2 = _tile_seamless_mono(cc0_hi2, dur)
            m = min(tiled_hi1.size, tiled_hi2.size)
            raw_hi = tiled_hi1[:m] * 0.62 + tiled_hi2[:m] * 0.44
        else:
            raw_hi = tiled_hi1
        # Soft-clip tube saturation adds sports-coupe upper-RPM bite
        mono_hi = np.tanh(raw_hi * 1.85).astype(np.float32)
    else:
        f_hi = 110.0
        scream = (
            0.40 * np.sin(2.0 * math.pi * f_hi * t)
            + 0.34 * np.sin(2.0 * math.pi * (f_hi * 2.0) * t + 0.4)
            + 0.24 * np.sin(2.0 * math.pi * (f_hi * 3.0) * t + 0.9)
            + 0.16 * np.sin(2.0 * math.pi * (f_hi * 4.0) * t + 1.3)
        )
        mono_hi = np.tanh(_loop_crossfade(scream, 4410) * 1.8).astype(np.float32)
    peak_hi = float(np.max(np.abs(mono_hi)))
    if peak_hi > 1e-4:
        mono_hi = (mono_hi / peak_hi) * 0.86
    stereo_hi = np.stack([mono_hi, np.roll(mono_hi, 23)], axis=1)
    _write_wav("engine_high_loop.wav", stereo_hi, stereo=True)


def gen_tire_road_loop() -> None:
    dur = 3.2
    n = int(SR * dur)
    rng = np.random.default_rng(2)
    raw = rng.normal(0.0, 1.0, n).astype(np.float32)
    low = _moving_avg(raw, 48)
    mid = _moving_avg(raw, 12) - low * 0.7
    mono = (low * 0.55 + mid * 0.20) * 0.34
    stereo = np.stack([mono, np.roll(mono, 37)], axis=1)
    _write_wav("tire_road_loop.wav", _loop_crossfade(stereo, 4410), stereo=True)


def gen_ocean_wind_loop() -> None:
    dur = 6.2
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(3)
    noise_l = _moving_avg(rng.normal(0.0, 1.0, n).astype(np.float32), 24)
    noise_r = _moving_avg(rng.normal(0.0, 1.0, n).astype(np.float32), 24)
    swell_l = 0.45 + 0.45 * np.sin(2.0 * math.pi * (t / 6.0) + 0.2)
    swell_r = 0.45 + 0.45 * np.sin(2.0 * math.pi * (t / 6.0) + 0.9)
    l = noise_l * swell_l * 0.28
    r = noise_r * swell_r * 0.28
    stereo = np.stack([l, r], axis=1)
    _write_wav("ocean_wind_loop.wav", _loop_crossfade(stereo, 4410), stereo=True)


def gen_sfx() -> None:
    # Crisp cabin door thud
    n = int(SR * 0.38)
    t = np.arange(n, dtype=np.float32) / SR
    thump = np.exp(-t * 26.0) * np.sin(2.0 * math.pi * (88.0 - 45.0 * t) * t)
    latch = np.exp(-np.abs(t - 0.045) * 140.0) * np.sin(2.0 * math.pi * 620.0 * t) * 0.35
    click = np.exp(-t * 120.0) * np.sin(2.0 * math.pi * 1250.0 * t) * 0.22
    door = (thump * 0.72 + latch + click) * 0.75
    _write_wav("sfx_door_thud.wav", np.stack([door, door], axis=1), stereo=True)

    # Soft pleasant automotive chime
    n2 = int(SR * 0.28)
    t2 = np.arange(n2, dtype=np.float32) / SR
    note1 = np.exp(-t2 * 14.0) * np.sin(2.0 * math.pi * 587.33 * t2)
    t_sh = np.maximum(0.0, t2 - 0.085)
    note2 = np.where(t2 >= 0.085, np.exp(-t_sh * 13.0) * np.sin(2.0 * math.pi * 880.0 * t_sh), 0.0)
    chime = (note1 * 0.45 + note2 * 0.50) * 0.55
    _write_wav("sfx_chime.wav", np.stack([chime, chime], axis=1), stereo=True)

    # Aluminum paddle shifter micro-switch click + damped mechanical snap (0.09s)
    n3 = int(SR * 0.09)
    t3 = np.arange(n3, dtype=np.float32) / SR
    click_hi = np.exp(-t3 * 165.0) * np.sin(2.0 * math.pi * 2950.0 * t3) * 0.42
    mech_thump = np.exp(-t3 * 65.0) * np.sin(2.0 * math.pi * 210.0 * t3) * 0.48
    t3_b = np.maximum(0.0, t3 - 0.018)
    snap2 = np.where(t3 >= 0.018, np.exp(-t3_b * 180.0) * np.sin(2.0 * math.pi * 1750.0 * t3_b), 0.0) * 0.25
    paddle = (click_hi + mech_thump + snap2) * 0.78
    _write_wav("sfx_paddle_shift.wav", np.stack([paddle, paddle], axis=1), stereo=True)

    # Gentle Tesla-style ADAS Stage-1 attention nudge (0.36s, E5 -> A5 bell chime)
    n4 = int(SR * 0.36)
    t4 = np.arange(n4, dtype=np.float32) / SR
    p1 = np.exp(-t4 * 11.0) * (
        0.75 * np.sin(2.0 * math.pi * 659.25 * t4) + 0.22 * np.sin(2.0 * math.pi * 1318.5 * t4)
    )
    t4_b = np.maximum(0.0, t4 - 0.115)
    p2 = np.where(
        t4 >= 0.115,
        np.exp(-t4_b * 10.0) * (0.75 * np.sin(2.0 * math.pi * 880.0 * t4_b) + 0.20 * np.sin(2.0 * math.pi * 1760.0 * t4_b)),
        0.0,
    )
    nudge = (p1 * 0.46 + p2 * 0.54) * 0.62
    _write_wav("sfx_adas_nudge.wav", np.stack([nudge, nudge], axis=1), stereo=True)

    # Urgent Tesla-style ADAS Stage-2 Takeover warning ("uh-oh / take over", 0.64s)
    n5 = int(SR * 0.64)
    t5 = np.arange(n5, dtype=np.float32) / SR
    alert = np.zeros(n5, dtype=np.float32)
    for pulse_start in (0.0, 0.31):
        dt_a = np.maximum(0.0, t5 - pulse_start)
        dt_b = np.maximum(0.0, t5 - (pulse_start + 0.11))
        tone_a = np.where(
            (t5 >= pulse_start) & (t5 < pulse_start + 0.10),
            np.exp(-dt_a * 14.0) * (0.72 * np.sin(2.0 * math.pi * 987.77 * dt_a) + 0.28 * np.sin(2.0 * math.pi * 1975.54 * dt_a)),
            0.0,
        )
        tone_b = np.where(
            (t5 >= pulse_start + 0.11) & (t5 < pulse_start + 0.27),
            np.exp(-dt_b * 11.0) * (0.72 * np.sin(2.0 * math.pi * 739.99 * dt_b) + 0.28 * np.sin(2.0 * math.pi * 1479.98 * dt_b)),
            0.0,
        )
        alert += tone_a + tone_b
    takeover = alert * 0.66
    _write_wav("sfx_adas_takeover.wav", np.stack([takeover, takeover], axis=1), stereo=True)

    # Crisp sidewalk/asphalt footstep (0.11s)
    n6 = int(SR * 0.11)
    t6 = np.arange(n6, dtype=np.float32) / SR
    rng6 = np.random.default_rng(7)
    sole_thud = np.exp(-t6 * 42.0) * np.sin(2.0 * math.pi * (145.0 - 80.0 * t6) * t6) * 0.68
    grit = _moving_avg(rng6.normal(0.0, 1.0, n6).astype(np.float32), 8) * np.exp(-t6 * 52.0) * 0.34
    step = (sole_thud + grit) * 0.72
    _write_wav("sfx_footstep.wav", np.stack([step, step], axis=1), stereo=True)


def gen_exhaust_pops() -> None:
    """Synthesize 3 crisp exhaust backfire / redline limiter & overrun crackle pops."""
    # Pop 1: ~0.20s sharp gunshot-like rev-limiter pop
    n1 = int(SR * 0.20)
    t1 = np.arange(n1, dtype=np.float32) / SR
    rng1 = np.random.default_rng(101)
    crack1 = _moving_avg(rng1.normal(0.0, 1.0, n1).astype(np.float32), 4) * np.exp(-t1 * 48.0)
    punch1 = np.exp(-t1 * 26.0) * np.sin(2.0 * math.pi * (95.0 - 42.0 * t1) * t1)
    tail1 = _moving_avg(rng1.normal(0.0, 1.0, n1).astype(np.float32), 18) * np.exp(-t1 * 18.0) * 0.42
    pop1 = np.tanh((crack1 * 0.95 + punch1 * 0.75 + tail1) * 1.9) * 0.90
    _write_wav("sfx_exhaust_pop_1.wav", np.stack([pop1, np.roll(pop1, 7)], axis=1), stereo=True)

    # Pop 2: ~0.26s double-crackle overrun pop
    n2 = int(SR * 0.26)
    t2 = np.arange(n2, dtype=np.float32) / SR
    rng2 = np.random.default_rng(202)
    t2_b = np.maximum(0.0, t2 - 0.085)
    burst_a = _moving_avg(rng2.normal(0.0, 1.0, n2).astype(np.float32), 5) * np.exp(-t2 * 45.0)
    burst_b = np.where(t2 >= 0.085, _moving_avg(rng2.normal(0.0, 1.0, n2).astype(np.float32), 6) * np.exp(-t2_b * 38.0) * 0.85, 0.0)
    burble = np.exp(-t2 * 14.0) * np.sin(2.0 * math.pi * 82.0 * t2) * 0.55
    pop2 = np.tanh((burst_a * 0.85 + burst_b + burble) * 1.8) * 0.88
    _write_wav("sfx_exhaust_pop_2.wav", np.stack([pop2, np.roll(pop2, 11)], axis=1), stereo=True)

    # Pop 3: ~0.22s deep bassy tailpipe bark
    n3 = int(SR * 0.22)
    t3 = np.arange(n3, dtype=np.float32) / SR
    rng3 = np.random.default_rng(303)
    sub3 = np.exp(-t3 * 22.0) * np.sin(2.0 * math.pi * (74.0 - 28.0 * t3) * t3) * 0.95
    bark3 = (_moving_avg(rng3.normal(0.0, 1.0, n3).astype(np.float32), 8) - _moving_avg(rng3.normal(0.0, 1.0, n3).astype(np.float32), 36)) * np.exp(-t3 * 30.0) * 0.95
    pop3 = np.tanh((sub3 + bark3) * 2.0) * 0.92
    _write_wav("sfx_exhaust_pop_3.wav", np.stack([pop3, np.roll(pop3, 5)], axis=1), stereo=True)


def gen_tire_screech_loop() -> None:
    """Natural broadband tarmac tire-scrub & organic rubber slip sound (zero robotic sine tones)."""
    dur = 3.2
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    rng_l = np.random.default_rng(19)
    rng_r = np.random.default_rng(29)
    raw_l = rng_l.normal(0.0, 1.0, n).astype(np.float32)
    raw_r = rng_r.normal(0.0, 1.0, n).astype(np.float32)

    # Warm coarse asphalt tire scrub (~240-780 Hz)
    scrub_l = _moving_avg(raw_l, 20) - _moving_avg(raw_l, 72)
    scrub_r = _moving_avg(raw_r, 20) - _moving_avg(raw_r, 72)

    # Silky upper rubber hiss (~900-2800 Hz)
    hiss_l = _moving_avg(raw_l, 6) - _moving_avg(raw_l, 20)
    hiss_r = _moving_avg(raw_r, 6) - _moving_avg(raw_r, 20)

    # Irregular organic stick-slip grain modulation (heavily smoothed noise, NOT cyclic tremolo)
    env_raw = _moving_avg(rng_l.normal(0.0, 1.0, n).astype(np.float32), 680)
    mod = np.clip(0.84 + env_raw * 1.4, 0.52, 1.18)

    # Very subtle phase-wandered low-level rubber groan (~460 Hz tucked under tarmac scrub)
    jitter = np.cumsum(_moving_avg(rng_r.normal(0.0, 0.45, n).astype(np.float32), 240)) * 0.04
    groan = np.sin(2.0 * math.pi * 465.0 * t + jitter) * 0.055

    l = (scrub_l * 0.62 + hiss_l * 0.34 + groan) * mod * 0.36
    r = (scrub_r * 0.62 + hiss_r * 0.34 + groan) * mod * 0.36
    stereo = np.stack([l, r], axis=1)
    _write_wav("tire_screech_loop.wav", _loop_crossfade(stereo, 4410), stereo=True)


def _midi_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _warm_pad_chord(t: np.ndarray, notes: list, dur: float) -> np.ndarray:
    env = np.minimum(1.0, t / 0.12) * np.minimum(1.0, (dur - t) / 0.20)
    sig = np.zeros_like(t)
    for m in notes:
        f = _midi_hz(m)
        sig += (
            0.55 * np.sin(2.0 * math.pi * f * t)
            + 0.28 * np.sin(2.0 * math.pi * (f * 1.003) * t + 0.5)
            + 0.14 * np.sin(2.0 * math.pi * (f * 2.0) * t)
        )
    return sig * env / max(1.0, float(len(notes)))


def gen_radio_midnight_synth() -> None:
    # 8 bars at 120 BPM = 16.0 seconds exact seamless loop
    dur = 16.0
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    l = np.zeros(n, dtype=np.float32)
    r = np.zeros(n, dtype=np.float32)
    chords = [
        (57, [57, 60, 64, 67]),  # Am7
        (53, [53, 57, 60, 64]),  # Fmaj7
        (48, [48, 55, 60, 64]),  # C
        (55, [55, 59, 62, 67]),  # G
    ]
    bar_len = 2.0
    for b in range(8):
        bass_m, chord_ms = chords[(b // 2) % len(chords)]
        i0, i1 = int(b * bar_len * SR), int((b + 1) * bar_len * SR)
        tb = np.arange(i1 - i0, dtype=np.float32) / SR
        pad = _warm_pad_chord(tb, chord_ms, bar_len) * 0.28
        # Rolling 8th-note synthwave bass
        step_dur = bar_len / 8.0
        step_t = np.mod(tb, step_dur)
        benv = np.exp(-step_t * 7.5)
        bf = _midi_hz(bass_m - 12)
        bass = (0.7 * np.sin(2.0 * math.pi * bf * tb) + 0.3 * np.sin(4.0 * math.pi * bf * tb)) * benv * 0.34
        # Soft sparkle arpeggio
        arp_idx = np.floor(tb / step_dur).astype(np.int32) % len(chord_ms)
        arp = np.zeros_like(tb)
        for s_k in range(8):
            s0, s1 = int(s_k * step_dur * SR), int((s_k + 1) * step_dur * SR)
            if s1 > len(tb):
                s1 = len(tb)
            ts = np.arange(s1 - s0, dtype=np.float32) / SR
            af = _midi_hz(chord_ms[(s_k + b) % len(chord_ms)] + 12)
            arp[s0:s1] = np.sin(2.0 * math.pi * af * ts) * np.exp(-ts * 9.0) * 0.14
        # Soft kick on beats 0 & 2, brush snare on 1 & 3
        beat_t = np.mod(tb, 0.5)
        beat_n = np.floor(tb / 0.5).astype(np.int32)
        kick = np.where((beat_n % 2 == 0), np.exp(-beat_t * 22.0) * np.sin(2.0 * math.pi * (95.0 - 45.0 * beat_t) * beat_t), 0.0) * 0.32
        l[i0:i1] += pad * 1.05 + bass + arp * 0.7 + kick
        r[i0:i1] += pad * 0.95 + bass + arp * 1.2 + kick
    _write_wav("radio_midnight_synth.wav", np.stack([l, r], axis=1) * 0.85, stereo=True)


def gen_radio_pacific_lofi() -> None:
    dur = 16.0
    n = int(SR * dur)
    l = np.zeros(n, dtype=np.float32)
    r = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(42)
    chords = [
        [62, 65, 69, 72],  # Dm7
        [55, 62, 65, 69],  # G9
        [60, 64, 67, 71],  # Cmaj7
        [57, 60, 64, 67],  # Am7
    ]
    bar_len = 2.0
    for b in range(8):
        ms = chords[b % len(chords)]
        i0, i1 = int(b * bar_len * SR), int((b + 1) * bar_len * SR)
        tb = np.arange(i1 - i0, dtype=np.float32) / SR
        # Warm electric piano bell + sustain
        ep = np.zeros_like(tb)
        for idx_n, m in enumerate(ms):
            t_on = idx_n * 0.035
            tt = np.maximum(0.0, tb - t_on)
            f = _midi_hz(m)
            ep += np.where(tb >= t_on, (0.7 * np.sin(2.0 * math.pi * f * tt) + 0.18 * np.sin(6.0 * math.pi * f * tt) * np.exp(-tt * 9.0)) * np.exp(-tt * 1.2), 0.0)
        ep *= 0.22
        bf = _midi_hz(ms[0] - 24)
        bass = np.sin(2.0 * math.pi * bf * tb) * np.exp(-tb * 1.6) * 0.26
        # Laid-back rim/kick
        bt = np.mod(tb, 0.5)
        bn = np.floor(tb / 0.5).astype(np.int32)
        kick = np.where(bn == 0, np.exp(-bt * 24.0) * np.sin(2.0 * math.pi * 72.0 * bt), 0.0) * 0.26
        vinyl = _moving_avg(rng.normal(0.0, 0.008, len(tb)).astype(np.float32), 6)
        l[i0:i1] += ep * 1.05 + bass + kick + vinyl
        r[i0:i1] += ep * 0.95 + bass + kick + vinyl
    _write_wav("radio_pacific_lofi.wav", np.stack([l, r], axis=1) * 0.88, stereo=True)


def gen_radio_sunset_ambient() -> None:
    dur = 16.0
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    l = np.zeros(n, dtype=np.float32)
    r = np.zeros(n, dtype=np.float32)
    prog = [
        [52, 59, 64, 66, 71],  # Emaj9
        [57, 64, 68, 71, 76],  # Amaj9
        [54, 61, 64, 68, 73],  # F#m11
        [59, 66, 71, 75, 78],  # B6
    ]
    seg = 4.0
    for idx in range(4):
        i0, i1 = int(idx * seg * SR), int((idx + 1) * seg * SR)
        ts = np.arange(i1 - i0, dtype=np.float32) / SR
        p1 = _warm_pad_chord(ts, prog[idx], seg) * 0.38
        p2 = _warm_pad_chord(ts, [m + 12 for m in prog[idx][:3]], seg) * 0.14
        shimmer = 0.8 + 0.2 * np.sin(2.0 * math.pi * 0.35 * ts)
        l[i0:i1] += p1 * shimmer + p2 * 0.7
        r[i0:i1] += p1 * (1.1 - shimmer * 0.15) + p2 * 1.2
    _write_wav("radio_sunset_ambient.wav", np.stack([l, r], axis=1), stereo=True)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    gen_engine_loop()
    gen_tire_road_loop()
    gen_ocean_wind_loop()
    gen_tire_screech_loop()
    gen_sfx()
    gen_exhaust_pops()
    gen_radio_midnight_synth()
    gen_radio_pacific_lofi()
    gen_radio_sunset_ambient()
    files = sorted(os.listdir(OUT_DIR))
    print(f"[audio] Generated {len(files)} WAV assets -> {OUT_DIR}: {files}")


if __name__ == "__main__":
    main()
