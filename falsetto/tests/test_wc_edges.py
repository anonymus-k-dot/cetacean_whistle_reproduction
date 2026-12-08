"""experiments/edges_dev.py (WC-R15, second step): wide cuts, cleaning in place, and the quiet-gap rule."""
import sys
from pathlib import Path

import numpy as np

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC / "experiments"))

import edges_dev as ed  # noqa: E402
import playing_dev as pd  # noqa: E402

from wcode import detect, realism  # noqa: E402

FS, HOP = realism.FS, realism.HOP


def recording(onset_frames=6, start_frame=100, n_frames=40, f_hz=8000.0, amp=0.5, noise=0.01, seed=0):
    """A tone that really starts `onset_frames` before the frame its track starts at, fading in over them."""
    rng = np.random.default_rng(seed)
    x = noise * rng.standard_normal(FS * 2)
    s0 = (start_frame - onset_frames) * HOP
    n = (n_frames + onset_frames) * HOP
    env = np.ones(n)
    env[:onset_frames * HOP] = np.linspace(0, 1, onset_frames * HOP)
    x[s0:s0 + n] += amp * env * np.cos(2 * np.pi * f_hz * np.arange(n) / FS)
    return x, detect.Track(start_frame * HOP / FS, np.full(n_frames, f_hz), HOP / FS)


def test_wide_cut_keeps_the_onset_the_tracker_missed():
    x, t = recording()
    z = pd.stft(x)
    floor = np.median(np.abs(z), axis=1)
    narrow, wide = pd.cut_out(z, floor, t), ed.wide_cut(z, floor, t)
    assert len(wide) == len(narrow) + 2 * ed.WIDE_FRAMES * HOP
    onset = wide[:ed.WIDE_FRAMES * HOP]
    assert np.abs(onset[-2 * HOP:]).max() > 0.3                   # the fading-in whistle before the tracked start is there
    assert np.abs(onset[:HOP]).max() < 0.1                         # and the cut fades in from nothing


def test_wide_cut_refuses_exactly_where_the_narrow_cut_does():
    x, t = recording(start_frame=1, onset_frames=0)
    z = pd.stft(x)
    floor = np.median(np.abs(z), axis=1)
    assert pd.cut_out(z, floor, t) is None and ed.wide_cut(z, floor, t) is None
    x, t = recording(start_frame=4, onset_frames=0)                # room for the narrow cut, not for a full wide one
    z = pd.stft(x)
    floor = np.median(np.abs(z), axis=1)
    assert pd.cut_out(z, floor, t) is not None and ed.wide_cut(z, floor, t) is not None


def test_raw_cut_keeps_the_noise_the_cleaned_cut_removes():
    x, t = recording(onset_frames=0, noise=0.05)
    z = pd.stft(x)
    cleaned, raw = pd.cut_out(z, np.median(np.abs(z), axis=1), t), ed.raw_cut(z, t)
    assert len(raw) == len(cleaned)
    middle = slice(10 * HOP, 30 * HOP)
    assert np.corrcoef(raw[middle], cleaned[middle])[0, 1] > 0.95              # the same whistle ...
    tail = slice(len(raw) - 3 * HOP, len(raw) - HOP)                           # ... and in its echo tail, where the
    assert np.std(raw[tail]) > 2 * np.std(cleaned[tail])                       # cleaned cut keeps little, the raw one its noise


def test_clean_in_place_changes_only_the_whistle_cells():
    x, t = recording(onset_frames=0)
    y = ed.clean_in_place(x, [t])
    assert len(y) == len(x)
    far = slice(int(0.8 * FS), int(1.6 * FS))                      # well after the whistle: untouched
    assert np.abs(y[far] - x[far]).max() < 1e-4
    middle = slice(110 * HOP, 130 * HOP)                           # inside the whistle: the tone stays
    assert np.corrcoef(y[middle], x[middle])[0, 1] > 0.99


def test_quiet_gap_follows_the_bank_rule():
    cfg = {"bank": {"slot_early_s": 0.06, "slot_late_s": 0.15}}
    starts = np.array([1.0, 1.10, 1.95, 2.0, 4.0])
    # 1.0: another starts 0.10 s after it; 1.10: the one 0.10 s before is outside the 0.06 s before it; 1.95 and 2.0 start
    # 0.05 s apart, inside both windows; 4.0 is alone
    assert [ed.quiet(starts, i, cfg) for i in range(5)] == [False, True, False, False, True]
