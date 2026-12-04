"""The in-air test kit (experiments/inair_kit.py): its messages, matching a recording to the file played in it, collecting the
page's recordings, the summary and the run sheet; with local data, a small kit built and read back."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from scipy import signal

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC / "experiments"))

import inair_kit as ik  # noqa: E402

FS = 48000


def test_messages_are_fixed_typeable_and_laid_out_as_test_a():
    a = ik.messages()
    assert a == ik.messages()
    roles = [m["role"] for m in a]
    assert [roles.count(r) for r, _ in ik.BLOCKS] == [1, 20, 10, 10] and roles[0] == "level"
    assert [m["id"] for m in a] == [f"m{i:02d}" for i in range(41)]
    assert len({m["key"] for m in a}) == len(a)
    for m in a:
        prefix, tail = m["key"].split("-")
        assert prefix == f"air{m['id'][1:]}" and len(tail) == 4 and set(tail) <= set(ik.KEY_CHARS)
        assert 8 <= len(m["text"]) <= 32 and 0 <= m["nonce"] < 256
    assert ik.SEED != ik.CAMPAIGN_V2_SEED


# ---------------------------------------------------------------------------------------------- matching
def _whistles(seed: int, seconds: float = 100.0, n: int = 120) -> np.ndarray:
    """Digital silence with n random chirps at 4-14 kHz, 0.1-0.6 s long: a stand-in for a kit file."""
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * FS))
    for _ in range(n):
        t0, d = rng.uniform(0.5, seconds - 1.0), rng.uniform(0.1, 0.6)
        f0, f1 = rng.uniform(4000, 14000, 2)
        t = np.arange(int(d * FS)) / FS
        s = int(t0 * FS)
        x[s:s + len(t)] += 0.3 * np.sin(2 * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * d))) * np.hanning(len(t))
    return x.astype(np.float32)


@pytest.fixture(scope="module")
def kit5():
    files = {f"k{i}": _whistles(i) for i in range(5)}
    cfg = ik.default_config()
    return files, ik.Matcher({k: ik.features(v, FS, cfg) for k, v in files.items()}), cfg


def _in_air(x: np.ndarray, lead_s: float, tail_s: float, ppm_num: int, ppm_den: int, seed: int) -> np.ndarray:
    """x through a speaker that adds a 2nd harmonic, a recording clock that runs fast, lead and tail, and room noise."""
    y = x.astype(np.float64) + 0.3 * x.astype(np.float64) ** 2
    y = signal.resample_poly(y - y.mean(), ppm_num, ppm_den)
    y = np.concatenate([np.zeros(int(lead_s * FS)), y, np.zeros(int(tail_s * FS))])
    return (y + 0.003 * np.random.default_rng(seed).standard_normal(len(y))).astype(np.float32)


def test_a_recording_is_matched_to_its_file_with_its_start_and_drift(kit5):
    files, matcher, cfg = kit5
    rec = _in_air(files["k2"], 1.234, 2.0, 2501, 2500, 0)                            # 400 ppm fast
    m = matcher.match(rec, FS, cfg)
    assert m.id == "k2" and m.score > 0.5 and m.score > 3 * m.runner_score
    assert m.start_s == pytest.approx(1.234, abs=0.004)
    assert m.drift_ppm == pytest.approx(400.0, abs=60.0)
    assert m.whole


def test_noise_and_a_file_not_in_the_kit_are_not_identified(kit5):
    _, matcher, cfg = kit5
    noise = (0.01 * np.random.default_rng(1).standard_normal(30 * FS)).astype(np.float32)
    other = _in_air(_whistles(99), 0.8, 1.0, 1, 1, 2)
    for x in (noise, other):
        m = matcher.match(x, FS, cfg)
        assert m.id is None and m.start_s is None


def test_a_recording_that_misses_the_start_is_matched_but_not_whole(kit5):
    files, matcher, cfg = kit5
    rec = _in_air(files["k1"][40 * FS:], 0.5, 1.0, 1, 1, 3)                           # began 40 s into the file
    m = matcher.match(rec, FS, cfg)
    assert m.id == "k1" and m.whole is False
    assert m.start_s == pytest.approx(0.5 - 40.0, abs=0.004)


def test_files_that_share_sound_are_candidates_and_the_key_that_decodes_decides(tmp_path):
    from wcode import receiver

    a = _whistles(7, seconds=60.0)
    b = a.copy()
    b[50 * FS:] = _whistles(8, seconds=60.0)[50 * FS:]                               # the same first 50 s, as real stretches can be
    cfg = ik.default_config()
    matcher = ik.Matcher({k: ik.features(v, FS, cfg) for k, v in (("m01", a), ("m02", b), ("m03", _whistles(9, seconds=60.0)))})
    rec = _in_air(b, 1.0, 1.0, 1, 1, 4)
    mt = matcher.match(rec, FS, cfg)
    assert mt.id is None and mt.best == "m02" and [c[0] for c in mt.candidates] == ["m02", "m01"]
    path = tmp_path / "rec.wav"
    sf.write(str(path), rec, FS, subtype="FLOAT")
    kit = {"messages": [{"id": i, "role": "2 m", "text": f"TEXT {i}", "key": f"k-{i}", "lead_in_s": 0.5} for i in ("m01", "m02", "m03")]}
    keys = []

    class Rx:                                   # only m01's key reads a message here: decoding, not the spectrogram, decides
        def listen(self, x, fs, key):
            keys.append(key)
            ok = key == "k-m01"
            return receiver.Reception(ok, "done" if ok else "header", "", text="TEXT m01" if ok else None), []

    row = ik.score_one(path, kit, matcher, Rx(), cfg)
    assert keys == ["k-m02", "k-m01", "k-m01" + ik.pe.WRONG_KEY_SUFFIX]
    assert row["id"] == "m01" and row["exact"] and row["match"]["by"] == "decoding"


# ---------------------------------------------------------------------------------------------- the page's recordings
def _job(web: Path, name: str, result: dict, audio: np.ndarray | None) -> None:
    d = web / name
    d.mkdir(parents=True)
    (d / "result.json").write_text(json.dumps(result), encoding="utf-8")
    if audio is not None:
        sf.write(str(d / "recording_play.wav"), audio, FS, subtype="PCM_16")


def test_only_new_microphone_recordings_are_collected_once_each(tmp_path):
    web, kit = tmp_path / "web", tmp_path / "kit"
    kit.mkdir()
    a = (0.1 * np.random.default_rng(0).standard_normal(FS)).astype(np.float32)
    b = (0.1 * np.random.default_rng(1).standard_normal(FS)).astype(np.float32)
    mic = {"kind": "decode", "source": "microphone.wav", "ok": False, "stage": "header", "text": None}
    _job(web, "wc_20261204T100000Z_aaaa01", mic, a)                                   # before the kit
    _job(web, "wc_20261204T120000Z_bbbb02", mic, a)
    _job(web, "wc_20261204T120100Z_cccc03", {**mic, "ok": True, "stage": "done"}, a)  # the same audio, read with another key
    _job(web, "wc_20261204T120200Z_dddd04", {**mic, "source": "m01_2m.wav"}, b)       # an uploaded file, not a recording
    _job(web, "wc_20261204T120300Z_eeee05", {"kind": "send"}, None)
    _job(web, "wc_20261204T120400Z_ffff06", mic, b)
    got = ik.collect_web(kit, "2026-12-04T11:00:00Z", web)
    assert [p.name for p in got] == ["wc_20261204T120000Z_bbbb02.wav", "wc_20261204T120400Z_ffff06.wav"]
    page = json.loads((kit / "recordings" / "wc_20261204T120000Z_bbbb02.page.json").read_text(encoding="utf-8"))
    assert page["stage"] == "header" and "text" not in page
    assert ik.collect_web(kit, "2026-12-04T11:00:00Z", web) == got                     # a second run copies nothing more


# ---------------------------------------------------------------------------------------------- summary and run sheet
def _row(i, role, exact=True, stage="done", wrong_text=False, whole=True, named=None):
    return {"recording": f"r{i}.wav", "id": i, "role": role, "exact": exact, "wrong_text": wrong_text, "wrong_key_accepted": False,
            "stage": stage, "levelled": False, "match": {"whole": whole}, "named_id": named}


def test_the_summary_counts_by_distance_and_names_what_is_missing_or_repeated():
    kit = {"messages": [{"id": m["id"], "role": m["role"]} for m in ik.messages()]}
    rows = [_row(f"m{i:02d}", "2 m") for i in range(1, 19)]
    rows += [_row("m19", "2 m", exact=False, stage="header"), _row("m19", "2 m", named="m19"), _row("m21", "1 m", whole=False, named="m22")]
    rows.append({**_row(None, None, exact=False, stage="not identified"), "match": {"whole": None}})
    s = ik.summarise(rows, kit)
    assert s["2 m"]["recordings"] == 20 and s["2 m"]["exact"] == 19 and s["2 m"]["failed_at"] == {"header": 1}
    assert s["2 m"]["missing"] == ["m20"] and s["2 m"]["repeated"] == ["m19"]
    assert s["1 m"]["not_whole"] == 1 and s["not_identified"] == 1 and s["name_mismatch"] == ["rm21.wav"]
    assert s["mark_A_for_comparison"]["met"] and not s["mark_A_for_comparison"]["complete"]


def test_the_run_sheet_lists_files_and_keys_but_no_texts():
    msgs = ik.messages()
    kit = {"kit": "t", "created_utc": "2026-12-04T00:00:00Z", "seed": ik.SEED, "ready": True,
           "messages": [{**m, "file": f"play/{ik.file_name(m)}", "duration_s": 120.0} for m in msgs]}
    sheet = ik.run_sheet(kit, {"codebook_sha256": "c" * 64, "git_commit": "a" * 40})
    assert all(m["key"] in sheet and ik.file_name(m) in sheet for m in msgs)
    assert not any(m["text"] in sheet for m in msgs)


# ---------------------------------------------------------------------------------------------- with the real sender
@pytest.mark.localdata
def test_a_small_kit_is_built_ready_and_its_own_file_scores_exact(cfg, tmp_path):
    from wcode import receiver, sender

    tx = sender.Sender(cfg)
    rx = receiver.Receiver(cfg, rhythm_bank=tx.bank)
    msgs = ik.messages()[:2]
    kit = ik.build(cfg, tmp_path / "k", msgs, tx, rx, log=lambda m: None)
    assert kit["ready"] and [m["key"] for m in kit["messages"]] == [m["key"] for m in msgs]
    peak = max(float(np.abs(ik.read_mono(tmp_path / "k" / m["file"])[0]).max()) for m in kit["messages"])
    assert peak == pytest.approx(cfg["web"]["play_peak"], abs=1e-3)
    assert not any(m["text"] in (tmp_path / "k" / "RUN_SHEET.md").read_text(encoding="utf-8") for m in msgs)
    matcher = ik.kit_matcher(tmp_path / "k", kit, cfg)
    row = ik.score_one(tmp_path / "k" / kit["messages"][1]["file"], kit, matcher, rx, cfg)
    assert row["id"] == "m01" and row["exact"] and not row["wrong_key_accepted"] and row["match"]["whole"]
    assert abs(row["frame_error_ms"]) < 20
