#!/usr/bin/env python3
"""Extract clean real sports-car exhaust loops AND genuine recorded exhaust pops
from CC BY 3.0 Wikimedia Commons recordings (decoded via macOS afconvert):
  - gtr_fi_exhaust_44k.wav
  - z370_armytrix_44k.wav
  - m3_fi_exhaust_44k.wav

Outputs into `godot_project/assets/audio/`:
  - engine_loop.wav         (~3.6s seamless clean low-RPM steady exhaust loop)
  - engine_high_loop.wav    (~3.6s seamless clean high-RPM exhaust roar loop)
  - sfx_exhaust_pop_1..4.wav (4 distinct genuine recorded tailpipe pops/backfires)
"""

import os
import wave
import numpy as np
from scipy import signal

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(ROOT_DIR, "tools", "cc_sources")
OUT_DIR = os.path.join(ROOT_DIR, "godot_project", "assets", "audio")
SR = 44100


def read_wav_mono(path: str) -> np.ndarray:
    with wave.open(path, "rb") as wf:
        assert wf.getframerate() == SR, f"Expected {SR} Hz, got {wf.getframerate()}"
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"Unsupported sample width {sw} in {path}")
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    # Remove sub-32Hz handling rumble / DC offset
    sos = signal.butter(2, 32.0, btype="highpass", fs=SR, output="sos")
    arr = signal.sosfiltfilt(sos, arr).astype(np.float32)
    return arr


def write_wav_stereo(filename: str, mono: np.ndarray, peak_target: float = 0.85, widen_samples: int = 13) -> None:
    arr = mono.astype(np.float32)
    arr = arr - float(np.mean(arr))
    pk = float(np.max(np.abs(arr))) if arr.size > 0 else 0.0
    if pk > 1e-5:
        arr = (arr / pk) * peak_target
    r_ch = np.roll(arr, widen_samples) if widen_samples > 0 else arr
    stereo = np.stack([arr, r_ch], axis=1)
    pcm = (np.clip(stereo, -0.96, 0.96) * 32767.0).astype(np.int16)
    out_path = os.path.join(OUT_DIR, filename)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def loop_crossfade(x: np.ndarray, xf: int = 4410) -> np.ndarray:
    if xf * 2 >= x.size:
        return x
    out = x.copy()
    w = np.linspace(0.0, 1.0, xf, dtype=np.float32)
    out[:xf] = x[:xf] * w + x[-xf:] * (1.0 - w)
    return out[:-xf]


def tile_seamless_segment(seg: np.ndarray, target_dur: float = 3.65) -> np.ndarray:
    """Create a long seamless ~3.65s engine loop by ping-pong + overlap-add crossfading."""
    seg = seg.astype(np.float32) - float(np.mean(seg))
    # Alternate forward and crossfaded slight-overlap tiles to preserve rhythmic phase without pitch dip
    n_seg = seg.size
    xf = min(int(0.11 * SR), n_seg // 4)
    step = n_seg - xf
    target_n = int(target_dur * SR) + xf
    buf = np.zeros(target_n + n_seg, dtype=np.float32)
    w_in = np.linspace(0.0, 1.0, xf, dtype=np.float32)
    w_out = 1.0 - w_in
    pos = 0
    first = True
    while pos < target_n:
        if first:
            buf[pos:pos + n_seg] = seg
            first = False
        else:
            buf[pos:pos + xf] = buf[pos:pos + xf] * w_out + seg[:xf] * w_in
            buf[pos + xf:pos + n_seg] = seg[xf:]
        pos += step
    return loop_crossfade(buf[:target_n], xf=4410)


def spectral_centroid_and_periodicity(w: np.ndarray) -> tuple[float, float, float]:
    """Return (centroid_hz, low_to_high_ratio, periodicity_01)."""
    win = np.hanning(w.size).astype(np.float32)
    spec = np.abs(np.fft.rfft(w * win))
    freqs = np.fft.rfftfreq(w.size, 1.0 / SR)
    mask = (freqs >= 45.0) & (freqs <= 5500.0)
    p = spec[mask] ** 2
    f = freqs[mask]
    tot = float(np.sum(p)) + 1e-9
    centroid = float(np.sum(f * p) / tot)
    low_band = float(np.sum(spec[(freqs >= 55.0) & (freqs <= 450.0)] ** 2))
    hi_band = float(np.sum(spec[(freqs >= 500.0) & (freqs <= 2400.0)] ** 2))
    # Harmonic periodicity via normalized short-lag autocorrelation (45..260 Hz -> lags 170..980)
    block = w[:min(w.size, 4096)]
    block = block - np.mean(block)
    ac = np.correlate(block, block, mode="full")[block.size - 1:]
    norm = float(ac[0]) + 1e-9
    ac_slice = ac[160:980] / norm
    periodicity = float(np.max(ac_slice)) if ac_slice.size > 0 else 0.0
    return centroid, (low_band / (hi_band + 1e-9)), periodicity


def find_clean_engine_windows(sources: dict[str, np.ndarray]) -> tuple[tuple[str, float, np.ndarray, float], tuple[str, float, np.ndarray, float]]:
    win_n = int(0.60 * SR)
    hop = int(0.12 * SR)
    low_cands = []
    high_cands = []
    for name, audio in sources.items():
        g_rms = float(np.sqrt(np.mean(audio ** 2))) + 1e-6
        for start in range(int(1.0 * SR), len(audio) - win_n - int(1.0 * SR), hop):
            seg = audio[start:start + win_n]
            rms = float(np.sqrt(np.mean(seg ** 2)))
            if rms < g_rms * 0.45:
                continue
            peak = float(np.max(np.abs(seg)))
            crest = peak / (rms + 1e-6)
            if crest > 4.6:
                continue  # Reject pops/impulsive spikes!
            subs = seg.reshape(5, -1)
            sub_rms = np.sqrt(np.mean(subs ** 2, axis=1))
            steady = 1.0 - min(1.0, float(np.std(sub_rms) / (np.mean(sub_rms) + 1e-6)))
            if steady < 0.72:
                continue
            centroid, low_hi, period = spectral_centroid_and_periodicity(seg)
            if period < 0.36:
                continue  # Reject pure wind/speech/chatter
            if 180.0 <= centroid <= 560.0:
                score = steady * 2.0 + period * 2.5 - 0.18 * crest + min(1.0, low_hi * 0.35)
                low_cands.append((score, name, start / SR, seg, centroid, crest, period))
            elif 650.0 <= centroid <= 1950.0:
                score = steady * 2.0 + period * 2.5 - 0.18 * crest + min(1.0, rms / g_rms * 0.4)
                high_cands.append((score, name, start / SR, seg, centroid, crest, period))
    low_cands.sort(key=lambda x: x[0], reverse=True)
    high_cands.sort(key=lambda x: x[0], reverse=True)
    if not low_cands:
        raise RuntimeError("No clean low-RPM engine window found!")
    if not high_cands:
        raise RuntimeError("No clean high-RPM engine window found!")
    best_lo = low_cands[0]
    best_hi = high_cands[0]
    print(f"[ENGINE LOW ] src={best_lo[1]} t={best_lo[2]:.2f}s centroid={best_lo[4]:.0f}Hz crest={best_lo[5]:.2f} period={best_lo[6]:.2f}")
    print(f"[ENGINE HIGH] src={best_hi[1]} t={best_hi[2]:.2f}s centroid={best_hi[4]:.0f}Hz crest={best_hi[5]:.2f} period={best_hi[6]:.2f}")
    return (best_lo[1], best_lo[2], best_lo[3], best_lo[4]), (best_hi[1], best_hi[2], best_hi[3], best_hi[4])


def find_real_exhaust_pops(sources: dict[str, np.ndarray], count: int = 4) -> list[tuple[float, str, float, np.ndarray, float]]:
    sos_pop = signal.butter(2, 160.0, btype="highpass", fs=SR, output="sos")
    sos_low = signal.butter(2, [70.0, 420.0], btype="bandpass", fs=SR, output="sos")
    cands = []
    pre_n = int(0.014 * SR)
    post_n = int(0.245 * SR)
    step = int(0.008 * SR)  # 8ms scan hop
    win_fast = int(0.006 * SR)
    bg_win = int(0.090 * SR)

    for name, audio in sources.items():
        hp = signal.sosfiltfilt(sos_pop, audio)
        lp = signal.sosfiltfilt(sos_low, audio)
        g_rms = float(np.sqrt(np.mean(audio ** 2))) + 1e-6
        abs_hp = np.abs(hp)
        # Moving 80ms RMS approximation
        sq = audio ** 2
        kernel = np.ones(bg_win, dtype=np.float32) / float(bg_win)
        local_rms = np.sqrt(np.maximum(1e-8, np.convolve(sq, kernel, mode="same")))

        for idx in range(max(bg_win, int(3.0 * SR)), len(audio) - max(post_n + bg_win, int(2.0 * SR)), step):
            # Look for peak inside [idx, idx + step]
            seg_hp = abs_hp[idx:idx + step]
            rel_pk = int(np.argmax(seg_hp))
            pk_pos = idx + rel_pk
            pk_val = float(np.max(np.abs(audio[pk_pos - win_fast:pk_pos + win_fast])))
            if pk_val < max(0.16, g_rms * 1.65):
                continue
            pre_bg = float(np.mean(local_rms[pk_pos - bg_win:pk_pos - pre_n])) + 1e-5
            post_tail = float(np.sqrt(np.mean(audio[pk_pos + int(0.025 * SR):pk_pos + int(0.16 * SR)] ** 2)))
            low_body = float(np.sqrt(np.mean(lp[pk_pos:pk_pos + int(0.11 * SR)] ** 2)))
            hp_body = float(np.sqrt(np.mean(hp[pk_pos:pk_pos + int(0.04 * SR)] ** 2)))

            attack_ratio = pk_val / pre_bg
            # Genuine exhaust pop: sharp onset > 2.8x preceding RMS AND deep low-mid resonance (not mic tap/speech)
            if attack_ratio < 2.8:
                continue
            if low_body < pk_val * 0.06:
                continue
            # Also confirm energy decays after blast (distinct transient pop rather than sustained throttle hold)
            late_rms = float(np.sqrt(np.mean(audio[pk_pos + int(0.17 * SR):pk_pos + post_n] ** 2)))
            decay_ratio = (post_tail + 1e-5) / (late_rms + 1e-5)
            if decay_ratio < 1.10 and attack_ratio < 4.5:
                continue

            slice_wav = audio[pk_pos - pre_n:pk_pos + post_n].copy()
            score = attack_ratio * 1.4 + min(3.0, (low_body / (hp_body + 1e-5))) * 1.8 + min(2.0, pk_val * 2.5)
            cands.append((score, name, pk_pos / SR, slice_wav, attack_ratio))

    cands.sort(key=lambda x: x[0], reverse=True)
    picked = []
    for item in cands:
        score, name, t_sec, clip, ratio = item
        if any(p[1] == name and abs(p[2] - t_sec) < 0.70 for p in picked):
            continue
        # Envelope shape: 3ms smooth attack + clean 38ms tail fade-out so loop/one-shot never clicks
        f_in = int(0.003 * SR)
        f_out = int(0.040 * SR)
        clip = clip - float(np.mean(clip))
        clip[:f_in] *= np.linspace(0.0, 1.0, f_in, dtype=np.float32)
        clip[-f_out:] *= np.linspace(1.0, 0.0, f_out, dtype=np.float32)
        picked.append((score, name, t_sec, clip, ratio))
        if len(picked) >= count:
            break

    # Try to keep diversity across available sources if possible
    if len(picked) < count:
        raise RuntimeError(f"Only extracted {len(picked)} pops (expected {count})")
    for i, (score, name, t_sec, clip, ratio) in enumerate(picked, 1):
        print(f"[EXHAUST POP {i}] src={name} t={t_sec:.2f}s attack_ratio={ratio:.2f}x peak={float(np.max(np.abs(clip))):.3f}")
    return picked


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    src_files = {
        "gtr_fi": os.path.join(SRC_DIR, "gtr_fi_exhaust_44k.wav"),
        "z370_armytrix": os.path.join(SRC_DIR, "z370_armytrix_44k.wav"),
        "m3_fi": os.path.join(SRC_DIR, "m3_fi_exhaust_44k.wav"),
    }
    sources = {k: read_wav_mono(v) for k, v in src_files.items() if os.path.isfile(v)}
    if not sources:
        raise FileNotFoundError(f"No decoded *_44k.wav sources in {SRC_DIR}")

    lo, hi = find_clean_engine_windows(sources)
    lo_loop = tile_seamless_segment(lo[2], target_dur=3.65)
    hi_loop = tile_seamless_segment(hi[2], target_dur=3.65)
    write_wav_stereo("engine_loop.wav", lo_loop, peak_target=0.82, widen_samples=15)
    write_wav_stereo("engine_high_loop.wav", hi_loop, peak_target=0.86, widen_samples=19)

    pops = find_real_exhaust_pops(sources, count=4)
    for i, (_, _, _, clip, _) in enumerate(pops, 1):
        write_wav_stereo(f"sfx_exhaust_pop_{i}.wav", clip, peak_target=0.92, widen_samples=9)
    print("[extract_real_car_audio] Done writing engine_loop.wav, engine_high_loop.wav, sfx_exhaust_pop_1..4.wav")


if __name__ == "__main__":
    main()
