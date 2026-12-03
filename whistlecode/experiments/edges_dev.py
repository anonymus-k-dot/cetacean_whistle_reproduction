"""WC-R15 second step (PLAN.md section 8.7, "Added 2026-12-03 (WC-R15, second step)"): what does the whistle-only network read
in a real whistle placed into our messages: its edges, the quiet gap around it, or the cutting?

Encounter 214 only. Uses the pool, messages and halves of the first step (experiments/playing_dev.py, EXP-031):

- transplant_wide  each pool whistle cut WIDE_FRAMES earlier and later than the tracker's ends, fading in and out over them,
                   sent in the same slots and messages as the first step's `transplant`
- home             each pool whistle cleaned exactly as for `transplant` (the same cells, the same spectral subtraction) but
                   left in its own recording at its own place, then detected again
- transplant_raw   (third step) each pool whistle cut with the same cells as `transplant` but without spectral subtraction,
                   so it keeps its own noise and leaves no hole; same slots and messages
- quiet reference  real reference-half whistles where no other whistle starts from slot_early_s before to slot_late_s after
                   them, as the bank guarantees for a data whistle; the check is made the same way

Every side is scored with E7's features and the whistle-only network at 1 dB SNR matching, against all reference whistles and
against the quiet ones.

    python whistlecode/experiments/edges_dev.py pool          # the first step's pool again, with wide cuts and start times
    python whistlecode/experiments/edges_dev.py reference     # reference and source halves again, with the quiet-gap flag
    python whistlecode/experiments/edges_dev.py coded         # transplant_wide
    python whistlecode/experiments/edges_dev.py home
    python whistlecode/experiments/edges_dev.py score check transplant transplant_wide home synth synth_sea
    python whistlecode/experiments/edges_dev.py pool-raw      # third step: the same cuts without spectral subtraction
    python whistlecode/experiments/edges_dev.py coded-raw
    python whistlecode/experiments/edges_dev.py score transplant_raw

Results: whistlecode/outputs/edges_dev/ (gitignored): pool_wide.pkl, rows_*.pkl, score_<side>.json, record_<script>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from scipy import signal

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import floors_dev as fd  # noqa: E402
import paper_eval as pe  # noqa: E402
import playing_dev as pd  # noqa: E402
import realism_score as rs  # noqa: E402
from wcode import channel, detect, realism, sender  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

WIDE_FRAMES = 8                     # [DECISION] 43 ms more at each end, faded in and out over them
MATCH_S, MATCH_HZ = 0.03, 300.0     # [DECISION] home: a track this close in start and centre is the whistle detected again
OUT = PROJECT_ROOT / "whistlecode" / "outputs" / "edges_dev"
FIRST = PROJECT_ROOT / "whistlecode" / "outputs" / "playing_dev"


def _istft(z: np.ndarray) -> np.ndarray:
    with warnings.catch_warnings():         # the first sample has window weight 0; it lies outside every kept cell
        warnings.filterwarnings("ignore", message="NOLA condition failed")
        return signal.istft(z, realism.FS, window="hann", nperseg=realism.NFFT, noverlap=realism.NFFT - realism.HOP, boundary=False)[1]


def _cells(shape: tuple, rows: np.ndarray, first_col: int) -> np.ndarray:
    """playing_dev.cut_out's cells: within CUT_BINS of the whistle and its 2nd and 3rd harmonics, one column per row value."""
    mask = np.zeros(shape, dtype=bool)
    for k in (1, 2, 3):
        for j, r in enumerate(rows):
            c = int(round(k * r))
            if c - pd.CUT_BINS < shape[0] and 0 <= first_col + j < shape[1]:
                mask[max(0, c - pd.CUT_BINS):c + pd.CUT_BINS + 1, first_col + j] = True
    return mask


def wide_cut(z: np.ndarray, floor: np.ndarray, t: detect.Track) -> np.ndarray | None:
    """playing_dev.cut_out with WIDE_FRAMES more before and after the whistle (fewer at the recording's ends), faded in and out
    over them, starting WIDE_FRAMES (or what is available) before the tracker's start. None exactly where cut_out gives None,
    so the pool keeps its whistles and its order."""
    n = len(t.freq_hz)
    f0 = int(round(t.start_s * realism.FS / realism.HOP))
    if f0 - 2 < 0 or f0 + n + pd.TAIL_FRAMES + 2 > z.shape[1]:
        return None
    pre = min(WIDE_FRAMES, f0 - 2)
    post = min(WIDE_FRAMES, z.shape[1] - (f0 + n + pd.TAIL_FRAMES + 2))
    lo, hi = f0 - 2 - pre, f0 + n + pd.TAIL_FRAMES + post + 2
    block = z[:, lo:hi]
    f = np.asarray(t.freq_hz, dtype=np.float64)
    rows = np.r_[np.full(pre, f[0]), f, np.full(pd.TAIL_FRAMES + post, f[-1])] / realism.BIN_HZ
    weight = np.ones(len(rows))
    ramp = lambda m: 0.5 - 0.5 * np.cos(np.pi * (np.arange(m) + 0.5) / max(m, 1))
    weight[:pre] = ramp(pre)
    if post:
        weight[-post:] = ramp(post)[::-1]
    mask = _cells(block.shape, rows, 2).astype(np.float64) * np.r_[0.0, 0.0, weight, np.zeros(block.shape[1] - 2 - len(rows))][None, :]
    mag = np.abs(block)
    gain = np.clip(1.0 - (pd.SUBTRACT * floor[:, None] / np.maximum(mag, 1e-12)) ** 2, 0.0, 1.0)
    y = _istft(block * mask * gain)
    ridge = np.round(rows[pre:pre + n]).astype(np.int64)
    amp = 2 * np.max([mag[np.clip(ridge + d, 0, mag.shape[0] - 1), np.arange(n) + 2 + pre] for d in (-1, 0, 1)], axis=0)
    a = float(np.median(amp))
    return (y[2 * realism.HOP:] / a).astype(np.float32) if a > 0 else None


def raw_cut(z: np.ndarray, t: detect.Track) -> np.ndarray | None:
    """playing_dev.cut_out without spectral subtraction: the same cells, the same start and the same scaling, with the
    whistle's own noise kept in them."""
    n = len(t.freq_hz)
    f0 = int(round(t.start_s * realism.FS / realism.HOP))
    lo, hi = f0 - 2, f0 + n + pd.TAIL_FRAMES + 2
    if lo < 0 or hi > z.shape[1]:
        return None
    block = z[:, lo:hi]
    rows = np.r_[np.asarray(t.freq_hz, dtype=np.float64), np.full(pd.TAIL_FRAMES, float(t.freq_hz[-1]))] / realism.BIN_HZ
    y = _istft(block * _cells(block.shape, rows, 2))
    mag = np.abs(block)
    ridge = np.round(rows[:n]).astype(np.int64)
    amp = 2 * np.max([mag[np.clip(ridge + d, 0, mag.shape[0] - 1), np.arange(n) + 2] for d in (-1, 0, 1)], axis=0)
    a = float(np.median(amp))
    return (y[2 * realism.HOP:] / a).astype(np.float32) if a > 0 else None


def clean_in_place(x: np.ndarray, tracks: list[detect.Track]) -> np.ndarray:
    """The recording with each track's cells (playing_dev.cut_out's) replaced by their cleaned version: everything else stays."""
    z = pd.stft(x)
    floor = np.median(np.abs(z), axis=1)
    gain = np.clip(1.0 - (pd.SUBTRACT * floor[:, None] / np.maximum(np.abs(z), 1e-12)) ** 2, 0.0, 1.0)
    mask = np.zeros(z.shape, dtype=bool)
    for t in tracks:
        f0 = int(round(t.start_s * realism.FS / realism.HOP))
        rows = np.r_[np.asarray(t.freq_hz, dtype=np.float64), np.full(pd.TAIL_FRAMES, float(t.freq_hz[-1]))] / realism.BIN_HZ
        mask |= _cells(z.shape, rows, f0)
    keep = np.where(mask, gain, 1.0)
    y = _istft(z * keep)
    return np.r_[y, np.asarray(x[len(y):], dtype=np.float64)][:len(x)].astype(np.float32)


def quiet(starts: np.ndarray, i: int, cfg: dict) -> bool:
    """No other whistle starts from slot_early_s before whistle i to slot_late_s after it (the bank's rule for a data whistle)."""
    b = cfg["bank"]
    d = np.delete(starts, i) - starts[i]
    return not bool(np.any((d >= -float(b["slot_early_s"])) & (d <= float(b["slot_late_s"]))))


# ---------------------------------------------------------------------------------------------- collection
def rebuild_pool(cfg: dict, det: detect.Detector, pcfg, recordings: list[int]) -> list[dict]:
    """playing_dev.build_pool again, step for step, keeping each whistle's track and its wide cut as well."""
    files = channel.noise_files(pd.ENCOUNTER)
    pool = []
    for g in recordings:
        x = channel.load_noise(files[g], cfg, pcfg)
        mag, floor = rs.spectrum(x)
        z = pd.stft(x)
        zfloor = np.median(np.abs(z), axis=1)
        for t in det.tracks(x, realism.FS):
            row = fd.make_row(t, mag, floor, f"{pd.ENCOUNTER}-{g}")
            if row is None or row["snr"] < pd.POOL_MIN_SNR_DB:
                continue
            audio = pd.cut_out(z, zfloor, t)
            if audio is not None:
                pool.append({"group": row["group"], "recording": g, "start_s": float(t.start_s), "freq_hz": np.asarray(t.freq_hz, dtype=np.float32),
                             "hop_s": float(t.hop_s), "fc": float(t.centre_hz), "snr": float(row["snr"]), "f": row["f"], "audio": audio,
                             "audio_wide": wide_cut(z, zfloor, t)})
    order = np.random.default_rng([pd.SEED, 4]).permutation(len(pool))
    return [pool[int(i)] for i in order]


def reference(cfg: dict, det: detect.Detector, pcfg) -> dict:
    """Both halves' in-range real whistles, as EXP-030's rows, each with the quiet-gap flag."""
    files = channel.noise_files(pd.ENCOUNTER)
    src, ref = pd.halves(len(files))
    out: dict = {"source": [], "reference": []}
    for name, recs in (("source", src), ("reference", ref)):
        for g in sorted(recs):
            x = channel.load_noise(files[g], cfg, pcfg)
            mag, floor = rs.spectrum(x)
            tracks = det.tracks(x, realism.FS)
            starts = np.array([t.start_s for t in tracks])
            for i, t in enumerate(tracks):
                r = fd.make_row(t, mag, floor, f"{pd.ENCOUNTER}-{g}")
                if r is not None:
                    r["quiet"] = quiet(starts, i, cfg)
                    out[name].append(r)
    return out


def home_rows(cfg: dict, det: detect.Detector, pcfg, pool: list[dict]) -> list[dict]:
    """The pool whistles cleaned in place in their own recordings and detected again."""
    files = channel.noise_files(pd.ENCOUNTER)
    rows = []
    for g in sorted({it["recording"] for it in pool}):
        mine = [it for it in pool if it["recording"] == g]
        x = channel.load_noise(files[g], cfg, pcfg)
        y = clean_in_place(x, [detect.Track(it["start_s"], it["freq_hz"].astype(np.float64), it["hop_s"]) for it in mine])
        mag, floor = rs.spectrum(y)
        tracks = det.tracks(y, realism.FS)
        t0 = np.array([t.start_s for t in tracks])
        fc = np.array([t.centre_hz for t in tracks])
        for it in mine:
            ok = np.flatnonzero((np.abs(t0 - it["start_s"]) <= MATCH_S) & (np.abs(fc - it["fc"]) <= MATCH_HZ))
            if len(ok):
                r = fd.make_row(tracks[int(ok[np.argmin(np.abs(t0[ok] - it["start_s"]))])], mag, floor, f"home-{g}")
                if r is not None:
                    rows.append(r)
    return rows


# ---------------------------------------------------------------------------------------------- commands
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("pool", "reference", "coded", "home", "score", "pool-raw", "coded-raw"))
    ap.add_argument("names", nargs="*", default=[])
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    cfg = default_config()
    rs.S["seed"] = pd.SEED
    t_all = time.perf_counter()

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t_all) / 60:.1f} min]", flush=True)

    def refuse(path: Path) -> None:
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten (delete it by hand to redo)")

    stamp = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    script = pe._sha256(Path(__file__).resolve())
    if args.command in ("pool", "reference", "home", "coded", "pool-raw", "coded-raw"):
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        OUT.mkdir(parents=True, exist_ok=True)
        record = OUT / f"record_{script[:8]}.json"
        if not record.exists():
            rec = pe.frozen_record(cfg, base)
            rec.update(seed=pd.SEED, script_sha256=script, playing_dev_sha256=pe._sha256(Path(pd.__file__).resolve()))
            record.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    if args.command == "pool":
        refuse(OUT / "pool_wide.pkl")
        first = fd._load(FIRST / "pool.pkl")
        pool = rebuild_pool(cfg, det, base.pcfg, first["recordings"])
        same = len(pool) == len(first["pool"]) and all(np.array_equal(a["freq_hz"], b["freq_hz"]) and np.array_equal(a["audio"], b["audio"])
                                                       for a, b in zip(pool, first["pool"]))
        if not same:
            raise SystemExit("the rebuilt pool differs from the first step's; nothing is written")
        fd._save({"created_utc": stamp(), "recordings": first["recordings"], "pool": pool}, OUT / "pool_wide.pkl")
        note(f"pool: {len(pool)} whistles, identical to the first step's, with wide cuts and start times")
        return 0
    if args.command == "reference":
        refuse(OUT / "rows_reference.pkl")
        res = reference(cfg, det, base.pcfg)
        fd._save({"created_utc": stamp(), **res}, OUT / "rows_reference.pkl")
        for k, v in res.items():
            note(f"{k}: {len(v)} in-range whistles, {sum(r['quiet'] for r in v)} with the quiet gap")
        return 0
    if args.command == "home":
        refuse(OUT / "rows_home.pkl")
        pool = fd._load(OUT / "pool_wide.pkl")["pool"]
        rows = home_rows(cfg, det, base.pcfg, pool)
        fd._save({"created_utc": stamp(), "script_sha256": script, "rows": rows}, OUT / "rows_home.pkl")
        note(f"home: {len(rows)} of {len(pool)} pool whistles detected again after cleaning in place")
        return 0
    if args.command == "pool-raw":
        refuse(OUT / "pool_raw.pkl")
        pool = fd._load(OUT / "pool_wide.pkl")["pool"]
        files = channel.noise_files(pd.ENCOUNTER)
        raw: dict[int, np.ndarray] = {}
        for g in sorted({it["recording"] for it in pool}):
            z = pd.stft(channel.load_noise(files[g], cfg, base.pcfg))
            for i, it in enumerate(pool):
                if it["recording"] == g:
                    raw[i] = raw_cut(z, detect.Track(it["start_s"], it["freq_hz"].astype(np.float64), it["hop_s"]))
        if any(raw[i] is None or len(raw[i]) != len(it["audio"]) for i, it in enumerate(pool)):
            raise SystemExit("an uncleaned cut differs in length from its cleaned one; nothing is written")
        fd._save({"created_utc": stamp(), "pool": [{**it, "audio": raw[i]} for i, it in enumerate(pool)]}, OUT / "pool_raw.pkl")
        note(f"pool_raw: {len(pool)} whistles cut without spectral subtraction")
        return 0
    if args.command in ("coded", "coded-raw"):
        name = "transplant_raw" if args.command == "coded-raw" else "transplant_wide"
        refuse(OUT / f"rows_{name}.pkl")
        if name == "transplant_raw":
            pool = fd._load(OUT / "pool_raw.pkl")["pool"]
        else:
            pool = [{**it, "audio": it["audio_wide"]} for it in fd._load(OUT / "pool_wide.pkl")["pool"]]
        lib = fd.library_191(base, fd.out_dir(False))
        c = json.loads(json.dumps(cfg))
        c["realism"]["wobble_scale"] = 0.0
        tx = pd.PoolSender(c, base, lib, pool, "transplant")
        rows, messages = pd.coded_rows("transplant", tx, det, c)
        fd._save({"created_utc": stamp(), "version": name, "script_sha256": script, "messages": messages,
                  "pool_used": tx.cursor, "rows": rows}, OUT / f"rows_{name}.pkl")
        note(f"{name}: {len(rows)} data whistles from {messages} messages ({tx.cursor} pool whistles played)")
        return 0
    halves = fd._load(OUT / "rows_reference.pkl")
    refs = {"all": halves["reference"], "quiet": [r for r in halves["reference"] if r["quiet"]]}
    for name in args.names:
        path = OUT / f"score_{name}.json"
        refuse(path)
        if name == "check":
            sides = {"all": [{**r, "group": "src-" + r["group"]} for r in halves["source"]]}
            sides["quiet"] = [r for r in sides["all"] if r["quiet"]]
        else:
            src = OUT / f"rows_{name}.pkl" if name in ("transplant_wide", "home", "transplant_raw") else FIRST / f"rows_{name}.pkl"
            rows = fd._load(src)["rows"]
            sides = {"all": rows, "quiet": rows}
        res = {"created_utc": stamp(), "side": name, "script_sha256": script}
        for ref_name, ref in refs.items():
            other = sides[ref_name]
            res[ref_name] = {"reference": len(ref), "other": len(other),
                             **{kind: fd.score_kind(ref, other, kind, fine=True) for kind in ("feat", "whistle")}}
        path.write_text(json.dumps(res, indent=1), encoding="utf-8")
        note(f"{name}: " + " || ".join(f"against {k} reference ({v['reference']}): features {v['feat']['auc']:.3f} +/- {v['feat']['spread']:.3f}, "
                                       f"whistle-only {v['whistle']['auc']:.3f} +/- {v['whistle']['spread']:.3f}"
                                       for k, v in ((k, res[k]) for k in refs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
