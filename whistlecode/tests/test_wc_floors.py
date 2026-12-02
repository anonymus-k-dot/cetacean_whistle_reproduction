"""experiments/floors_dev.py (WC-R9): the patches, the context control, the sides and the scoring."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC / "experiments"))

import floors_dev as fd  # noqa: E402

from wcode import contour, detect, realism  # noqa: E402

HOP = realism.HOP / realism.FS


def track(start_frame=200, n=60, bin_hz_row=80):
    """A flat whistle at patch row `bin_hz_row`, in a spectrogram with a loud ridge there and a quiet floor."""
    f0 = (bin_hz_row + fd.PATCH_ROWS[0]) * realism.BIN_HZ
    return detect.Track(start_frame * HOP, np.full(n, f0), HOP)


def spectrogram(n_frames=500, ridge=None):
    mag = np.ones((513, n_frames))
    if ridge is not None:
        row, lo, hi = ridge
        mag[row + fd.PATCH_ROWS[0], lo:hi] = 100.0
    return mag, np.median(mag, axis=1)


def test_patch_puts_the_whistle_on_the_row_of_its_frequency():
    t = track()
    mag, floor = spectrogram(ridge=(80, 200, 260))
    x, rows = fd.patch(t, mag, floor)
    assert x.shape == (fd.PATCH_ROWS[1] - fd.PATCH_ROWS[0] + 1, fd.PATCH_FRAMES)
    frames = np.flatnonzero(~np.isnan(rows))
    assert len(frames) == 60 and np.allclose(rows[frames], 80)
    assert float(x[80, frames[30]]) > 1.5 and abs(float(x[100, frames[30]])) < 0.1      # 40 dB ridge; floor near 0 dB


def test_patch_is_refused_when_the_window_leaves_the_recording():
    mag, floor = spectrogram(n_frames=150)
    assert fd.patch(track(start_frame=0), mag, floor) is None


def test_hide_whistle_removes_the_ridge_and_leaves_the_rest():
    t = track()
    mag, floor = spectrogram(ridge=(80, 200, 260))
    x, rows = fd.patch(t, mag, floor)
    y = fd.hide_whistle(x, rows, np.random.default_rng(0))
    frames = np.flatnonzero(~np.isnan(rows))
    assert float(y[80, frames].max()) < 0.5                                  # the ridge is gone
    far = np.ones(y.shape[1], dtype=bool)
    far[max(0, frames.min() - 12):frames.max() + 13] = False
    assert np.array_equal(y[:, far], x[:, far].astype(np.float32))           # nothing beyond the hidden whistle changed


def test_only_whistle_keeps_the_ridge_and_shuffles_the_rest():
    t = track()
    mag, floor = spectrogram(ridge=(80, 200, 260))
    mag[120, 100:150] = 300.0                                                # a louder sound elsewhere in the patch
    x, rows = fd.patch(t, mag, floor)
    y = fd.only_whistle(x, rows, np.random.default_rng(0))
    frames = np.flatnonzero(~np.isnan(rows))
    assert np.allclose(y[80, frames], x[80, frames], atol=1e-3)
    keep = fd.whistle_mask(y.shape, rows)
    assert np.allclose(np.sort(y[~keep]), np.sort(x[~keep].astype(np.float32)))      # same cells, new places


def test_fine_matching_gives_both_sides_the_same_snr_spread():
    rng = np.random.default_rng(0)
    a = [{"snr": float(v), "group": "a"} for v in rng.uniform(11, 14, 300)]
    b = [{"snr": float(v), "group": "b"} for v in rng.uniform(13, 18, 300)]
    rows, y = fd.matched(a, b, rng, fine=True)
    sa = np.array([r["snr"] for r, k in zip(rows, y) if k == 0])
    sb = np.array([r["snr"] for r, k in zip(rows, y) if k == 1])
    assert len(sa) == len(sb) and abs(sa.mean() - sb.mean()) < 1.0 and sb.max() < 14.1      # only the overlap, in 1 dB bands


def test_halves_by_time_split_at_the_middle_recording():
    real = [{"group": f"214-{i}"} for i in range(6)]
    a, b = fd.halves_by_time(real)
    assert {r["group"] for r in a} == {"214-0", "214-1", "214-2"}
    assert {r["group"] for r in b} == {"later-214-3", "later-214-4", "later-214-5"}


def test_split_keeps_whole_groups_apart():
    rows = [{"group": f"g{i}"} for i in range(10) for _ in range(3)]
    train, test = fd.split(rows, {"g0", "g1"})
    assert {r["group"] for r in test} == {"g0", "g1"} and not {r["group"] for r in train} & {"g0", "g1"}


def test_random_halves_are_disjoint_recordings():
    real = [{"group": f"214-{i}"} for i in range(6) for _ in range(2)]
    a, b = fd.random_halves(real, np.random.default_rng(0))
    ga, gb = {r["group"] for r in a}, {r["group"].removeprefix("other-") for r in b}
    assert len(ga) == len(gb) == 3 and not ga & gb and ga | gb == {f"214-{i}" for i in range(6)}
    assert len(a) == len(b) == 6


def test_contour_sender_uses_only_the_real_pool():
    pool = [contour.Contour(np.linspace(-300, 300, 40 + i), HOP) for i in range(5)]
    s = object.__new__(fd.ContourSender)
    s.real_pool = pool
    shapes, redraws, fell = s._shapes(np.zeros(50, dtype=int), 0.5, np.random.default_rng(0))
    assert len(shapes) == 50 and all(any(c is p for p in pool) for c in shapes)
    assert not redraws.any() and not fell.any()


def test_limits_drop_shapes_outside_the_codebook_range():
    cfg = {"codebook": {"duration_ms": [100.0, 450.0], "span_hz": [300.0, 5000.0]}}
    good = contour.Contour(np.linspace(-300, 300, 40), HOP)
    assert fd.in_limits(good, cfg)
    assert not fd.in_limits(contour.Contour(np.linspace(-300, 300, 10), HOP), cfg)      # 53 ms
    assert not fd.in_limits(contour.Contour(np.linspace(-50, 50, 40), HOP), cfg)        # 100 Hz span


def test_mixture_sender_draws_again_until_a_shape_is_in_limits(monkeypatch):
    """Shapes outside the limits are replaced, and the counts say how many were drawn."""
    good = contour.Contour(np.linspace(-300, 300, 40), HOP)
    bad = contour.Contour(np.linspace(-300, 300, 5), HOP)
    answers = iter([bad, good] * 40)
    monkeypatch.setattr(fd.contour, "from_image", lambda img, pcfg, thr: (next(answers), 0))
    monkeypatch.setattr(fd.model, "decode", lambda vae, z, batch: np.zeros((len(z), 1)))
    s = object.__new__(fd.MixtureSender)
    s.cfg = {"codebook": {"duration_ms": [100.0, 450.0], "span_hz": [300.0, 5000.0], "max_gap_cols": 3},
             "synth": {"contour_threshold": 0.05}, "model": {"decode_batch": 8}}
    s.weights, s.mix_means, s.mix_chols = np.ones(4) / 4, np.zeros((4, 3)), np.tile(np.eye(3), (4, 1, 1))
    s._vae, s.pcfg, s.wobble = SimpleNamespace(), None, None
    s.tried = s.kept = 0
    shapes, _, _ = s._shapes(np.zeros(6, dtype=int), 0.5, np.random.default_rng(0))
    assert len(shapes) == 6 and all(c is good for c in shapes)
    assert s.kept == 6 and s.tried >= 2 * s.kept - 1


def test_network_separates_patches_that_differ_and_not_patches_that_do_not():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("needs a GPU to stay quick")
    rng = np.random.default_rng(0)
    n = 80
    base = rng.standard_normal((2 * n, 193, 120)).astype(np.float32) * 0.1
    y = np.tile([0, 1], n)
    marked = base.copy()
    marked[y == 1, 60:64, 40:80] += 1.0
    different = fd.cnn_scores(marked[:n], y[:n], marked[n:], 0)
    assert fd.roc_auc_score(y[n:], different) > 0.95
    same = fd.cnn_scores(base[:n], y[:n], base[n:], 0)
    assert 0.2 < fd.roc_auc_score(y[n:], same) < 0.8
