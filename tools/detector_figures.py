"""Draw the detector figures in docs/figures/ with the project's own detector, ridgenet-v2c.

    python tools/detector_figures.py real        # one 2017 recording through S1-S6 -> detector_v2c_real_2017.png
    python tools/detector_figures.py synthetic   # one training sample of the v2c generator -> detector_v2c_synthetic_sample.png
    python tools/detector_figures.py scan        # print candidate windows and sample indices (chooses nothing)
    python tools/detector_figures.py walkthrough # the numbers of the detector guide's worked examples (sections 5, 6.5, 8.1, 10)

The real figure uses `configs/pipeline.toml` and the v2c checkpoint it names. The real
recording is the validation file used elsewhere in the documents (`1705_20170930_015147_062`, encounter 191); the
synthetic sample comes from v2c's own generator settings (`models/detector/ridgenet-v2c/detector_config.json`) and the
training background bank (`data/synthetic/backgrounds/`, encounter 191). Needs the
encounter-191 audio and the background bank on disk.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whistlepipe import audio, dsp  # noqa: E402
from whistlepipe.config import Cfg, band_bins, load_pipeline_config  # noqa: E402
from whistlepipe.detector.conditioning import condition  # noqa: E402
from whistlepipe.detector.ridgenet import RidgeDetector  # noqa: E402
from whistlepipe.tracking import run_s6  # noqa: E402

OUT = ROOT / "docs" / "figures"
REAL_STEM = "1705_20170930_015147_062"   # [DECISION] the validation file the documents already use (waveform figure)
REAL_WINDOW_S = (4.0, 7.0)               # [DECISION] chosen with `scan`: dense, clear whistles and a few clicks
SYNTH_INDEX = 0                          # [DECISION] chosen with `scan`: three loud whistles, two faint ones, masked background


def _v2c_detector_config() -> Cfg:
    """The generator settings v2c was trained with, as stored beside its checkpoint (configs/detector.toml holds v1's)."""
    import json
    return Cfg(json.loads((ROOT / "models" / "detector" / "ridgenet-v2c" / "detector_config.json").read_text(encoding="utf-8")))


def _real_stages():
    cfg = load_pipeline_config()
    path = audio.find_raw_file(cfg, REAL_STEM)
    spec = dsp.s4_stft(dsp.s3_highpass(dsp.s2_resample(audio.s1_select_channel(path, cfg), cfg), cfg), cfg)
    det = RidgeDetector.from_checkpoint(ROOT / cfg["decisions"]["s5"]["checkpoint"], cfg)
    dm = det.predict(spec)
    k_lo, k_hi = band_bins(cfg)
    x = condition(spec.db[:, k_lo:k_hi + 1], det.cond)
    tracks = run_s6(dm, cfg).tracks
    return cfg, spec, dm, x, tracks, (k_lo, k_hi), det.version


def walkthrough() -> None:
    """Every number the guide quotes from the real recording, in the order the guide quotes them."""
    import time

    from whistlepipe.detector.conditioning import noise_floor_db
    from whistlepipe.tracking import track_confidence_map

    cfg = load_pipeline_config()
    path = audio.find_raw_file(cfg, REAL_STEM)
    print("file", audio.audio_info(path))
    t0 = time.perf_counter()
    s1 = audio.s1_select_channel(path, cfg)
    s2 = dsp.s2_resample(s1, cfg)
    spec = dsp.s4_stft(dsp.s3_highpass(s2, cfg), cfg)
    t1 = time.perf_counter()
    det = RidgeDetector.from_checkpoint(ROOT / cfg["decisions"]["s5"]["checkpoint"], cfg, "cpu")
    dm = det.predict(spec)
    t2 = time.perf_counter()
    res = track_confidence_map(dm.conf, dm.bin_lo, cfg)
    t3 = time.perf_counter()
    k_lo, k_hi = band_bins(cfg)
    band = spec.db[:, k_lo:k_hi + 1]
    x = condition(band, det.cond)
    tau = float(cfg["decisions"]["s6"]["peak_threshold"])
    print(f"S1 {len(s1.samples):,} samples at {s1.fs:g} Hz; S2 {len(s2.samples):,} at {s2.fs:g} Hz; S4 {spec.db.shape}; "
          f"band {k_lo}-{k_hi} {band.shape} = {band.size:,} nodes; x {x.min():.1f} to {x.max():.1f}")
    print(f"{100 * (dm.conf >= tau).mean():.2f} % of nodes >= {tau}; S6 {res.stats}; kept {len(res.tracks)}")
    print(f"time on the CPU: S1-S4 {t1 - t0:.2f} s, S5 {t2 - t1:.2f} s, S6 {t3 - t2:.2f} s")
    hop, ft = spec.hop_s, spec.frame_center_times_s()
    inwin = [tr for tr in res.tracks if REAL_WINDOW_S[0] <= ft[tr.frames[0]] <= REAL_WINDOW_S[1]]
    tr = max(inwin, key=lambda tr: len(tr.frames))
    print(f"track {tr.id}: frames {tr.frames[0]}-{tr.frames[-1]} ({len(tr.frames)}, {len(tr.frames) * hop * 1e3:.0f} ms), "
          f"{tr.freq_hz[0]:.0f} -> {tr.freq_hz[-1]:.0f} Hz, observed {int(tr.observed.sum())} "
          f"({100 * tr.observed.mean():.0f} %), mean confidence {tr.conf[tr.observed].mean():.3f}")
    mid = len(tr.frames) // 2
    fr, f_hz = int(tr.frames[mid]), float(tr.freq_hz[mid])
    j = int(round(f_hz / spec.bin_hz)) - k_lo
    floor = noise_floor_db(band, int(det.cond["block_frames"]), int(det.cond["median_blocks"]))
    cols = range(j - 4, j + 5)
    print(f"node: frame {fr} (t {ft[fr]:.2f} s), track at {f_hz:.1f} Hz, bin {j + k_lo}")
    for name, arr in (("S4 dB", band), ("floor", floor), ("x", x), ("conf", dm.conf)):
        print(f"  {name:6s}", {k_lo + c: round(float(arr[fr, c]), 3) for c in cols})
    am, a0, ap = (float(dm.conf[fr, j + d]) for d in (-1, 0, 1))
    kf = j + k_lo + (ap - am) / (am + a0 + ap)
    print(f"  refined peak: bin {kf:.3f} = {kf * spec.bin_hz:.1f} Hz")
    for r in res.rejected:
        if REAL_WINDOW_S[0] <= ft[r["start_frame"]] <= REAL_WINDOW_S[1] and r["reason"] == "harmonic":
            print(f"  rejected as harmonic: {ft[r['start_frame']]:.2f} s, {r['span']} frames, {r['mean_freq_hz']:.0f} Hz")
    from whistlepipe.synth.dataset import make_sampler
    s = make_sampler(cfg, _v2c_detector_config(), "train").sample(SYNTH_INDEX)
    print(f"synthetic sample {SYNTH_INDEX}: {100 * float((s['y'] > 0.1).mean()):.2f} % whistle nodes, SNR {s['meta']['snr_db']}")


def scan() -> None:
    cfg, spec, dm, x, tracks, _, _ = _real_stages()
    hop = spec.hop_s
    starts = np.array([t.frames[0] * hop for t in tracks])
    print(f"{len(tracks)} tracks in {spec.n_frames * hop:.1f} s")
    for a in np.arange(0, 57, 1.0):
        n = int(((starts >= a) & (starts < a + 3)).sum())
        print(f"  {a:4.0f}-{a + 3:.0f} s: {n} tracks")
    from whistlepipe.synth.dataset import make_sampler
    s = make_sampler(cfg, _v2c_detector_config(), "train")
    for i in range(12):
        r = s.sample(i)
        print(f"  sample {i}: {r['meta']['n_whistles']} whistles, SNR {r['meta']['snr_db']}, "
              f"{int((r['w'] == 0).sum())} ignored nodes ({r['meta']['n_bg_ignored']} in the background), "
              f"{100 * float((r['y'] > 0.1).mean()):.2f} % whistle nodes")


def _style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titlelocation": "left", "axes.titlesize": 12})
    return plt


def real() -> Path:
    plt = _style()
    cfg, spec, dm, x, tracks, (k_lo, k_hi), version = _real_stages()
    hop, bin_hz = spec.hop_s, spec.bin_hz
    t = spec.frame_center_times_s()
    a, b = (np.searchsorted(t, REAL_WINDOW_S[0]), np.searchsorted(t, REAL_WINDOW_S[1]))
    ext = [t[a], t[b - 1], k_lo * bin_hz / 1e3, k_hi * bin_hz / 1e3]
    band_db = spec.db[a:b, k_lo:k_hi + 1]
    vmax = np.percentile(band_db, 99.7)
    fig, axs = plt.subplots(4, 1, figsize=(12.7, 13.4), sharex=True, constrained_layout=True)
    panels = [
        ("A. Spectrogram (S4)", band_db, "Blues", (vmax - 35, vmax), "dB"),
        ("B. Detector input: dB above the local noise floor, clipped and scaled", x[a:b], "Blues", (-0.5, 2.0), "x"),
        ("C. Detector output (S5): confidence that a point lies on a whistle", dm.conf[a:b], "Blues", (0, 1), "confidence"),
    ]
    for ax, (title, img, cmap, (lo, hi), lab) in zip(axs, panels):
        im = ax.imshow(img.T, origin="lower", aspect="auto", extent=ext, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(title)
        ax.set_ylabel("kHz")
        fig.colorbar(im, ax=ax, pad=0.01, label=lab)
    ax = axs[3]
    im = ax.imshow(band_db.T, origin="lower", aspect="auto", extent=ext, cmap="Greys", vmin=vmax - 35, vmax=vmax,
                   interpolation="nearest")
    fig.colorbar(im, ax=ax, pad=0.01, label="dB")
    colours = plt.get_cmap("tab10").colors
    n_in = 0
    for i, tr in enumerate(tracks):
        ts = tr.frames * hop + t[0]
        keep = (ts >= ext[0]) & (ts <= ext[1])
        if keep.any():
            ax.plot(ts[keep], tr.freq_hz[keep] / 1e3, color=colours[i % 10], lw=2.0)
            n_in += 1
    ax.set_title(f"D. Tracks (S6): {n_in} whistles followed, one colour each")
    ax.set_ylabel("kHz")
    ax.set_xlabel("Time in recording (s)")
    ax.set_xlim(ext[0], ext[1])
    fig.suptitle(f"{version} on a 2017 false killer whale recording (encounter 191, {REAL_STEM})", x=0.01, ha="left",
                 fontsize=12, color="0.35")
    out = OUT / "detector_v2c_real_2017.png"
    fig.savefig(out, dpi=100)
    print("wrote", out.relative_to(ROOT), f"({n_in} tracks in {REAL_WINDOW_S[0]}-{REAL_WINDOW_S[1]} s)")
    return out


def synthetic() -> Path:
    plt = _style()
    from whistlepipe.synth.dataset import make_sampler
    cfg, dcfg = load_pipeline_config(), _v2c_detector_config()
    s = make_sampler(cfg, dcfg, "train").sample(SYNTH_INDEX)
    k_lo, k_hi = band_bins(cfg)
    hop = cfg["paper"]["hop"] / cfg["paper"]["fs_target_hz"]
    bin_hz = cfg["paper"]["fs_target_hz"] / cfg["paper"]["nfft"]
    T = s["x"].shape[0]
    ext = [0, T * hop, k_lo * bin_hz / 1e3, k_hi * bin_hz / 1e3]
    fig, axs = plt.subplots(3, 1, figsize=(12.7, 9.9), sharex=True, constrained_layout=True)
    panels = [
        ("A. Detector input: synthetic whistles laid over a real 2017 recording", s["x"], (-0.5, 2.0)),
        ("B. What it is taught to find: the ridges of the whistles loud enough to see", s["y"], (0, 1)),
        ("C. Not marked either way (loss weight 0): parts too faint to see, and probable real whistles in the background",
         (s["w"] == 0).astype(float), (0, 1)),
    ]
    for ax, (title, img, (lo, hi)) in zip(axs, panels):
        im = ax.imshow(img.T, origin="lower", aspect="auto", extent=ext, cmap="Blues", vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(title)
        ax.set_ylabel("kHz")
        fig.colorbar(im, ax=ax, pad=0.01)
    axs[-1].set_xlabel("Time in sample (s)")
    snr = ", ".join(f"{v:g}" for v in s["meta"]["snr_db"])
    fig.suptitle(f"One ridgenet-v2c training sample ({s['meta']['n_whistles']} whistles, SNR {snr} dB)", x=0.01,
                 ha="left", fontsize=12, color="0.35")
    out = OUT / "detector_v2c_synthetic_sample.png"
    fig.savefig(out, dpi=100)
    print("wrote", out.relative_to(ROOT), s["meta"])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["real", "synthetic", "scan", "walkthrough"])
    {"real": real, "synthetic": synthetic, "scan": scan, "walkthrough": walkthrough}[ap.parse_args().what]()
