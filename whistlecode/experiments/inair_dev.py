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

Results: whistlecode/outputs/inair_dev/ (gitignored): calibration.json, tracks/, trials.json, scores.json, adopt.json, record_*.json.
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
    ap.add_argument("command", choices=("calibrate", "run", "score", "adopt", "loud", "level-check", "listen-check"))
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
    if args.command in ("calibrate", "run", "loud", "level-check", "listen-check"):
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
