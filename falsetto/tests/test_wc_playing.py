"""experiments/playing_dev.py (WC-R15): cutting a real whistle out, the pool sender, and the split of the recordings."""
import sys
from pathlib import Path

import numpy as np

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC / "experiments"))

import playing_dev as pd  # noqa: E402

from wcode import detect, realism, synth  # noqa: E402

FS, HOP = realism.FS, realism.HOP


def tone_in_noise(f_hz=8000.0, start_frame=100, n_frames=40, amp=0.5, noise=0.01, seed=0):
    rng = np.random.default_rng(seed)
    x = noise * rng.standard_normal(FS * 2)
    s0 = start_frame * HOP
    k = np.arange(n_frames * HOP)
    x[s0:s0 + len(k)] += amp * np.cos(2 * np.pi * f_hz * k / FS)
    track = detect.Track(start_frame * HOP / FS, np.full(n_frames, f_hz), HOP / FS)
    return x, track, s0, len(k)


def test_cut_out_keeps_the_whistle_scaled_to_unit_amplitude_and_drops_the_noise():
    x, t, s0, n = tone_in_noise()
    z = pd.stft(x)
    y = pd.cut_out(z, np.median(np.abs(z), axis=1), t)
    assert y is not None
    middle = slice(HOP * 4, n - HOP * 4)
    clean = np.cos(2 * np.pi * 8000.0 * np.arange(n) / FS)
    assert np.corrcoef(y[middle], clean[middle])[0, 1] > 0.98
    assert 0.9 < np.median(np.abs(y[middle])) / np.median(np.abs(clean[middle])) < 1.1      # fundamental amplitude 1
    tail = y[n + (pd.TAIL_FRAMES + 2) * HOP:]
    assert len(tail) == 0 or np.abs(tail).max() < 0.05                                       # nothing far past the end


def test_cut_out_refuses_a_whistle_at_the_recording_edge():
    x, t, _, _ = tone_in_noise(start_frame=1)
    z = pd.stft(x)
    assert pd.cut_out(z, np.median(np.abs(z), axis=1), t) is None


def test_halves_split_every_recording_once():
    src, ref = pd.halves(124)
    assert len(src) == len(ref) == 62 and not src & ref and src | ref == set(range(124))
    assert pd.halves(124) == (src, ref)


def item(fc=8000.0, n=40):
    f = fc + 300 * np.sin(np.linspace(0, 3, n)) + np.random.default_rng(1).normal(0, 20, n)
    return {"freq_hz": f.astype(np.float32), "hop_s": HOP / FS, "fc": fc, "audio": np.ones(10, np.float32)}


def test_pool_sender_plays_the_pool_in_order_and_stops_when_it_runs_out():
    s = object.__new__(pd.PoolSender)
    s.source, s.version, s.cursor = [item(7000.0 + i) for i in range(5)], "synth", 0
    shapes, _, _ = s._shapes(np.zeros(3, dtype=int), 0.5, np.random.default_rng(0))
    assert [c.pool_index for c in shapes] == [0, 1, 2] and [c.fc for c in shapes] == [7000.0, 7001.0, 7002.0]
    assert all(c.audio is None for c in shapes)
    try:
        s._shapes(np.zeros(3, dtype=int), 0.5, np.random.default_rng(0))
        raise AssertionError("expected PoolEmpty")
    except pd.PoolEmpty:
        assert s.cursor == 3                                                                  # nothing consumed by the failed try


def test_versions_differ_only_in_how_the_whistle_is_made():
    it = item()
    plain, rough, cut = (pd.played_contour(it, 7, v) for v in ("synth", "synth_rough", "transplant"))
    assert cut.audio is it["audio"] and plain.audio is None and rough.audio is None
    x = np.arange(len(plain.offset_hz)) / len(plain.offset_hz)
    dev = lambda c: np.std(c.offset_hz - np.polyval(np.polyfit(x, c.offset_hz, 3), x))
    assert abs(dev(rough) / dev(plain) - pd.ROUGH) < 0.01


def test_send_plays_pool_whistles_at_their_own_pitch_and_restores_the_synthesizer(monkeypatch):
    seen = []
    monkeypatch.setattr(synth, "voiced_whistle", lambda c, fc, *a, **k: seen.append(fc) or np.zeros(4))
    original = synth.voiced_whistle
    s = object.__new__(pd.PoolSender)

    def fake_send(self, *a, **k):
        synth.voiced_whistle(pd.played_contour(item(6500.0), 0, "synth"), 9000.0)
        synth.voiced_whistle(pd.played_contour(item(6500.0), 0, "transplant"), 9000.0)
        return "sent"

    monkeypatch.setattr(pd.sender.Sender, "send", fake_send)
    assert s.send("HI", "k") == "sent"
    assert seen == [6500.0] and synth.voiced_whistle is original                           # transplant bypasses synthesis
