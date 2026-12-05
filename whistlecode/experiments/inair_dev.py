"""WC-R16 (PLAN.md section 8.7, "Added 2026-12-03 (WC-R16 ...)"): can the receiver read messages played through a loudspeaker in
a room?

A simulated phone speaker and room, matched to the owner's in-air recording of 2026-12-03:

- speaker: y = x + a2 x^2 + a3 x^3 on the sent file, a2 and a3 set (`calibrate`) so the data whistles' median 2nd and 3rd
  harmonics sit at TARGET_H2_DB and TARGET_H3_DB under the fundamental, as in that recording;
- room: the direct sound plus an exponentially decaying noise tail of reverberation time RT60_S, scaled (`calibrate`) so the
  whistle's band 30-150 ms after a data whistle ends sits TARGET_TAIL_DB under the whistle;
- then encounter-214 noise at SNR_DB.

50 messages (8-32 characters, development seed SEED) go through the channel without and with the speaker and room; the tracks are
saved, then decoded by the receiver variants. The adoption check decodes campaign v1's saved encounter-214 sweep tracks at 5, 10,
15 and 20 dB with each variant.

    python whistlecode/experiments/inair_dev.py calibrate
    python whistlecode/experiments/inair_dev.py run
    python whistlecode/experiments/inair_dev.py score
    python whistlecode/experiments/inair_dev.py adopt
    python whistlecode/experiments/inair_dev.py loud        # EXP-037: whistles far louder than the noise, and faint noise added back
    python whistlecode/experiments/inair_dev.py level-check # EXP-038: the receiver rule for [receiver] level_loud on the 214 sweep
    python whistlecode/experiments/inair_dev.py listen-check # EXP-038: Receiver.listen end to end on loud and ordinary recordings
    python whistlecode/experiments/inair_dev.py factors     # EXP-040: which part of the speaker and room breaks messages at in-air loudness
    python whistlecode/experiments/inair_dev.py factors-level # EXP-040 addendum: the same recordings levelled to 40, 30 and 25 dB
    python whistlecode/experiments/inair_dev.py level-rule  # EXP-041: the receiver rule for levelling to 30 dB on the 214 sweep

Results: whistlecode/outputs/inair_dev/ (gitignored): calibration.json, tracks/, trials.json, scores.json, adopt.json, record_*.json,
factors.json, factors_level.json, level_rule_30.json.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import signal

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import paper_eval as pe  # noqa: E402
from wcode import channel, receiver, sender  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

SEED = 20261208                     # [DECISION] WC-R16 development only; no other run uses it
ENCOUNTER = 214                     # [PLAN] 8.7: development noise
SNR_DB = 30.0                       # [DECISION] a near speaker in a quiet room (the recording's whistles were 58 dB over the room)
N_MESSAGES = 50                     # [PLAN] 8.7: the sweep set's size
TARGET_H2_DB, TARGET_H3_DB = -21.8, -39.3   # the in-air recording's medians (WORKLOG 2026-12-03)
TARGET_TAIL_DB = -42.8              # the recording: 58.9 dB during a whistle, 16.1 dB 30-150 ms after its end, over the room's noise
RT60_S = 0.4                        # [DECISION] an ordinary room
VARIANTS = {"base": {}, "overtones": {"drop_overtones": True}, "overtones_tails": {"drop_overtones": True, "drop_echo_tails": True}}
ADOPTION_SNRS = (5.0, 10.0, 15.0, 20.0)
OUT = PROJECT_ROOT / "whistlecode" / "outputs" / "inair_dev"
V1 = PROJECT_ROOT / "whistlecode" / "outputs" / "paper"


# ---------------------------------------------------------------------------------------------- the speaker and the room
def speaker(x: np.ndarray, a2: float, a3: float) -> np.ndarray:
    """A small loudspeaker driven hard: a memoryless polynomial, then the DC it adds removed."""
    y = x + a2 * x ** 2 + a3 * x ** 3
    return y - np.mean(y)


def room_response(fs: int, tail_gain: float, seed: int) -> np.ndarray:
    """The direct sound (1 at time 0) plus a noise tail decaying by 60 dB in RT60_S, starting 5 ms later."""
    rng = np.random.default_rng([SEED, 9, seed])
    n = int(RT60_S * 1.5 * fs)
    t = np.arange(n) / fs
    h = tail_gain * rng.standard_normal(n) * np.exp(-6.91 * t / RT60_S)
    h[:int(0.005 * fs)] = 0.0
    h[0] = 1.0
    return h


def in_room(x: np.ndarray, fs: int, a2: float, a3: float, tail_gain: float, seed: int) -> np.ndarray:
    y = signal.fftconvolve(speaker(np.asarray(x, dtype=np.float64), a2, a3), room_response(fs, tail_gain, seed))[:len(x) + int(RT60_S * fs)]
    return y.astype(np.float32)


def measure(x: np.ndarray, fs: int, sent: sender.Transmission) -> dict:
    """Median 2nd and 3rd harmonics against the fundamental during the data whistles, and the band level 30-150 ms after each
    whistle ends against during it (the in-air recording's measures, on a file with no noise added)."""
    f, t, z = signal.stft(x, fs, nperseg=1024, noverlap=768)
    a = np.abs(z)
    h2, h3, tail = [], [], []
    lead = sent.lead_in_s
    for d in sent.data:
        t0 = lead + d.slot.start_s
        t1 = t0 + d.contour.n_frames * d.contour.hop_s
        mid = np.flatnonzero((t >= t0 + 0.03) & (t <= t1 - 0.03))
        aft = np.flatnonzero((t >= t1 + 0.03) & (t <= t1 + 0.15))
        if len(mid) < 3 or len(aft) < 3:
            continue
        lv = []
        for k in (1, 2, 3):
            band = (f >= k * d.fc_hz - k * 600) & (f <= k * d.fc_hz + k * 600)
            lv.append(float(np.median(a[band][:, mid].max(axis=0))) if band.any() and k * d.fc_hz < fs / 2 - 1000 else np.nan)
        h2.append(20 * np.log10(lv[1] / lv[0]))
        h3.append(20 * np.log10(lv[2] / lv[0]))
        band = (f >= d.fc_hz - 700) & (f <= d.fc_hz + 700)
        tail.append(20 * np.log10(np.median(a[band][:, aft].max(axis=0)) / np.median(a[band][:, mid].max(axis=0))))
    return {"h2_db": float(np.nanmedian(h2)), "h3_db": float(np.nanmedian(h3)), "tail_db": float(np.nanmedian(tail))}


def calibrate(tx: sender.Sender, msgs: list[dict]) -> dict:
    """a2, a3 and the tail gain that bring the median measures to the recording's, on the first messages (bisection on a log scale).
    Silence between sounds carries no echo of anything here, so the tail is measured on the clean file through the room."""
    sents = [tx.send(m["text"], m["key"], int(m["nonce"])) for m in msgs[:4]]

    def med(a2, a3, g, key):
        return float(np.median([measure(in_room(s.audio, s.fs, a2, a3, g, i), s.fs, s)[key] for i, s in enumerate(sents)]))

    def solve(fn, target, lo, hi):
        for _ in range(18):
            mid = float(np.sqrt(lo * hi))
            lo, hi = (mid, hi) if fn(mid) < target else (lo, mid)
        return float(np.sqrt(lo * hi))

    a2 = solve(lambda v: med(v, 0.0, 0.0, "h2_db"), TARGET_H2_DB, 1e-3, 10.0)
    a3 = solve(lambda v: med(a2, v, 0.0, "h3_db"), TARGET_H3_DB, 1e-3, 10.0)
    g = solve(lambda v: med(a2, a3, v, "tail_db"), TARGET_TAIL_DB, 1e-6, 1.0)
    base = [measure(s.audio, s.fs, s) for s in sents]
    got = [measure(in_room(s.audio, s.fs, a2, a3, g, i), s.fs, s) for i, s in enumerate(sents)]
    return {"a2": a2, "a3": a3, "tail_gain": g, "rt60_s": RT60_S,
            "file": {k: round(float(np.nanmedian([b[k] for b in base])), 1) for k in ("h2_db", "h3_db", "tail_db")},
            "through_speaker_and_room": {k: round(float(np.nanmedian([b[k] for b in got])), 1) for k in ("h2_db", "h3_db", "tail_db")},
            "targets": {"h2_db": TARGET_H2_DB, "h3_db": TARGET_H3_DB, "tail_db": TARGET_TAIL_DB}}


# ---------------------------------------------------------------------------------------------- very loud whistles (EXP-037)
LOUD_SNRS_DB = (30.0, 40.0, 50.0, 60.0, 70.0)      # [DECISION] the in-air recording's whistles sat 58-64 dB over the room's noise
LOUD_MESSAGES = 10                                  # [DECISION] the first ten development messages
LEVEL_DB = 40.0                                     # [DECISION] the level channel.quiet_floor already gives a silent file


def floor_sigma(x: np.ndarray, fs: int, snr_db: float, cfg: dict) -> float:
    """The white-noise sigma that puts x's loud whistles snr_db over the noise, in channel.quiet_floor's narrowband measure."""
    bin_hz = float(cfg["channel"]["snr_bin_hz"])
    w = channel._window(fs, bin_hz)
    n, hop = len(w), len(w) // 2
    starts = np.arange(0, max(1, len(x) - n + 1), hop)
    tone = np.concatenate([np.abs(np.fft.rfft(x[s[:, None] + np.arange(n)[None, :]] * w, axis=1)).max(axis=1)
                           for s in np.array_split(starts, max(1, len(starts) // 4096))]) / (w.sum() / 2)
    unit = float(np.median(channel.bin_levels(np.random.default_rng(0).standard_normal(int(fs)), fs, bin_hz)))
    return float(np.quantile(tone[tone > 0], 0.9)) * (w.sum() / 2) / 10 ** (snr_db / 20) / unit


def loud(cfg: dict, tx: sender.Sender, rx: receiver.Receiver, msgs: list[dict]) -> list[dict]:
    rows = []
    for i, m in enumerate(msgs[:LOUD_MESSAGES]):
        sent = tx.send(m["text"], m["key"], int(m["nonce"]))
        clean = np.asarray(sent.audio, dtype=np.float64)
        for snr in LOUD_SNRS_DB:
            rng = np.random.default_rng([SEED, 5, i, int(snr)])
            x = clean + floor_sigma(clean, sent.fs, snr, cfg) * rng.standard_normal(len(clean))
            for fs in (96000, 48000):
                y = x if fs == sent.fs else signal.resample_poly(x, fs, sent.fs)
                row = {"id": m["id"], "snr_db": snr, "fs": fs}
                for how, z in (("as recorded", y), ("noise added to 40 dB", y + floor_sigma(y, fs, LEVEL_DB, cfg)
                                                   * np.random.default_rng([SEED, 6, i, int(snr), fs]).standard_normal(len(y)))):
                    tracks = rx.tracks(np.asarray(z, dtype=np.float32), fs)
                    got = rx.decode_tracks(tracks, m["key"])
                    row[how] = {"exact": bool(got.ok and got.text == m["text"]), "stage": got.stage, "n_tracks": len(tracks),
                                "frame_error_ms": None if got.offset_s is None else round(1000 * (got.offset_s - sent.lead_in_s), 1)}
                rows.append(row)
        print(f"{m['id']} done", flush=True)
    return rows


def level_check(cfg: dict, tx: sender.Sender) -> dict:
    """Campaign v1's encounter-214 sweep at 5-20 dB made again (its messages and channel seeds, today's sender): how loud each
    recording is, and for any that levelling would touch, exact messages without and with it."""
    rows = [json.loads(s) for s in (V1 / "snr214" / "trials.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
    sweep = pe.message_sets()["sweep"]
    on = copy.deepcopy(cfg)
    on["receiver"]["level_loud"] = True
    rx_off, rx_on = receiver.Receiver(cfg, rhythm_bank=tx.bank), receiver.Receiver(on, rhythm_bank=tx.bank)
    target = float(on["receiver"]["level_snr_db"])
    by: dict = {}
    for r in rows:
        snr = float(r["cond"]["snr"])
        if "error" in r or snr not in ADOPTION_SNRS:
            continue
        m = sweep[r["msg_index"]]
        sent = tx.send(pe.payload_of(m), m["key"], int(m["nonce"]))
        heard = channel.through_channel(sent.audio, sent.fs, snr, tx.pool, ENCOUNTER, pe.trial_seed("snr214", r["cond_index"], r["msg_index"]),
                                        cfg, tx.pcfg)
        loud_db = channel.loudness_db(heard.audio, heard.fs, cfg)
        v = by.setdefault(f"{snr:g}", {"messages": 0, "loudness_db": [], "touched": 0, "exact_without": 0, "exact_with": 0, "wrong_text_with": 0})
        v["messages"] += 1
        v["loudness_db"].append(round(loud_db, 2))
        if loud_db > target:
            v["touched"] += 1
            expected = pe.expected_bytes(m)
            for name, rx in (("without", rx_off), ("with", rx_on)):
                got = rx.decode_tracks(rx.tracks(heard.audio, heard.fs), m["key"])
                v[f"exact_{name}"] += int(got.ok and got.payload == expected)
                if name == "with":
                    v["wrong_text_with"] += int(got.ok and got.payload != expected)
    for v in by.values():
        v["loudness_median_db"], v["loudness_max_db"] = float(np.median(v["loudness_db"])), float(np.max(v["loudness_db"]))
    import soundfile as sf
    rec, fs = sf.read(str(PROJECT_ROOT / "whistlecode" / "outputs" / "web" / "wc_20261203T141108Z_bb9ce6" / "recording_play.wav"))
    return {"level_snr_db": target, "by_snr": by, "in_air_recording_db": channel.loudness_db(np.asarray(rec, np.float32), fs, cfg)}


# ---------------------------------------------------------------------------------------------- why a speaker and room break messages (EXP-040)
FACTOR_PAD_S = 1.0                  # [DECISION] lead and tail of every factor recording
FACTORS = (                         # (name, speaker a2 on, a3 on, room on, dB): PLAN.md 8.7, "Added 2026-12-04 (WC-R16, why ...)"
    ("plain 56", False, False, False, 56.0),
    ("speaker 56", True, True, False, 56.0),
    ("speaker a2 56", True, False, False, 56.0),
    ("speaker a3 56", False, True, False, 56.0),
    ("room 56", False, False, True, 56.0),
    ("speaker+room 30", True, True, True, 30.0),
    ("speaker+room 40", True, True, True, 40.0),
    ("speaker+room 50", True, True, True, 50.0),
    ("speaker+room 56", True, True, True, 56.0),
    ("speaker+room 62", True, True, True, 62.0),
)
FACTOR_RECEIVERS = {"deployed": {}, "no drift fit": {"drift_correction": False},
                    "options": {"drop_overtones": True, "drop_echo_tails": True},
                    "no drift fit + options": {"drift_correction": False, "drop_overtones": True, "drop_echo_tails": True}}
CENSUS_PITCH_HZ, CENSUS_SHARE, CENSUS_REL = 300.0, 0.5, 0.03


def page_copy(x: np.ndarray, fs: int, cfg: dict) -> np.ndarray:
    """What the page keeps of a 48 kHz recording (web.play_copy): scaled to the play peak, 16-bit; read back as float32."""
    import io

    import soundfile as sf

    y = np.asarray(x, dtype=np.float64)
    y = y * float(cfg["web"]["play_peak"]) / float(np.abs(y).max())
    buf = io.BytesIO()
    sf.write(buf, y.astype(np.float32), fs, subtype="PCM_16", format="WAV")
    buf.seek(0)
    return sf.read(buf, dtype="float32")[0]


def two_readings(rx: receiver.Receiver, x: np.ndarray, fs: int, cfg: dict) -> tuple[list, list | None, float]:
    """The tracks of Receiver.listen's two readings: as recorded, and levelled (None when the recording is not loud enough)."""
    xf = channel.quiet_floor(x, fs, cfg)
    loud = channel.loudness_db(xf, fs, cfg)
    second = rx.detector.tracks(channel.level_loud(xf, fs, cfg), fs) if loud > float(cfg["receiver"]["level_snr_db"]) else None
    return rx.detector.tracks(xf, fs), second, loud


def read_as_listen(rx: receiver.Receiver, first: list, second: list | None, key: str) -> tuple[receiver.Reception, int]:
    """Receiver.listen's rule on tracks already found: the levelled reading only when the first does not decode."""
    got = rx.decode_tracks(first, key)
    if got.ok or second is None:
        return got, 1
    again = rx.decode_tracks(second, key)
    return (again, 2) if again.ok else (got, 1)


def census(tracks: list, clean: list, shift_s: float) -> dict:
    """Each track of a recording as a sent sound, an echo tail, an overtone, a sum or difference tone of two sent sounds, or
    other, against the clean file's tracks (shifted by shift_s); and how many clean tracks are found again."""
    out = {"tracks": len(tracks), "sent": 0, "echo_tail": 0, "overtone": 0, "sum_difference": 0, "other": 0,
           "clean_tracks": len(clean), "clean_found": 0}
    if not clean:
        out["other"] = len(tracks)
        return out
    hop = clean[0].hop_s
    n = int(max(t.start_s / hop + len(t.freq_hz) for t in clean)) + 2
    grid = np.full((len(clean), n), np.nan)
    ends = np.array([t.start_s + len(t.freq_hz) * hop for t in clean])
    last = np.array([t.freq_hz[-1] for t in clean])
    for i, t in enumerate(clean):
        a = int(round(t.start_s / hop))
        grid[i, a:a + len(t.freq_hz)] = t.freq_hz[:n - a]
    found = np.zeros(len(clean), dtype=bool)
    for t in tracks:
        idx = int(round((t.start_s - shift_s) / hop)) + np.arange(len(t.freq_hz))
        keep = (idx >= 0) & (idx < n)
        f = t.freq_hz[keep]
        P = grid[:, idx[keep]]
        rows = np.flatnonzero(np.isfinite(P).any(axis=1)) if len(f) else np.array([], dtype=int)
        need = CENSUS_SHARE * len(f)
        P = P[rows]
        with np.errstate(invalid="ignore"):
            near = (np.abs(P - f) < CENSUS_PITCH_HZ).sum(axis=1) >= need if len(rows) else np.array([], dtype=bool)
            if near.any():
                out["sent"] += 1
                found[rows[near]] = True
                continue
            start = t.start_s - shift_s
            if np.any((start >= ends - 0.01) & (start <= ends + 0.06) & (np.abs(t.freq_hz[0] - last) < CENSUS_PITCH_HZ)):
                out["echo_tail"] += 1
                continue
            if len(rows) and any(((np.abs(k * P - f) < CENSUS_REL * f).sum(axis=1) >= need).any() for k in (2, 3)):
                out["overtone"] += 1
                continue
            hit = False
            for i in range(len(rows)):
                for j in range(len(rows)):
                    if i != j and any((np.abs(g - f) < CENSUS_REL * f).sum() >= need
                                      for g in (P[i] + P[j], np.abs(P[i] - P[j]), 2 * P[i] - P[j])):
                        hit = True
                        break
                if hit:
                    break
        out["sum_difference" if hit else "other"] += 1
    out["clean_found"] = int(found.sum())
    return out


def _readout(part) -> dict | None:
    return None if part is None else {"whistles": len(part.symbols), "missed": part.n_missed, "doubtful": part.n_doubtful}


def factor_recording(x96: np.ndarray, i: int, fs: int, cal: dict, s2: bool, s3: bool, room: bool, db: float, cfg: dict) -> np.ndarray:
    """A kit file (at 96 kHz, on the sender's level) through the chosen parts of the speaker and room, with FACTOR_PAD_S of lead
    and tail and white room noise at db (the same noise for message i in every condition), as the page keeps it."""
    import inair_kit as ik

    z = in_room(x96, 2 * fs, cal["a2"] if s2 else 0.0, cal["a3"] if s3 else 0.0, cal["tail_gain"] if room else 0.0, i)
    pad = np.zeros(int(round(FACTOR_PAD_S * fs)))
    z = np.concatenate([pad, signal.resample_poly(z.astype(np.float64), 1, 2), pad])
    noise = np.random.default_rng([ik.SEED, 40, i]).standard_normal(len(z))
    return page_copy(z + floor_sigma(z, fs, db, cfg) * noise, fs, cfg)


def factors(cfg: dict, log) -> dict:
    import inair_kit as ik

    kit_dir = ik.OUT / ik.KIT
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    cal = json.loads((OUT / "calibration.json").read_text(encoding="utf-8"))
    base = receiver.Receiver(cfg)
    rxs = {}
    for name, opts in FACTOR_RECEIVERS.items():
        c = copy.deepcopy(cfg)
        c["receiver"].update(opts)
        rxs[name] = receiver.Receiver(c, rhythm_bank=base.bank)
    rows = []
    for i, m in enumerate(kit["messages"]):
        y, fs = ik.read_mono(kit_dir / m["file"])
        clean = base.tracks(y, fs)
        x96 = signal.resample_poly(y.astype(np.float64) / kit["gain"], 2, 1)
        for name, s2, s3, room, db in FACTORS:
            z = factor_recording(x96, i, fs, cal, s2, s3, room, db, cfg)
            first, second, loud = two_readings(base, z, fs, cfg)
            truth = FACTOR_PAD_S + m["lead_in_s"]
            row = {"id": m["id"], "condition": name, "loudness_db": round(loud, 1), "tracks": [len(first), None if second is None else len(second)],
                   "census": {"reading": 2 if second is not None else 1, **census(second if second is not None else first, clean, FACTOR_PAD_S)}}
            for rname, rx in rxs.items():
                got, reading = read_as_listen(rx, first, second, m["key"])
                row[rname] = {"exact": bool(got.ok and got.text == m["text"]), "wrong_text": bool(got.ok and got.text != m["text"]),
                              "stage": got.stage, "reading": reading if got.ok else None, "header": _readout(got.header),
                              "payload": _readout(got.body),
                              "frame_error_ms": None if got.offset_s is None else round(1000 * (got.offset_s - truth), 1),
                              "drift_ppm": round(1e6 * (1 / got.time_scale - 1), 1)}
            row["deployed"]["wrong_key_accepted"] = bool(read_as_listen(rxs["deployed"], first, second, m["key"] + pe.WRONG_KEY_SUFFIX)[0].ok)
            rows.append(row)
        log(f"{m['id']}: " + ", ".join(f"{r['condition']} {'ok' if r['deployed']['exact'] else r['deployed']['stage']}"
                                       for r in rows if r["id"] == m["id"]))
    summary = {}
    for name, *_ in FACTORS:
        mine = [r for r in rows if r["condition"] == name]
        cen = {k: int(sum(r["census"][k] for r in mine)) for k in ("tracks", "sent", "echo_tail", "overtone", "sum_difference", "other",
                                                                   "clean_tracks", "clean_found")}
        summary[name] = {"messages": len(mine), "loudness_median_db": float(np.median([r["loudness_db"] for r in mine])),
                         **{rn: {"exact": sum(r[rn]["exact"] for r in mine), "wrong_text": sum(r[rn]["wrong_text"] for r in mine),
                                 "failed_at": {s: sum(r[rn]["stage"] == s for r in mine if not r[rn]["exact"]) for s in ("sync", "header", "payload")},
                                 "on_levelled_reading": sum(r[rn]["reading"] == 2 for r in mine)} for rn in FACTOR_RECEIVERS},
                         "wrong_key_accepted": sum(r["deployed"]["wrong_key_accepted"] for r in mine), "census": cen}
    return {"summary": summary, "rows": rows}


LEVEL_TRIES_DB = (40.0, 30.0, 25.0)  # [DECISION] EXP-040 addendum: as deployed, and lower, to sink the room's echo into the noise
LEVEL_CONDITIONS = ("plain 56", "room 56", "speaker+room 40", "speaker+room 56", "speaker+room 62")


def run_on_ms(tracks: list, clean: list, shift_s: float) -> tuple[float | None, float | None]:
    """(median, 90th percentile) of how far each sent whistle's track runs on past the clean track's end, in ms: for each clean
    track, the recorded track that overlaps it most (more than half of it, median pitch within CENSUS_PITCH_HZ)."""
    t0 = np.array([t.start_s for t in tracks])
    t1 = np.array([t.start_s + len(t.freq_hz) * t.hop_s for t in tracks])
    fm = np.array([float(np.median(t.freq_hz)) for t in tracks])
    out = []
    for c in clean:
        c0 = c.start_s + shift_s
        c1 = c0 + len(c.freq_hz) * c.hop_s
        ov = np.minimum(c1, t1) - np.maximum(c0, t0)
        ok = (ov > 0.5 * (c1 - c0)) & (np.abs(fm - float(np.median(c.freq_hz))) < CENSUS_PITCH_HZ)
        if ok.any():
            k = int(np.flatnonzero(ok)[np.argmax(ov[ok])])
            out.append(1000.0 * (t1[k] - c1))
    return (float(np.median(out)), float(np.quantile(out, 0.9))) if out else (None, None)


def factors_level(cfg: dict, log) -> dict:
    """EXP-040 addendum: LEVEL_CONDITIONS read as recorded and levelled to each of LEVEL_TRIES_DB."""
    import inair_kit as ik

    kit_dir = ik.OUT / ik.KIT
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    cal = json.loads((OUT / "calibration.json").read_text(encoding="utf-8"))
    rx = receiver.Receiver(cfg)
    rows = []
    for i, m in enumerate(kit["messages"]):
        y, fs = ik.read_mono(kit_dir / m["file"])
        clean = rx.tracks(y, fs)
        x96 = signal.resample_poly(y.astype(np.float64) / kit["gain"], 2, 1)
        for name, s2, s3, room, db in FACTORS:
            if name not in LEVEL_CONDITIONS:
                continue
            xf = channel.quiet_floor(factor_recording(x96, i, fs, cal, s2, s3, room, db, cfg), fs, cfg)
            loud = channel.loudness_db(xf, fs, cfg)
            readings = {"as recorded": rx.detector.tracks(xf, fs)}
            for lv in LEVEL_TRIES_DB:
                c = copy.deepcopy(cfg)
                c["receiver"]["level_snr_db"] = lv
                readings[f"{lv:g} dB"] = rx.detector.tracks(channel.level_loud(xf, fs, c), fs) if loud > lv else None
            row = {"id": m["id"], "condition": name, "loudness_db": round(loud, 1)}
            for rname, tracks in readings.items():
                if tracks is None:
                    row[rname] = None
                    continue
                got = rx.decode_tracks(tracks, m["key"])
                med, p90 = run_on_ms(tracks, clean, FACTOR_PAD_S)
                row[rname] = {"ok": bool(got.ok), "exact": bool(got.ok and got.text == m["text"]), "stage": got.stage,
                              "wrong_key_ok": bool(rx.decode_tracks(tracks, m["key"] + pe.WRONG_KEY_SUFFIX).ok), "tracks": len(tracks),
                              "run_on_ms": None if med is None else [round(med, 1), round(p90, 1)]}
            first = row["as recorded"]
            for lv in LEVEL_TRIES_DB:                    # Receiver.listen's rule with this level: the levelled reading only if the first fails
                lev = row[f"{lv:g} dB"]
                use = first if first["ok"] or lev is None else (lev if lev["ok"] else first)
                row[f"listen at {lv:g} dB"] = {"exact": use["exact"], "wrong_text": bool(use["ok"] and not use["exact"]),
                                              "wrong_key_ok": bool(first["wrong_key_ok"] or (lev is not None and lev["wrong_key_ok"]))}
            rows.append(row)
        log(f"{m['id']}: " + ", ".join(f"{r['condition']} " + "/".join("ok" if r[f"listen at {lv:g} dB"]["exact"] else "x" for lv in LEVEL_TRIES_DB)
                                       for r in rows if r["id"] == m["id"]))
    names = ["as recorded", *[f"{lv:g} dB" for lv in LEVEL_TRIES_DB]]
    summary = {}
    for cond in LEVEL_CONDITIONS:
        mine = [r for r in rows if r["condition"] == cond]
        v = {"messages": len(mine), "loudness_median_db": float(np.median([r["loudness_db"] for r in mine]))}
        for n in names:
            got = [r[n] for r in mine if r[n] is not None]
            runs = [r["run_on_ms"] for r in got if r["run_on_ms"]]
            v[n] = {"read": len(got), "exact": sum(r["exact"] for r in got), "wrong_text": sum(r["ok"] and not r["exact"] for r in got),
                    "wrong_key_ok": sum(r["wrong_key_ok"] for r in got),
                    "run_on_ms_median": None if not runs else float(np.median([x[0] for x in runs])),
                    "run_on_ms_p90": None if not runs else float(np.median([x[1] for x in runs]))}
        for lv in LEVEL_TRIES_DB:
            k = f"listen at {lv:g} dB"
            v[k] = {"exact": sum(r[k]["exact"] for r in mine), "wrong_text": sum(r[k]["wrong_text"] for r in mine),
                    "wrong_key_ok": sum(r[k]["wrong_key_ok"] for r in mine)}
        summary[cond] = v
    return {"levels_db": list(LEVEL_TRIES_DB), "summary": summary, "rows": rows}


# ---------------------------------------------------------------------------------------------- levelling to 30 dB: the receiver rule (EXP-041)
LEVEL_CANDIDATE_DB = 30.0           # [DECISION] EXP-040: the smallest change that repaired every message there


class LazyReadings:
    """One recording's tracks as Receiver.listen would read them at any level: as recorded, and levelled to a given level only
    when asked (each detected once). Its loudness decides, as in listen, whether a levelled reading exists at all."""

    def __init__(self, rx: receiver.Receiver, x: np.ndarray, fs: int, cfg: dict):
        self.rx, self.fs, self.cfg = rx, fs, cfg
        self.x = channel.quiet_floor(x, fs, cfg)
        self.loudness_db = channel.loudness_db(self.x, fs, cfg)
        self._first, self._levelled = None, {}

    @property
    def first(self) -> list:
        if self._first is None:
            self._first = self.rx.detector.tracks(self.x, self.fs)
        return self._first

    def levelled(self, level_db: float) -> list | None:
        if self.loudness_db <= level_db:
            return None
        if level_db not in self._levelled:
            c = copy.deepcopy(self.cfg)
            c["receiver"]["level_snr_db"] = level_db
            self._levelled[level_db] = self.rx.detector.tracks(channel.level_loud(self.x, self.fs, c), self.fs)
        return self._levelled[level_db]

    def read(self, key: str, level_db: float) -> tuple[receiver.Reception, int]:
        """Receiver.listen's rule at this level: the levelled reading only when the first does not decode."""
        got = self.rx.decode_tracks(self.first, key)
        if got.ok or self.loudness_db <= level_db:
            return got, 1
        again = self.rx.decode_tracks(self.levelled(level_db), key)
        return (again, 2) if again.ok else (got, 1)


def level_rule(cfg: dict, tx: sender.Sender, log) -> dict:
    """The receiver rule of 8.7 for [receiver] level_snr_db = LEVEL_CANDIDATE_DB against the deployed level: campaign v1's
    encounter-214 sweep at 5-20 dB made again (its messages and channel seeds, today's sender), and the same noise with nothing
    played; each read by both, with the trial's key and a wrong key."""
    rows = [json.loads(s) for s in (V1 / "snr214" / "trials.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
    sweep = pe.message_sets()["sweep"]
    rx = receiver.Receiver(cfg, rhythm_bank=tx.bank)
    _ = rx.detector                 # the process's numerics before any send (BUG-23)
    levels = {"deployed": float(cfg["receiver"]["level_snr_db"]), "candidate": LEVEL_CANDIDATE_DB}
    out = []
    for r in rows:
        snr = float(r["cond"]["snr"])
        if "error" in r or snr not in ADOPTION_SNRS:
            continue
        m = sweep[r["msg_index"]]
        key, expected = m["key"], pe.expected_bytes(m)
        sent = tx.send(pe.payload_of(m), key, int(m["nonce"]))
        seed = pe.trial_seed("snr214", r["cond_index"], r["msg_index"])
        row = {"snr_db": snr, "msg_index": r["msg_index"]}
        for what, audio in (("message", sent.audio), ("noise only", np.zeros_like(sent.audio))):
            heard = channel.through_channel(audio, sent.fs, snr, tx.pool, ENCOUNTER, seed, cfg, tx.pcfg)
            rd = LazyReadings(rx, heard.audio, heard.fs, cfg)
            v = {"loudness_db": round(rd.loudness_db, 2)}
            for name, lv in levels.items():
                got, reading = rd.read(key, lv)
                bad, _ = rd.read(key + pe.WRONG_KEY_SUFFIX, lv)
                v[name] = {"ok": bool(got.ok), "exact": bool(got.ok and got.payload == expected), "reading": reading if got.ok else None,
                           "stage": got.stage, "wrong_key_ok": bool(bad.ok)}
            row[what] = v
        out.append(row)
        if len(out) % 25 == 0:
            log(f"{len(out)} trials read")
    summary = {}
    for snr in ADOPTION_SNRS:
        mine = [r for r in out if r["snr_db"] == snr]
        s = {"messages": len(mine)}
        for name in levels:
            s[name] = {"exact": sum(r["message"][name]["exact"] for r in mine),
                       "wrong_text": sum(r["message"][name]["ok"] and not r["message"][name]["exact"] for r in mine),
                       "wrong_key_ok": sum(r["message"][name]["wrong_key_ok"] for r in mine),
                       "second_reading": sum(r["message"][name]["reading"] == 2 for r in mine),
                       "noise_only_messages": sum(r["noise only"][name]["ok"] for r in mine),
                       "noise_only_wrong_key": sum(r["noise only"][name]["wrong_key_ok"] for r in mine)}
        s["lost"] = [r["msg_index"] for r in mine if r["message"]["deployed"]["exact"] and not r["message"]["candidate"]["exact"]]
        s["gained"] = [r["msg_index"] for r in mine if r["message"]["candidate"]["exact"] and not r["message"]["deployed"]["exact"]]
        s["louder_than_candidate"] = {"message": sum(r["message"]["loudness_db"] > LEVEL_CANDIDATE_DB for r in mine),
                                      "noise only": sum(r["noise only"]["loudness_db"] > LEVEL_CANDIDATE_DB for r in mine)}
        c = s["candidate"]
        s["rule_met"] = bool(c["exact"] >= s["deployed"]["exact"] - 1 and c["wrong_text"] == 0 and c["wrong_key_ok"] == 0
                             and c["noise_only_messages"] == 0 and c["noise_only_wrong_key"] == 0)
        summary[f"{snr:g}"] = s
    return {"levels_db": levels, "rule_met": all(v["rule_met"] for v in summary.values()), "summary": summary, "trials": out}


# ---------------------------------------------------------------------------------------------- messages and decoding
def messages() -> list[dict]:
    rng = np.random.default_rng([SEED, 1])
    return [{"id": f"a{i:02d}", "text": pe.sentence(int(rng.integers(8, 33)), rng), "key": f"r16-{int(rng.integers(2 ** 32)):08x}",
             "nonce": int(rng.integers(256))} for i in range(N_MESSAGES)]


def receivers(cfg: dict, bank) -> dict:
    out = {}
    for name, opts in VARIANTS.items():
        c = copy.deepcopy(cfg)
        c["receiver"].update(opts)
        out[name] = receiver.Receiver(c, rhythm_bank=bank)
    return out


def decode(rxs: dict, tracks: list, key: str, expected: bytes, true_start: float | None) -> dict:
    out = {}
    for name, rx in rxs.items():
        got = rx.decode_tracks(tracks, key)
        out[name] = {"exact": bool(got.ok and got.payload == expected), "wrong_text": bool(got.ok and got.payload != expected),
                     "stage": got.stage, "tracks_read": len(rx.clean(tracks)),
                     "frame_error_ms": None if got.offset_s is None or true_start is None else round(1000 * (got.offset_s - true_start), 1),
                     "wrong_key_accepted": bool(rx.decode_tracks(tracks, key + pe.WRONG_KEY_SUFFIX).ok)}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("calibrate", "run", "score", "adopt", "loud", "level-check", "listen-check", "factors", "factors-level", "level-rule"))
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    cfg = default_config()
    t_all = time.perf_counter()
    stamp = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t_all) / 60:.1f} min]", flush=True)

    def refuse(path: Path) -> None:
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten (delete it by hand to redo)")

    OUT.mkdir(parents=True, exist_ok=True)
    script = pe._sha256(Path(__file__).resolve())
    if args.command in ("calibrate", "run", "loud", "level-check", "listen-check", "factors", "factors-level", "level-rule"):
        tx = sender.Sender(cfg)
        record = OUT / f"record_{script[:8]}.json"
        if not record.exists():
            rec = pe.frozen_record(cfg, tx)
            rec.update(seed=SEED, script_sha256=script)
            record.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    msgs = messages()
    if args.command == "calibrate":
        refuse(OUT / "calibration.json")
        cal = calibrate(tx, msgs)
        (OUT / "calibration.json").write_text(json.dumps({"created_utc": stamp(), **cal}, indent=1), encoding="utf-8")
        note(f"calibration: a2 {cal['a2']:.4f}, a3 {cal['a3']:.4f}, tail gain {cal['tail_gain']:.2e}; file {cal['file']}; "
             f"through the speaker and room {cal['through_speaker_and_room']}; targets {cal['targets']}")
        return 0
    if args.command == "run":
        refuse(OUT / "trials.json")
        cal = json.loads((OUT / "calibration.json").read_text(encoding="utf-8"))
        rx = receiver.Receiver(cfg, rhythm_bank=tx.bank)
        rows = []
        for i, m in enumerate(msgs):
            sent = tx.send(m["text"], m["key"], int(m["nonce"]))
            seed = int(np.random.SeedSequence([SEED, 2, i]).generate_state(1)[0])
            row = {"id": m["id"], "n_data": len(sent.data)}
            for cond, audio in (("plain", sent.audio), ("room", in_room(sent.audio, sent.fs, cal["a2"], cal["a3"], cal["tail_gain"], i))):
                heard = channel.through_channel(audio, sent.fs, SNR_DB, tx.pool, ENCOUNTER, seed, cfg, tx.pcfg)
                tracks = rx.tracks(heard.audio, heard.fs)
                pe.save_tracks(OUT / "tracks" / f"{cond}_{i:03d}.npz", tracks)
                row[cond] = {"true_start_s": heard.offset_s + sent.lead_in_s, "n_tracks": len(tracks)}
            rows.append(row)
            note(f"{m['id']}: tracks plain {row['plain']['n_tracks']}, speaker and room {row['room']['n_tracks']}")
        (OUT / "trials.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, "snr_db": SNR_DB, "rows": rows}, indent=1),
                                         encoding="utf-8")
        return 0
    if args.command == "level-rule":
        path = OUT / f"level_rule_{LEVEL_CANDIDATE_DB:g}.json"
        refuse(path)
        res = level_rule(cfg, tx, note)
        path.write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, **res}, indent=1), encoding="utf-8")
        for snr, v in res["summary"].items():
            d, c = v["deployed"], v["candidate"]
            note(f"{snr} dB: exact deployed {d['exact']} / candidate {c['exact']} of {v['messages']} (lost {v['lost']}, gained {v['gained']}); "
                 f"wrong text {d['wrong_text']} / {c['wrong_text']}; wrong key {d['wrong_key_ok']} / {c['wrong_key_ok']}; noise-only messages "
                 f"{d['noise_only_messages']} / {c['noise_only_messages']} (wrong key {d['noise_only_wrong_key']} / {c['noise_only_wrong_key']}); "
                 f"second readings {d['second_reading']} / {c['second_reading']}; louder than {LEVEL_CANDIDATE_DB:g} dB: {v['louder_than_candidate']}; "
                 f"rule {'met' if v['rule_met'] else 'NOT met'}")
        note(f"receiver rule for level_snr_db = {LEVEL_CANDIDATE_DB:g}: {'MET' if res['rule_met'] else 'NOT MET'}")
        return 0
    if args.command == "factors-level":
        refuse(OUT / "factors_level.json")
        res = factors_level(cfg, note)
        (OUT / "factors_level.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, **res}, indent=1), encoding="utf-8")
        for cond, v in res["summary"].items():
            note(f"{cond:16s} {v['loudness_median_db']:.0f} dB: " + "; ".join(
                f"{n} exact {v[n]['exact']}/{v[n]['read']} (wrong text {v[n]['wrong_text']}, wrong key {v[n]['wrong_key_ok']}, run-on "
                f"{v[n]['run_on_ms_median'] if v[n]['run_on_ms_median'] is None else round(v[n]['run_on_ms_median'])} / "
                f"{v[n]['run_on_ms_p90'] if v[n]['run_on_ms_p90'] is None else round(v[n]['run_on_ms_p90'])} ms)"
                for n in ("as recorded", *[f"{lv:g} dB" for lv in LEVEL_TRIES_DB])))
            note(f"{cond:16s} listen's rule: " + ", ".join(f"at {lv:g} dB {v[f'listen at {lv:g} dB']['exact']}/{v['messages']}"
                                                         f" (wrong text {v[f'listen at {lv:g} dB']['wrong_text']}, wrong key {v[f'listen at {lv:g} dB']['wrong_key_ok']})"
                                                         for lv in LEVEL_TRIES_DB))
        return 0
    if args.command == "factors":
        refuse(OUT / "factors.json")
        res = factors(cfg, note)
        (OUT / "factors.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, **res}, indent=1), encoding="utf-8")
        for name, v in res["summary"].items():
            c = v["census"]
            note(f"{name:16s} {v['loudness_median_db']:.0f} dB: exact " + ", ".join(f"{rn} {v[rn]['exact']}" for rn in FACTOR_RECEIVERS)
                 + f" of {v['messages']}; deployed failed at {v['deployed']['failed_at']}, levelled reading {v['deployed']['on_levelled_reading']}, "
                 f"wrong text {v['deployed']['wrong_text']}, wrong key {v['wrong_key_accepted']}; tracks {c['tracks']}: sent {c['sent']}, "
                 f"echo {c['echo_tail']}, overtone {c['overtone']}, sum/difference {c['sum_difference']}, other {c['other']}; "
                 f"clean found {c['clean_found']}/{c['clean_tracks']}")
        return 0
    if args.command == "listen-check":
        refuse(OUT / "listen_check.json")
        on = copy.deepcopy(cfg)
        on["receiver"]["level_loud"] = True
        rx = receiver.Receiver(on, rhythm_bank=tx.bank)
        res = {}
        for snr in (30.0, 60.0):
            c = {"exact": 0, "wrong_text": 0, "wrong_key_accepted": 0, "read_twice": 0, "messages": 0}
            for i, m in enumerate(msgs[:LOUD_MESSAGES]):
                sent = tx.send(m["text"], m["key"], int(m["nonce"]))
                clean = np.asarray(sent.audio, dtype=np.float64)
                x = clean + floor_sigma(clean, sent.fs, snr, cfg) * np.random.default_rng([SEED, 5, i, int(snr)]).standard_normal(len(clean))
                y = signal.resample_poly(x, 48000, sent.fs).astype(np.float32)        # as the page records
                got, tracks = rx.listen(y, 48000, m["key"])
                c["messages"] += 1
                c["exact"] += int(got.ok and got.text == m["text"])
                c["wrong_text"] += int(got.ok and got.text != m["text"])
                c["read_twice"] += int(channel.loudness_db(y, 48000, on) > float(on["receiver"]["level_snr_db"]) and len(tracks) != len(rx.tracks(y, 48000)))
                c["wrong_key_accepted"] += int(rx.listen(y, 48000, m["key"] + pe.WRONG_KEY_SUFFIX)[0].ok)
            res[f"{snr:g}"] = c
        (OUT / "listen_check.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, "fs": 48000, **res}, indent=1),
                                               encoding="utf-8")
        for snr, c in res.items():
            note(f"{snr} dB at 48 kHz, levelling on: exact {c['exact']}/{c['messages']}, wrong text {c['wrong_text']}, wrong key accepted "
                 f"{c['wrong_key_accepted']}, read a second time {c['read_twice']}")
        return 0
    if args.command == "level-check":
        refuse(OUT / "level_check.json")
        res = level_check(cfg, tx)
        (OUT / "level_check.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, **res}, indent=1), encoding="utf-8")
        for snr, v in res["by_snr"].items():
            note(f"{snr} dB: loudness median {v['loudness_median_db']:.1f} dB, highest {v['loudness_max_db']:.1f} dB; recordings levelling would "
                 f"touch: {v['touched']} of {v['messages']}; exact without / with levelling among them: {v['exact_without']} / {v['exact_with']}")
        note(f"the owner's in-air recording: loudness {res['in_air_recording_db']:.1f} dB")
        return 0
    if args.command == "loud":
        refuse(OUT / "loud.json")
        rows = loud(cfg, tx, receiver.Receiver(cfg, rhythm_bank=tx.bank), msgs)
        summary = {f"{snr:g} dB, {fs // 1000} kHz": {how: sum(r[how]["exact"] for r in rows if r["snr_db"] == snr and r["fs"] == fs)
                                                     for how in ("as recorded", "noise added to 40 dB")}
                   for snr in LOUD_SNRS_DB for fs in (96000, 48000)}
        (OUT / "loud.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, "summary": summary, "rows": rows}, indent=1),
                                       encoding="utf-8")
        for k, v in summary.items():
            note(f"{k}: exact {v['as recorded']}/{LOUD_MESSAGES} as recorded, {v['noise added to 40 dB']}/{LOUD_MESSAGES} with noise added to 40 dB")
        return 0
    if args.command == "score":
        refuse(OUT / "scores.json")
        bank = sender.Sender(cfg).bank
        rxs = receivers(cfg, bank)
        trials = json.loads((OUT / "trials.json").read_text(encoding="utf-8"))["rows"]
        out = []
        for i, (m, row) in enumerate(zip(msgs, trials)):
            expected = m["text"].encode("utf-8")
            res = {"id": m["id"]}
            for cond in ("plain", "room"):
                res[cond] = decode(rxs, pe.load_tracks(OUT / "tracks" / f"{cond}_{i:03d}.npz"), m["key"], expected, row[cond]["true_start_s"])
            out.append(res)
        summary = {cond: {v: {"exact": sum(r[cond][v]["exact"] for r in out), "wrong_text": sum(r[cond][v]["wrong_text"] for r in out),
                              "wrong_key": sum(r[cond][v]["wrong_key_accepted"] for r in out),
                              "stages": {s: sum(r[cond][v]["stage"] == s for r in out if not r[cond][v]["exact"]) for s in ("sync", "header", "payload")},
                              "median_abs_frame_error_ms": float(np.median([abs(r[cond][v]["frame_error_ms"]) for r in out if r[cond][v]["frame_error_ms"] is not None])),
                              "median_tracks_read": float(np.median([r[cond][v]["tracks_read"] for r in out]))}
                          for v in VARIANTS} for cond in ("plain", "room")}
        (OUT / "scores.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, "summary": summary, "trials": out}, indent=1),
                                         encoding="utf-8")
        for cond, s in summary.items():
            for v, x in s.items():
                note(f"{cond:5s} {v:16s} exact {x['exact']}/{len(out)}, wrong text {x['wrong_text']}, wrong key {x['wrong_key']}, failed at {x['stages']}, "
                     f"frame error {x['median_abs_frame_error_ms']:.1f} ms, tracks read {x['median_tracks_read']:.0f}")
        return 0
    refuse(OUT / "adopt.json")
    bank = sender.Sender(cfg).bank
    rxs = receivers(cfg, bank)
    sets = pe.message_sets()
    rows = [json.loads(s) for s in (V1 / "snr214" / "trials.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
    got: dict = {v: {f"{s:g}": {"exact": 0, "wrong_text": 0, "messages": 0} for s in ADOPTION_SNRS} for v in VARIANTS}
    for r in rows:
        snr = float(r["cond"]["snr"])
        if "error" in r or snr not in ADOPTION_SNRS:
            continue
        m = sets["sweep"][r["msg_index"]]
        tracks = pe.load_tracks(V1 / "snr214" / "tracks" / f"{r['cond_index']:02d}_{r['msg_index']:03d}.npz")
        res = decode(rxs, tracks, m["key"], pe.expected_bytes(m), None)
        for v in VARIANTS:
            c = got[v][f"{snr:g}"]
            c["messages"] += 1
            c["exact"] += int(res[v]["exact"])
            c["wrong_text"] += int(res[v]["wrong_text"])
    (OUT / "adopt.json").write_text(json.dumps({"created_utc": stamp(), "script_sha256": script, "v1_sweep_214": got}, indent=1), encoding="utf-8")
    for v, per in got.items():
        note(f"v1 sweep 214, {v}: " + ", ".join(f"{s} dB {c['exact']}/{c['messages']}" for s, c in per.items())
             + f"; wrong text {sum(c['wrong_text'] for c in per.values())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
