"""In-air test kit with known keys (PLAN.md section 8.7, "Added 2026-12-04 (in-air test kit)"; after WC-R16, before WC-R5).

A kit is a folder of message WAVs to play through a loudspeaker, with their texts and keys kept beside them, so every recording
made of them can be decoded and diagnosed again later. The informal try of 2026-12-03 could not be: its key was not kept.

    python whistlecode/experiments/inair_kit.py build [--kit dev1]
        41 messages from development seed SEED, laid out as the in-air test A (m01-m20 at 2 m, m21-m30 at 1 m, m31-m40 at 4 m)
        plus m00 to set the volume. Writes whistlecode/outputs/inair_kit/<kit>/: play/*.wav (48 kHz 16-bit mono, one gain for
        the whole kit), kit.json (texts, keys, nonces, file hashes: the answer key), RUN_SHEET.md (files and keys, no texts)
        and record.json (the sender, model and code it was built with). Every file is read back from disk and decoded as the
        page decodes before the kit is called ready.

    python whistlecode/experiments/inair_kit.py score [RECORDING_OR_FOLDER ...] [--web] [--kit dev1] [--label NAME]
        match each recording to the kit file played in it (by its spectrogram, which also gives where the file starts and the
        clock drift between the two devices), decode it with that file's key as the page does, and with a wrong key. --web first
        copies the page's microphone recordings made since the kit was built into <kit>/recordings/ (the page keeps only its
        newest 60 jobs) and scores everything there. Writes <kit>/scores/score_<time>[_<label>].json; never overwrites.

    python whistlecode/experiments/inair_kit.py simulate [--kit dev1]
        the software dry run: SIM_IDS through EXP-036's simulated speaker and room, a fast clock, room noise and the page's own
        16-bit copy, into <kit>/sim/ (with truth.json); then `score <kit>/sim` reads them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import fft as sfft
from scipy import signal

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import paper_eval as pe  # noqa: E402
from wcode import channel, receiver  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

SEED = 20261204                     # [DECISION] development only; never campaign v2's 20261205 (PLAN.md 8.7)
CAMPAIGN_V2_SEED = 20261205
KIT = "dev1"
BLOCKS = (("level", 1), ("2 m", 20), ("1 m", 10), ("4 m", 10))   # [PLAN] 8.7 test A: 20 at 2 m, 10 each at 1 m and 4 m;
                                                                  # [DECISION] one more first, to set the volume
KEY_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"                     # [DECISION] typeable: no i, l, o, 0 or 1
OUT = PROJECT_ROOT / "whistlecode" / "outputs" / "inair_kit"
WEB = PROJECT_ROOT / "whistlecode" / "outputs" / "web"
CALIBRATION = PROJECT_ROOT / "whistlecode" / "outputs" / "inair_dev" / "calibration.json"   # EXP-036's speaker and room
PAGE_SOURCE = "microphone.wav"      # the name the page's Record button gives its upload (web/message.js)

# matching a recording to the kit file played in it [DECISION]
MATCH_FS = 48000
NPERSEG = 1024                      # 21 ms
HOP = 240                           # 5 ms
BAND_HZ = (2000.0, 16000.0)         # the whistles and their pitch pool
POOL = 6                            # STFT bins per band: 281 Hz
FLOOR_DB, CAP_DB = 6.0, 24.0        # a feature is the excess over its band's median, less FLOOR_DB, at most CAP_DB
MIN_MATCH = 0.3                     # identified: normalised correlation at least this ...
MIN_MARGIN = 1.5                    # ... and this many times the next kit file's; files within it are all candidates, and
                                    # decoding with their keys, best first, decides (two messages can share real stretches)
MAX_CANDIDATES = 3
EDGE_S = 12.0                       # the first and last stretches of whistles, matched again for the start and the drift
EDGE_SEARCH_S = 0.3                 # around the whole-file match

# the software dry run [DECISION]
SIM_IDS = ("m00", "m01", "m02", "m03", "m04", "m05", "m21", "m22", "m23", "m31", "m32", "m33")
SIM_DB = {"level": 56.0, "2 m": 56.0, "1 m": 62.0, "4 m": 50.0}  # the 3 Dec recording measured 56.5 dB; 6 dB per doubling
SIM_DRIFT_PPM = 120.0               # the recording device's clock runs this fast
SIM_LEAD_S, SIM_TAIL_S = (0.5, 2.5), (1.0, 3.0)


# ---------------------------------------------------------------------------------------------- the messages
def messages() -> list[dict]:
    """The kit's messages: texts as the sweep set's (8-32 characters), short typeable keys, nonces; all from SEED."""
    rng = np.random.default_rng([SEED, 1])
    out = []
    for role, count in BLOCKS:
        for _ in range(count):
            n = len(out)
            text = pe.sentence(int(rng.integers(pe.SWEEP_CHARS[0], pe.SWEEP_CHARS[1] + 1)), rng)
            key = f"air{n:02d}-" + "".join(rng.choice(list(KEY_CHARS), 4))
            out.append({"id": f"m{n:02d}", "role": role, "text": text, "key": key, "nonce": int(rng.integers(256))})
    return out


def file_name(m: dict) -> str:
    return f"{m['id']}_{m['role'].replace(' ', '')}.wav"


def to_rate(x: np.ndarray, fs: float, target: int) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if int(round(fs)) == target:
        return x
    r = Fraction(target, int(round(fs))).limit_denominator(1000)
    return signal.resample_poly(x, r.numerator, r.denominator)


def read_mono(path: Path) -> tuple[np.ndarray, int]:
    x, fs = sf.read(str(path), dtype="float32", always_2d=True)
    return x[:, 0], int(fs)


def _stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(p)


# ---------------------------------------------------------------------------------------------- build
def build(cfg: dict, kit_dir: Path, msgs: list[dict] | None = None, tx=None, rx=None, log=print) -> dict:
    """Write the kit. Two passes over the messages (a send is deterministic from text, key and nonce once the numerics are
    fixed): the first finds the one gain that puts the loudest file at the page's play peak, the second sends again, checks the
    audio is bit for bit the first pass's, writes each file and decodes it back from disk."""
    from wcode import sender

    if kit_dir.exists():
        raise SystemExit(f"{kit_dir} exists; a kit is never rebuilt in place (its recordings were made of its files)")
    msgs = messages() if msgs is None else msgs
    tx = tx or sender.Sender(cfg)
    rx = rx or receiver.Receiver(cfg, rhythm_bank=tx.bank)
    _ = rx.detector  # building it sets the process's numerics (TF32 off, ridgenet.set_deterministic); the sender's VAE gives
                     # slightly different shapes before and after (BUG-23), so every send here comes after it
    fs = int(cfg["web"]["play_fs_hz"])
    peaks, sums = [], []
    for m in msgs:
        s = tx.send(m["text"], m["key"], int(m["nonce"]))
        peaks.append(float(np.abs(to_rate(s.audio, s.fs, fs)).max()))
        sums.append(hashlib.sha256(s.audio.tobytes()).hexdigest())
    gain = float(cfg["web"]["play_peak"]) / max(peaks)
    play = kit_dir / "play"
    play.mkdir(parents=True)
    tail_s = float(cfg["transmit"]["tail_s"])
    rows = []
    for m, first in zip(msgs, sums):
        s = tx.send(m["text"], m["key"], int(m["nonce"]))
        if hashlib.sha256(s.audio.tobytes()).hexdigest() != first:
            raise RuntimeError(f"{m['id']}: the second send differs from the first; sends are not reproducible")
        y = to_rate(s.audio, s.fs, fs)
        path = play / file_name(m)
        sf.write(str(path), (gain * y).astype(np.float32), fs, subtype="PCM_16")
        back, bfs = read_mono(path)
        got, _ = rx.listen(back, bfs, m["key"])
        wrong, _ = rx.listen(back, bfs, m["key"] + pe.WRONG_KEY_SUFFIX)
        check = {"exact": bool(got.ok and got.text == m["text"]), "stage": got.stage, "wrong_key_accepted": bool(wrong.ok)}
        rows.append({**m, "file": f"play/{path.name}", "sha256": pe._sha256(path), "duration_s": round(len(back) / bfs, 3),
                     "lead_in_s": s.lead_in_s, "tail_s": tail_s, "length": s.frame.length, "n_data_whistles": len(s.data),
                     "n_cover_whistles": s.n_cover, "check": check})
        log(f"{m['id']} ({m['role']}): {len(back) / bfs:.0f} s, {len(s.data)} data whistles; from disk "
            f"{'exact' if check['exact'] else 'FAILED at ' + got.stage}, wrong key {'ACCEPTED' if check['wrong_key_accepted'] else 'reads nothing'}")
    ready = all(r["check"]["exact"] and not r["check"]["wrong_key_accepted"] for r in rows)
    import torch

    kit = {"kit": kit_dir.name, "created_utc": _stamp(), "seed": SEED, "fs": fs, "subtype": "PCM_16", "gain": gain,
           "numerics": {"tf32_conv": bool(torch.backends.cudnn.allow_tf32), "tf32_matmul": bool(torch.backends.cuda.matmul.allow_tf32)},
           "ready": ready, "blocks": [{"role": r, "messages": n} for r, n in BLOCKS],
           "note": "The answer key: texts and keys of development messages, for decoding recordings of these files again. "
                   "Not campaign v2's messages.", "messages": rows}
    (kit_dir / "kit.json").write_text(json.dumps(kit, indent=1), encoding="utf-8")
    rec = pe.frozen_record(cfg, tx)
    rec.update(seed=SEED, script_sha256=pe._sha256(Path(__file__).resolve()))
    (kit_dir / "record.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    (kit_dir / "RUN_SHEET.md").write_text(run_sheet(kit, rec), encoding="utf-8")
    return kit


def _mins(s: float) -> str:
    return f"{int(s // 60)}:{int(round(s % 60)):02d}"


def run_sheet(kit: dict, rec: dict) -> str:
    rows = kit["messages"]
    total = sum(r["duration_s"] for r in rows)
    by = {role: sum(r["duration_s"] for r in rows if r["role"] == role) for role, _ in BLOCKS}
    name = kit["kit"]
    lines = [
        f"# In-air test kit {name}: run sheet",
        "",
        f"Built {kit['created_utc']} from development seed {kit['seed']} with the deployed sender (codebook "
        f"`{rec['codebook_sha256'][:12]}`, commit `{rec['git_commit'][:7]}`). Ready check: "
        f"{'every file decodes exactly from disk, and a wrong key reads nothing' if kit['ready'] else '**FAILED** (see kit.json); do not use this kit'}.",
        "",
        "This is a rehearsal of the in-air test (WhistleCode PLAN.md 8.7, test A), not the test itself: the formal test plays the "
        "first 20 messages of campaign v2's sweep set. The texts are in `kit.json`; this sheet holds only files and keys.",
        "",
        f"Playing time: {_mins(total)} in all; 2 m block {_mins(by['2 m'])}, 1 m block {_mins(by['1 m'])}, 4 m block "
        f"{_mins(by['4 m'])}. The 2 m block is the one to do first; 1 m and 4 m are optional in a rehearsal.",
        "",
        "## Set up",
        "",
        "1. **Recorder:** the laptop with the project page. If the page has not been restarted since 3 Dec, restart it first "
        "(YOU-18), so Decode reads loud recordings. Open it on this laptop: the Docker page (`http://127.0.0.1:8000`) and a "
        "local `whistlecode serve` both keep their recordings in `whistlecode/outputs/web/`, where the scoring finds them.",
        "2. **Player:** another laptop (as the formal test), or a phone for a rehearsal. Copy the `play/` folder to it. Play the "
        "files with an ordinary player; no sound effects, no equaliser, no shuffle.",
        "3. **Room:** quiet, with soft surfaces if you can (curtains, a sofa). Speaker and microphone face each other, at the "
        "block's distance, measured from the speaker to the microphone.",
        f"4. **Volume, once:** play `{file_name(rows[0])}` at a comfortable listening level, record and decode it like a "
        "message (step 5). Then do not touch the volume again for the whole session. If the page warns \"too loud: it "
        "clipped\", turn it down one step and play the level file again.",
        "5. **Each message:** on the page, Decode: type the key first; press Record; start the file on the player; wait until it "
        "has finished and 2 s more; press Stop. The page reads it at once. Write what it shows in the last column (the text it "
        "read, or the stage it failed at). Pressing \"Try a wrong key\" afterwards is fine: a recording is scored once.",
        "6. **After the session,** on this laptop, from the repository root (the page keeps only its newest 60 jobs, so do it "
        "the same day):",
        "",
        "   ```",
        f"   python whistlecode/experiments/inair_kit.py score --web --kit {name}",
        "   ```",
        "",
        "   It copies the recordings into the kit and reports each one: which file it heard, exact or not, where it failed, "
        "how loud, the clock drift. Recordings made some other way go in by path: `score <folder or files> --kit "
        f"{name}`.",
        "",
        "## Messages",
        "",
        "| Trial | Distance | File | Length | Key | Page result |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        dist = "any (sets the volume)" if r["role"] == "level" else r["role"]
        lines.append(f"| {r['id']} | {dist} | `{Path(r['file']).name}` | {_mins(r['duration_s'])} | `{r['key']}` | |")
    lines += ["", "Lengths include 0.5 s of silence at each end. The page takes recordings of up to 300 s.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- matching a recording to a file
def features(x: np.ndarray, fs: float, cfg: dict | None = None) -> np.ndarray:
    """Whistle energy over time: per 281 Hz band of 2-16 kHz and 5 ms frame, the level over the band's median (its steady
    noise), less FLOOR_DB, clipped to 0-CAP_DB. A file with digital silence gets the receiver's faint floor first."""
    y = channel.quiet_floor(to_rate(x, fs, MATCH_FS).astype(np.float32), MATCH_FS, cfg)
    if len(y) < NPERSEG:
        y = np.pad(y, (0, NPERSEG - len(y)))
    w = signal.get_window("hann", NPERSEG).astype(np.float32)
    freq = np.fft.rfftfreq(NPERSEG, 1 / MATCH_FS)
    sel = np.flatnonzero((freq >= BAND_HZ[0]) & (freq < BAND_HZ[1]))
    nb = len(sel) // POOL
    sel = sel[:nb * POOL]
    n = 1 + (len(y) - NPERSEG) // HOP
    out = np.empty((nb, n), dtype=np.float64)
    for a in range(0, n, 4096):
        idx = (a + np.arange(min(4096, n - a)))[:, None] * HOP + np.arange(NPERSEG)[None, :]
        p = np.abs(np.fft.rfft(y[idx] * w, axis=1))[:, sel].astype(np.float64) ** 2
        out[:, a:a + len(idx)] = p.reshape(len(idx), nb, POOL).mean(axis=2).T
    db = 10 * np.log10(out + 1e-30)
    db -= np.median(db, axis=1, keepdims=True)
    return np.clip(db - FLOOR_DB, 0.0, CAP_DB).astype(np.float32)


def _active(K: np.ndarray) -> tuple[int, int]:
    """The first and last frames where the file sounds (at least half a loud band's worth)."""
    on = np.flatnonzero(K.sum(axis=0) >= CAP_DB / 2)
    return (int(on[0]), int(on[-1])) if len(on) else (0, K.shape[1] - 1)


def _peak(score: np.ndarray, i: int) -> float:
    """Sub-frame position of a maximum (a parabola through it and its neighbours)."""
    if 0 < i < len(score) - 1:
        a, b, c = score[i - 1], score[i], score[i + 1]
        d = a - 2 * b + c
        if d < 0:
            return i + float(np.clip(0.5 * (a - c) / d, -0.5, 0.5))
    return float(i)


def _local(R: np.ndarray, K: np.ndarray, a0: int, w: int, lag0: float, search: int) -> float | None:
    """The lag (frames) of K's frames a0..a0+w-1 in R, searched within +-search of lag0; None when R does not hold them."""
    Kw = K[:, a0:a0 + w].astype(np.float64)
    nk = float(np.sqrt((Kw ** 2).sum()))
    lags = np.arange(int(round(lag0)) - search, int(round(lag0)) + search + 1)
    score = np.full(len(lags), -1.0)
    for i, lag in enumerate(lags):
        s = a0 + lag
        if s < 0 or s + w > R.shape[1]:
            continue
        seg = R[:, s:s + w].astype(np.float64)
        den = nk * float(np.sqrt((seg ** 2).sum()))
        score[i] = float((seg * Kw).sum()) / den if den > 0 else 0.0
    i = int(np.argmax(score))
    if score[i] <= 0:
        return None
    return float(lags[0]) + _peak(score, i)


@dataclass(frozen=True)
class Match:
    id: str | None                  # the kit file heard, or None when none is clearly heard
    score: float                    # its normalised correlation
    best: str                       # the best kit file, identified or not
    runner_up: str | None
    runner_score: float
    start_s: float | None           # where the best file's first sample lies in the recording
    drift_ppm: float | None         # recording clock against the player's: + = the recording runs long (the receiver's
                                    # time_scale s hears a moment t at t / s, so it reports 1 / s - 1 in the same sense)
    whole: bool | None              # the recording holds the best file from its first sound to its last
    candidates: tuple = ()          # (id, score, start_s, drift_ppm, whole) of each file within MIN_MARGIN of the best, best
                                    # first, when the best reaches MIN_MATCH: one when the match is clear (then id is set)


def _locate(R: np.ndarray, K: np.ndarray, lag: float, seconds: float) -> tuple[float, float | None, bool]:
    """(start_s, drift_ppm, whole) of file features K in recording features R around the whole-file lag (frames)."""
    first, last = _active(K)
    w = min(int(round(EDGE_S * MATCH_FS / HOP)), last - first + 1)
    search = int(round(EDGE_SEARCH_S * MATCH_FS / HOP))
    ls = _local(R, K, first, w, lag, search)
    le = _local(R, K, last - w + 1, w, lag, search)
    frame = HOP / MATCH_FS
    drift = None
    if ls is not None and le is not None and last - w + 1 > first:
        rate = (le - ls) / ((last - w + 1) - first)                            # recording frames per file frame, less 1
        drift = 1e6 * rate
        start = (ls - rate * (first + w / 2)) * frame                          # the start window's lag, carried back to file time 0
    else:
        start = (ls if ls is not None else lag) * frame
    stretch = 1 + (drift or 0.0) * 1e-6
    whole = bool(start + first * frame * stretch >= -0.02 and start + (last * HOP + NPERSEG) / MATCH_FS * stretch <= seconds + 0.02)
    return start, drift, whole


class Matcher:
    """Normalised cross-correlation of a recording's features with every kit file's, over every lag where they overlap."""

    def __init__(self, kit: dict[str, np.ndarray]):
        self.kit = kit
        self.norm = {k: float(np.sqrt((v.astype(np.float64) ** 2).sum())) for k, v in kit.items()}
        self.n_max = max(v.shape[1] for v in kit.values())

    def curve(self, R: np.ndarray, FR: np.ndarray, e: np.ndarray, n: int, k: str) -> tuple[np.ndarray, np.ndarray]:
        K = self.kit[k].astype(np.float64)
        nR, nK = R.shape[1], K.shape[1]
        c = np.fft.irfft((FR * np.conj(np.fft.rfft(K, n, axis=1))).sum(axis=0), n)
        lags = np.arange(-(nK - 1), nR)
        den = self.norm[k] * np.sqrt(np.maximum(e[np.clip(lags + nK, 0, nR)] - e[np.clip(lags, 0, nR)], 0.0))
        return lags, np.where(den > 0, c[lags % n] / np.where(den > 0, den, 1.0), 0.0)

    def match(self, x: np.ndarray, fs: float, cfg: dict | None = None) -> Match:
        R = features(x, fs, cfg).astype(np.float64)
        nR = R.shape[1]
        n = sfft.next_fast_len(nR + self.n_max)
        FR = np.fft.rfft(R, n, axis=1)
        e = np.concatenate([[0.0], np.cumsum((R ** 2).sum(axis=0))])
        best = {}
        for k in self.kit:
            lags, score = self.curve(R, FR, e, n, k)
            i = int(np.argmax(score))
            best[k] = (float(score[i]), float(lags[0]) + _peak(score, i))
        order = sorted(best, key=lambda k: -best[k][0])
        top, second = order[0], (order[1] if len(order) > 1 else None)
        s1, s2 = best[top][0], (best[second][0] if second else 0.0)
        near = [k for k in order[:MAX_CANDIDATES] if best[k][0] * MIN_MARGIN >= s1] if s1 >= MIN_MATCH else []
        cands = tuple((k, best[k][0], *_locate(R, self.kit[k], best[k][1], len(x) / fs)) for k in near)
        start, drift, whole = cands[0][2:] if cands else (None, None, None)
        return Match(top if len(cands) == 1 else None, s1, top, second, s2, start, drift, whole, cands)


def kit_matcher(kit_dir: Path, kit: dict, cfg: dict) -> Matcher:
    feats = {}
    for m in kit["messages"]:
        x, fs = read_mono(kit_dir / m["file"])
        feats[m["id"]] = features(x, fs, cfg)
    return Matcher(feats)


# ---------------------------------------------------------------------------------------------- recordings
_JOB = re.compile(r"^wc_(\d{8}T\d{6}Z)_[0-9a-f]+$")


def job_time(name: str) -> dt.datetime | None:
    m = _JOB.match(name)
    return dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc) if m else None


def collect_web(kit_dir: Path, since_utc: str, web: Path = WEB) -> list[Path]:
    """Copy the page's microphone recordings made since the kit was built into <kit>/recordings/ (with the page's own result,
    which holds no text), once each: a recording read again with another key ("Try a wrong key") is the same audio and is
    skipped. Returns every recording the kit holds."""
    dest = kit_dir / "recordings"
    dest.mkdir(exist_ok=True)
    since = dt.datetime.strptime(since_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    have = {pe._sha256(p) for p in dest.glob("*.wav")}
    for job in sorted(web.glob("wc_*")) if web.exists() else []:
        t = job_time(job.name)
        res, rec = job / "result.json", job / "recording_play.wav"
        if t is None or t < since or not res.exists() or not rec.exists():
            continue
        r = json.loads(res.read_text(encoding="utf-8"))
        if r.get("kind") != "decode" or r.get("source") != PAGE_SOURCE:
            continue
        h = pe._sha256(rec)
        if h in have:
            continue
        have.add(h)
        shutil.copy2(rec, dest / f"{job.name}.wav")
        page = {k: r.get(k) for k in ("ok", "stage", "detail", "n_tracks", "offset_s", "duration_s", "fs", "nonce", "length")}
        (dest / f"{job.name}.page.json").write_text(json.dumps({"job": job.name, **page}, indent=1), encoding="utf-8")
    return sorted(dest.glob("*.wav"))


def expand(paths: list[str]) -> list[Path]:
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix.lower() in (".wav", ".flac", ".ogg"))
        elif p.exists():
            out.append(p)
        else:
            raise SystemExit(f"{p} does not exist")
    return out


def _readout(part) -> dict | None:
    if part is None:
        return None
    n = len(part.symbols)
    return {"whistles": n, "read": n - part.n_missed - part.n_doubtful, "missed": part.n_missed, "doubtful": part.n_doubtful}


def score_one(path: Path, kit: dict, matcher: Matcher, rx: receiver.Receiver, cfg: dict) -> dict:
    by_id = {m["id"]: m for m in kit["messages"]}
    x, fs = read_mono(path)
    mt = matcher.match(x, fs, cfg)
    named = re.match(r"^(m\d{2})(?:\D|$)", path.stem)
    row = {"recording": _rel(path), "duration_s": round(len(x) / fs, 3), "fs": fs,
           "loudness_db": round(channel.loudness_db(channel.quiet_floor(x, fs, cfg), fs, cfg), 1),
           "match": {"id": mt.id, "score": round(mt.score, 3), "best": mt.best, "runner_up": mt.runner_up,
                     "runner_score": round(mt.runner_score, 3), "candidates": [[c[0], round(c[1], 3)] for c in mt.candidates]},
           "named_id": named.group(1) if named else None}
    page = path.with_suffix(".page.json")
    if page.exists():
        row["page"] = json.loads(page.read_text(encoding="utf-8"))
    if not mt.candidates:
        row["match"].update(start_s=None, drift_ppm=None, whole=None, by="not identified")
        row.update(id=None, role=None, exact=False, wrong_text=False, wrong_key_accepted=False, stage="not identified")
        return row
    tried = []
    for c in mt.candidates:                     # one unless kit files share stretches of sound; then the one that decodes
        got, tracks = rx.listen(x, fs, by_id[c[0]]["key"])
        tried.append((c, got, tracks))
        if got.ok:
            break
    c, got, tracks = next((t for t in tried if t[1].ok), tried[0])
    m = by_id[c[0]]
    _, _, start, drift, whole = c
    row["match"].update(start_s=None if start is None else round(start, 4), drift_ppm=None if drift is None else round(drift, 1),
                        whole=whole, by="spectrogram" if len(mt.candidates) == 1 else ("decoding" if got.ok else "best of several"))
    wrong, _ = rx.listen(x, fs, m["key"] + pe.WRONG_KEY_SUFFIX)
    truth = None if start is None else start + m["lead_in_s"] * (1 + (drift or 0.0) * 1e-6)
    row.update(id=m["id"], role=m["role"], exact=bool(got.ok and got.text == m["text"]),
               wrong_text=bool(got.ok and got.text != m["text"]), wrong_key_accepted=bool(wrong.ok),
               stage=got.stage, detail=got.detail, levelled=bool(got.levelled), n_tracks=len(tracks),
               frame_start_s=None if got.offset_s is None else round(got.offset_s, 4),
               frame_error_ms=None if got.offset_s is None or truth is None else round(1000 * (got.offset_s - truth), 1),
               receiver_drift_ppm=round(1e6 * (1 / got.time_scale - 1), 1), header=_readout(got.header), payload=_readout(got.body),
               repaired={"wrong": got.n_repaired_wrong, "lost": got.n_repaired_lost})
    return row


def summarise(rows: list[dict], kit: dict) -> dict:
    out = {"recordings": len(rows), "not_identified": sum(r["id"] is None for r in rows),
           "name_mismatch": [r["recording"] for r in rows if r["named_id"] and r["id"] and r["named_id"] != r["id"]]}
    ids = [r["id"] for r in rows if r["id"]]
    for role, _ in BLOCKS:
        mine = [r for r in rows if r["role"] == role]
        kit_ids = [m["id"] for m in kit["messages"] if m["role"] == role]
        stages: dict = {}
        for r in mine:
            if not r["exact"]:
                stages[r["stage"]] = stages.get(r["stage"], 0) + 1
        out[role] = {"recordings": len(mine), "exact": sum(r["exact"] for r in mine), "wrong_text": sum(r["wrong_text"] for r in mine),
                     "wrong_key_accepted": sum(r["wrong_key_accepted"] for r in mine), "failed_at": stages,
                     "levelled": sum(bool(r.get("levelled")) for r in mine), "not_whole": sum(r["match"]["whole"] is False for r in mine),
                     "missing": [i for i in kit_ids if i not in ids], "repeated": sorted({i for i in kit_ids if ids.count(i) > 1})}
    two = out["2 m"]
    out["mark_A_for_comparison"] = {"rule": ">= 18 of 20 exact at 2 m, and no wrong text (formal test: campaign v2's messages)",
                                    "complete": two["recordings"] == 20 and not two["missing"] and not two["repeated"],
                                    "met": two["exact"] >= 18 and two["wrong_text"] == 0 and two["recordings"] == 20}
    return out


def _line(r: dict) -> str:
    name = Path(r["recording"]).name
    mt = r["match"]
    if r["id"] is None:
        return f"{name}: not identified (best {mt['best']} {mt['score']:.2f}, next {mt['runner_score']:.2f})"
    parts = [f"{r['id']} ({r['role']})", "EXACT" if r["exact"] else ("WRONG TEXT" if r["wrong_text"] else f"failed at {r['stage']}")]
    for nm in ("header", "payload"):
        p = r.get(nm)
        if p:
            parts.append(f"{nm} {p['read']}/{p['whistles']}" + (f" ({p['missed']} missed, {p['doubtful']} doubtful)" if p["read"] < p["whistles"] else ""))
    parts.append(f"{r['loudness_db']:.0f} dB" + (", levelled" if r.get("levelled") else ""))
    if r.get("frame_error_ms") is not None:
        parts.append(f"start {r['frame_error_ms']:+.1f} ms")
    if mt["drift_ppm"] is not None:
        parts.append(f"drift {mt['drift_ppm']:+.0f} ppm (receiver {r['receiver_drift_ppm']:+.0f})")
    if mt["whole"] is False:
        parts.append("NOT WHOLE: the recording misses part of the file")
    if r["wrong_key_accepted"]:
        parts.append("WRONG KEY ACCEPTED")
    if r.get("page"):
        parts.append(f"page said {'ok' if r['page'].get('ok') else r['page'].get('stage')}")
    alt = "" if mt["by"] == "spectrogram" else f", {mt['by']} among {[c[0] for c in mt['candidates']]}"
    return f"{name}: " + ", ".join(parts) + f" [match {mt['score']:.2f}{alt}]"


def score(cfg: dict, kit_dir: Path, paths: list[Path], label: str | None = None, log=print) -> dict:
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    if not paths:
        raise SystemExit("no recordings to score (give files or folders, or --web)")
    matcher = kit_matcher(kit_dir, kit, cfg)
    rx = receiver.Receiver(cfg)
    rows = []
    for p in paths:
        rows.append(score_one(p, kit, matcher, rx, cfg))
        log(_line(rows[-1]))
    summary = summarise(rows, kit)
    out = kit_dir / "scores"
    out.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = out / f"score_{stamp}{'_' + re.sub(r'[^A-Za-z0-9_-]', '', label) if label else ''}.json"
    if path.exists():
        raise SystemExit(f"{path} exists; scores are never overwritten")
    rec = {"created_utc": _stamp(), "kit": kit["kit"], "kit_created_utc": kit["created_utc"],
           "script_sha256": pe._sha256(Path(__file__).resolve()), "config_toml_sha256": pe._sha256(WC / "config.toml"),
           "receiver_sha256": pe._sha256(WC / "wcode" / "receiver.py"), "summary": summary, "recordings": rows}
    path.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    for role, _ in BLOCKS:
        s = summary[role]
        if s["recordings"]:
            log(f"{role}: {s['exact']} of {s['recordings']} exact; wrong text {s['wrong_text']}, wrong key accepted "
                f"{s['wrong_key_accepted']}; failed at {s['failed_at'] or '-'}; levelled {s['levelled']}; not whole {s['not_whole']}"
                + (f"; repeated {s['repeated']}" if s["repeated"] else ""))
    if summary["not_identified"]:
        log(f"not identified: {summary['not_identified']}")
    if summary["name_mismatch"]:
        log(f"heard a different file than the name says: {summary['name_mismatch']}")
    log(f"written: {_rel(path)}")
    return rec


# ---------------------------------------------------------------------------------------------- the software dry run
def simulate(cfg: dict, kit_dir: Path, ids=SIM_IDS, log=print) -> list[dict]:
    """Kit files as a recording of them might come back: EXP-036's speaker (overtones) and room (echo tail) at 96 kHz on the
    sender's own level, a recording clock SIM_DRIFT_PPM fast, lead and tail, white room noise with the loud whistles SIM_DB
    over it, then the page's 16-bit 48 kHz copy (web.play_copy)."""
    import inair_dev

    from wcode import web

    out = kit_dir / "sim"
    if out.exists():
        raise SystemExit(f"{out} exists; delete it by hand to redo")
    if not CALIBRATION.exists():
        raise SystemExit(f"{_rel(CALIBRATION)} is missing: run `inair_dev.py calibrate` (EXP-036) first")
    cal = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    out.mkdir()
    rate = Fraction(1.0 + SIM_DRIFT_PPM * 1e-6).limit_denominator(int(cfg["sea"]["doppler_max_denominator"]))
    truth = []
    for i, m in enumerate(kit["messages"]):
        if m["id"] not in ids:
            continue
        y, fs = read_mono(kit_dir / m["file"])
        x = signal.resample_poly(y.astype(np.float64) / kit["gain"], 2, 1)                    # 96 kHz: the overtones do not fold
        z = inair_dev.in_room(x, 2 * fs, cal["a2"], cal["a3"], cal["tail_gain"], i).astype(np.float64)
        z = signal.resample_poly(z, 1, 2)                                                    # the microphone's 48 kHz
        z = signal.resample_poly(z, rate.numerator, rate.denominator, window=("kaiser", float(cfg["sea"]["doppler_kaiser_beta"])))
        rng = np.random.default_rng([SEED, 4, i])
        lead, tail = float(rng.uniform(*SIM_LEAD_S)), float(rng.uniform(*SIM_TAIL_S))
        z = np.concatenate([np.zeros(int(round(lead * fs))), z, np.zeros(int(round(tail * fs)))])
        sigma = inair_dev.floor_sigma(z, fs, SIM_DB[m["role"]], cfg)
        z = z + sigma * rng.standard_normal(len(z))
        web.play_copy(z, fs, out / f"{m['id']}.wav", cfg)
        truth.append({"id": m["id"], "role": m["role"], "start_s": round(int(round(lead * fs)) / fs, 6), "drift_ppm": float(rate - 1) * 1e6,
                      "snr_db": SIM_DB[m["role"]], "file": f"sim/{m['id']}.wav"})
        log(f"{m['id']} ({m['role']}): {len(z) / fs:.0f} s, starts at {lead:.3f} s, {SIM_DB[m['role']]:g} dB")
    (out / "truth.json").write_text(json.dumps({"created_utc": _stamp(), "seed": SEED, "calibration": cal, "rows": truth}, indent=1),
                                    encoding="utf-8")
    return truth


# ---------------------------------------------------------------------------------------------- command line
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("build", "score", "simulate"))
    ap.add_argument("recordings", nargs="*", help="score: recordings, or folders of them")
    ap.add_argument("--kit", default=KIT, help=f"the kit's folder name under {_rel(OUT)} (default {KIT})")
    ap.add_argument("--web", action="store_true", help="score: also collect the page's microphone recordings since the kit was built")
    ap.add_argument("--label", default=None, help="score: a word added to the score file's name")
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    cfg = default_config()
    kit_dir = OUT / args.kit
    t0 = time.perf_counter()

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t0) / 60:.1f} min]", flush=True)

    if args.command == "build":
        kit = build(cfg, kit_dir, log=note)
        note(f"kit {'READY' if kit['ready'] else 'NOT READY'}: {_rel(kit_dir)} ({len(kit['messages'])} files, gain {kit['gain']:.3f})")
        return 0 if kit["ready"] else 1
    if not (kit_dir / "kit.json").exists():
        raise SystemExit(f"no kit at {_rel(kit_dir)}; build it first")
    if args.command == "simulate":
        simulate(cfg, kit_dir, log=note)
        note(f"now: python whistlecode/experiments/inair_kit.py score {_rel(kit_dir / 'sim')} --kit {args.kit} --label sim")
        return 0
    paths = expand(args.recordings)
    if args.web:
        kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
        paths += [p for p in collect_web(kit_dir, kit["created_utc"]) if p not in paths]
    score(cfg, kit_dir, paths, args.label, log=note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
