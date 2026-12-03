"""WC-R15 first step (PLAN.md section 8.7, "Added 2026-12-03"): is the gap WC-R9 found in our synthesis, the missing sea, or
in contours tracked twice?

Encounter 214 only; encounter 276 is never touched. The encounter's recordings are split once at random into a source half and
a reference half. The pool is the clean in-range real whistles of the source half (at least POOL_MIN_SNR_DB above the noise),
each used once in a fixed random order. Every version sends the same 12-character messages, alternating 15 and 20 dB of
encounter-214 noise, and puts the same pool whistle into the same slot at the whistle's own pitch, until the pool runs out:

- synth        the whistle's tracked contour played by our sender with a recorded voice, as deployed
- synth_sea    the same through the simulated sea (echoes and absorption, closing speed 0)
- transplant   the real whistle's own sound, cut out of its recording with its harmonics and a 20 ms echo tail, the noise in
               the cut reduced by spectral subtraction
- synth_rough  as synth, with the contour's deviation from its cubic fit made ROUGH times larger

Each is scored against the real whistles of the reference half (EXP-030's rows), with E7's features, the whistle-only network
of WC-R9 and shape features alone, all at 1 dB SNR matching. Checks: the source half's own real whistles (should be near 0.5)
and real encounter-191 whistles.

    python whistlecode/experiments/playing_dev.py pool
    python whistlecode/experiments/playing_dev.py coded synth synth_sea transplant synth_rough
    python whistlecode/experiments/playing_dev.py score source_real real_191 synth synth_sea transplant synth_rough
    python whistlecode/experiments/playing_dev.py paired           # the same whistles' features, version by version
    (--quick: 4 source recordings, into outputs/playing_dev_quick)

Results: whistlecode/outputs/playing_dev/ (gitignored): pool.pkl, rows_<version>.pkl, score_<side>.json, paired.json,
record_<script>.json. Reads EXP-030's rows (outputs/floors_dev/) and voices_191.npz.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import floors_dev as fd  # noqa: E402
import paper_eval as pe  # noqa: E402
import realism_score as rs  # noqa: E402
from wcode import channel, contour, detect, realism, sea, sender, synth  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

SEED = 20261203                     # [DECISION] WC-R15 development only; no other run uses it
ENCOUNTER = 214                     # [PLAN] 8.7: second-round development uses encounter 214 only
POOL_MIN_SNR_DB = 15.0              # [DECISION] clean enough to cut out of the recording
MESSAGE_CHARS = 12                  # [DECISION] short messages, so the small pool fills many messages
SNRS_DB = (15.0, 20.0)              # [PLAN] as E7: messages alternate between these
ROUGH = 1.5                         # [DECISION] synth_rough: deviation from the cubic fit made this much larger
CUT_BINS = 3                        # [DECISION] transplant: cells this close to the whistle or a harmonic are kept ...
TAIL_FRAMES = 4                     # [DECISION] ... and this many frames after its end (21 ms of echo tail)
SUBTRACT = 1.5                      # [DECISION] spectral subtraction: gain = max(0, 1 - (SUBTRACT x noise level / level)^2)
VERSIONS = ("synth", "synth_sea", "transplant", "synth_rough")
FLOORS = PROJECT_ROOT / "whistlecode" / "outputs" / "floors_dev"


def out_dir(quick: bool) -> Path:
    return PROJECT_ROOT / "whistlecode" / "outputs" / ("playing_dev_quick" if quick else "playing_dev")


def halves(n_recordings: int) -> tuple[set[int], set[int]]:
    """(source, reference) recording indices of encounter 214: one fixed random split."""
    order = np.random.default_rng([SEED, 1]).permutation(n_recordings)
    return set(order[:n_recordings // 2].tolist()), set(order[n_recordings // 2:].tolist())


# ---------------------------------------------------------------------------------------------- cutting a whistle out
def stft(x: np.ndarray) -> np.ndarray:
    """The STFT realism_score.spectrum uses (Hann, NFFT, HOP), complex, scaled so 2 |Z| is a steady tone's amplitude."""
    _, _, z = signal.stft(np.asarray(x, dtype=np.float64), realism.FS, window="hann", nperseg=realism.NFFT,
                          noverlap=realism.NFFT - realism.HOP, boundary=None, padded=False)
    return z


def cut_out(z: np.ndarray, floor: np.ndarray, t: detect.Track) -> np.ndarray | None:
    """The whistle's own sound from the recording's STFT z (floor: median |z| per bin), starting at the track's first frame and
    scaled so that its fundamental's median amplitude is 1, as a synthesized whistle's. Only cells within CUT_BINS of the
    whistle or its 2nd and 3rd harmonics are kept, TAIL_FRAMES beyond its end; the noise in them is reduced by spectral
    subtraction. None when the whistle is too close to the recording's ends."""
    n = len(t.freq_hz)
    f0 = int(round(t.start_s * realism.FS / realism.HOP))
    lo, hi = f0 - 2, f0 + n + TAIL_FRAMES + 2
    if lo < 0 or hi > z.shape[1]:
        return None
    block = z[:, lo:hi]
    rows = np.r_[np.asarray(t.freq_hz, dtype=np.float64), np.full(TAIL_FRAMES, float(t.freq_hz[-1]))] / realism.BIN_HZ
    mask = np.zeros(block.shape, dtype=bool)
    for k in (1, 2, 3):
        for j, r in enumerate(rows):
            c = int(round(k * r))
            if c - CUT_BINS < block.shape[0]:
                mask[max(0, c - CUT_BINS):c + CUT_BINS + 1, j + 2] = True
    mag = np.abs(block)
    gain = np.clip(1.0 - (SUBTRACT * floor[:, None] / np.maximum(mag, 1e-12)) ** 2, 0.0, 1.0)
    with warnings.catch_warnings():         # the block's first sample has window weight 0; it lies outside every kept cell
        warnings.filterwarnings("ignore", message="NOLA condition failed")
        _, y = signal.istft(block * mask * gain, realism.FS, window="hann", nperseg=realism.NFFT,
                            noverlap=realism.NFFT - realism.HOP, boundary=False)
    ridge = np.round(rows[:n]).astype(np.int64)
    amp = 2 * np.max([mag[np.clip(ridge + d, 0, mag.shape[0] - 1), np.arange(n) + 2] for d in (-1, 0, 1)], axis=0)
    a = float(np.median(amp))
    return (y[2 * realism.HOP:] / a).astype(np.float32) if a > 0 else None


@dataclass(frozen=True)
class PoolContour(contour.Contour):
    """A pool whistle's contour as played: at its own pitch fc, and with its own sound when `audio` is set."""
    fc: float = 0.0
    audio: np.ndarray | None = None
    pool_index: int = -1


def build_pool(cfg: dict, det: detect.Detector, pcfg, recordings: list[int]) -> list[dict]:
    files = channel.noise_files(ENCOUNTER)
    pool = []
    for g in recordings:
        x = channel.load_noise(files[g], cfg, pcfg)
        mag, floor = rs.spectrum(x)
        z = stft(x)
        zfloor = np.median(np.abs(z), axis=1)
        for t in det.tracks(x, realism.FS):
            row = fd.make_row(t, mag, floor, f"{ENCOUNTER}-{g}")
            if row is None or row["snr"] < POOL_MIN_SNR_DB:
                continue
            audio = cut_out(z, zfloor, t)
            if audio is not None:
                pool.append({"group": row["group"], "freq_hz": np.asarray(t.freq_hz, dtype=np.float32), "hop_s": float(t.hop_s),
                             "fc": float(t.centre_hz), "snr": float(row["snr"]), "f": row["f"], "audio": audio})
    order = np.random.default_rng([SEED, 4]).permutation(len(pool))
    return [pool[int(i)] for i in order]


# ---------------------------------------------------------------------------------------------- the sender
class PoolEmpty(Exception):
    pass


def played_contour(item: dict, index: int, version: str) -> PoolContour:
    f = item["freq_hz"].astype(np.float64)
    if version == "synth_rough":
        x = np.arange(len(f)) / len(f)
        fit = np.polyval(np.polyfit(x, f, 3), x)
        f = fit + ROUGH * (f - fit)
    audio = item["audio"] if version == "transplant" else None
    return PoolContour(contour.centred(f), float(item["hop_s"]), fc=float(item["fc"]), audio=audio, pool_index=index)


class PoolSender(sender.Sender):
    """The deployed sender whose data whistles are the pool's, in order, each at its own pitch."""

    def __init__(self, cfg: dict, base: sender.Sender, library: realism.Library, source: list[dict], version: str):
        super().__init__(cfg, rhythm_bank=base.bank, library=library)
        self.source, self.version, self.cursor = source, version, 0

    def _shapes(self, idx: np.ndarray, tau: float, rng: np.random.Generator):
        n = len(idx)
        if self.cursor + n > len(self.source):
            raise PoolEmpty
        out = [played_contour(self.source[self.cursor + i], self.cursor + i, self.version) for i in range(n)]
        self.cursor += n
        return out, np.zeros(n, dtype=np.int64), np.zeros(n, dtype=bool)

    def send(self, *args, **kwargs):
        """sender.Sender.send, with pool whistles played at their own pitch, or as their own sound."""
        original = synth.voiced_whistle

        def voiced(c, fc_hz, *a, **k):
            if isinstance(c, PoolContour):
                return c.audio.astype(np.float64) if c.audio is not None else original(c, c.fc, *a, **k)
            return original(c, fc_hz, *a, **k)

        synth.voiced_whistle = voiced
        try:
            return super().send(*args, **kwargs)
        finally:
            synth.voiced_whistle = original


def coded_rows(version: str, tx: PoolSender, det: detect.Detector, cfg: dict) -> tuple[list[dict], int]:
    """(data whistles as the detector picks them up, messages sent): messages until the pool runs out."""
    rng = np.random.default_rng([SEED, 2])
    alphabet = np.array(list(cfg["format2"]["alphabet"]))
    rows, m = [], 0
    while True:
        text = "".join(rng.choice(alphabet, MESSAGE_CHARS))
        seed = int(rng.integers(2 ** 31))
        snr = SNRS_DB[m % len(SNRS_DB)]
        try:
            sent = tx.send(text, f"r15-{seed}", seed % 256)
        except PoolEmpty:
            return rows, m
        water = None
        if version == "synth_sea":
            water = dataclasses.replace(sea.draw(np.random.default_rng([SEED, 3, m]), cfg), speed_mps=0.0, echoes=True)
        heard = channel.through_channel(sent.audio, sent.fs, snr, tx.pool, ENCOUNTER, seed, cfg, tx.pcfg, sea=water)
        start = heard.offset_s + sent.lead_in_s
        tracks = det.tracks(heard.audio, heard.fs)
        t0 = np.array([t.start_s for t in tracks])
        fc = np.array([t.centre_hz for t in tracks])
        mag, floor = rs.spectrum(heard.audio)
        for d in sent.data:
            at = start + d.slot.start_s
            ok = np.where((t0 >= at - rs.S["slot_early_s"]) & (t0 <= at + rs.S["slot_late_s"])
                          & (np.abs(fc - d.contour.fc) <= rs.S["pitch_window_hz"]))[0]
            if len(ok):
                r = fd.make_row(tracks[int(ok[np.argmin(np.abs(t0[ok] - at))])], mag, floor, f"{version}-{m}")
                if r is not None:
                    r["pool_index"] = int(d.contour.pool_index)
                    rows.append(r)
        m += 1


# ---------------------------------------------------------------------------------------------- scoring
def reference_rows(quick: bool) -> tuple[list[dict], list[dict]]:
    """(reference-half, source-half) real encounter-214 whistles, from EXP-030's rows."""
    real = fd._load(FLOORS / "rows_real_214.pkl")["rows"]
    src, ref = halves(len(channel.noise_files(ENCOUNTER)))
    g = lambda r: int(r["group"].split("-")[1])
    return [r for r in real if g(r) in ref], [r for r in real if g(r) in src]


def paired(out: Path) -> dict:
    """For pool whistles every version picked up: median features per version and the source whistle's own."""
    pool = fd._load(out / "pool.pkl")["pool"]
    rows = {v: {r["pool_index"]: r for r in fd._load(out / f"rows_{v}.pkl")["rows"]} for v in VERSIONS if (out / f"rows_{v}.pkl").exists()}
    common = sorted(set.intersection(*[set(r) for r in rows.values()])) if rows else []
    res = {"whistles": len(common), "features": {}}
    sides = {"source_real": [pool[i]["f"] for i in common], **{v: [rows[v][i]["f"] for i in common] for v in rows}}
    for j, name in enumerate(rs.FEATURES):
        res["features"][name] = {k: round(float(np.median([f[j] for f in v])), 2) for k, v in sides.items()}
    res["snr_median_db"] = {"source_real": round(float(np.median([pool[i]["snr"] for i in common])), 1),
                            **{v: round(float(np.median([rows[v][i]["snr"] for i in common])), 1) for v in rows}}
    return res


# ---------------------------------------------------------------------------------------------- commands
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("pool", "coded", "score", "paired"))
    ap.add_argument("names", nargs="*", default=[])
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    out = out_dir(args.quick)
    cfg = default_config()
    rs.S["seed"] = SEED
    t_all = time.perf_counter()

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t_all) / 60:.1f} min]", flush=True)

    def refuse(path: Path) -> None:
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten (delete it by hand to redo)")

    if args.command == "pool":
        refuse(out / "pool.pkl")
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        src, _ = halves(len(channel.noise_files(ENCOUNTER)))
        recordings = sorted(src)[:4] if args.quick else sorted(src)
        pool = build_pool(cfg, det, base.pcfg, recordings)
        fd._save({"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "recordings": recordings, "pool": pool}, out / "pool.pkl")
        note(f"pool: {len(pool)} whistles at {POOL_MIN_SNR_DB:g} dB or more from {len(recordings)} source recordings")
        return 0
    if args.command == "coded":
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        lib = fd.library_191(base, FLOORS)
        source = fd._load(out / "pool.pkl")["pool"]
        script = pe._sha256(Path(__file__).resolve())
        record = out / f"record_{script[:8]}.json"
        if not record.exists():
            rec = pe.frozen_record(cfg, base)
            rec.update(seed=SEED, script_sha256=script)
            record.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        for v in args.names:
            if v not in VERSIONS:
                raise SystemExit(f"unknown version {v!r}")
            refuse(out / f"rows_{v}.pkl")
            c = json.loads(json.dumps(cfg))
            c["realism"]["wobble_scale"] = 0.0                       # real contours carry their own wobble
            tx = PoolSender(c, base, lib, source, v)
            rows, messages = coded_rows(v, tx, det, c)
            fd._save({"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "version": v, "script_sha256": script,
                      "messages": messages, "pool_used": tx.cursor, "rows": rows}, out / f"rows_{v}.pkl")
            note(f"{v}: {len(rows)} data whistles picked up from {messages} messages ({tx.cursor} of {len(source)} pool whistles played)")
        return 0
    if args.command == "paired":
        refuse(out / "paired.json")
        res = paired(out)
        (out / "paired.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        for name in ("duration", "span", "contour roughness", "curve fit error", "loudness depth", "loudness roughness", "2nd harmonic"):
            note(f"{name}: {res['features'][name]}")
        return 0
    ref, src_real = reference_rows(args.quick)
    script = pe._sha256(Path(__file__).resolve())
    for name in args.names:
        path = out / f"score_{name}.json"
        refuse(path)
        if name == "source_real":
            other = [{**r, "group": "src-" + r["group"]} for r in src_real]
        elif name == "real_191":
            other = [{**r, "group": "o-" + r["group"]} for r in fd._load(FLOORS / "rows_real_191.pkl")["rows"]]
        else:
            other = fd._load(out / f"rows_{name}.pkl")["rows"]
        res = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "side": name, "script_sha256": script,
               "reference": len(ref), "other": len(other),
               "feat": fd.score_kind(ref, other, "feat", fine=True),
               "whistle": fd.score_kind(ref, other, "whistle", fine=True),
               "shape": fd.score_kind(ref, other, "feat", fine=True, cols=fd.SHAPE_COLS)}
        path.write_text(json.dumps(res, indent=1), encoding="utf-8")
        note(f"{name}: {len(other)} against {len(ref)} reference | " + " | ".join(
            f"{k} {res[k]['auc']:.3f} +/- {res[k]['spread']:.3f} (n {res[k]['test_whistles']})" for k in ("feat", "whistle", "shape")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
