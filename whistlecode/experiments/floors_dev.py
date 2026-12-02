"""WC-R9 development (PLAN.md section 8.7, "Added 2026-12-02"): a stronger detector, and what limits the covertness score.

Encounter 214 only: campaign v2's encounter 276 is never touched here. Every score compares one side with the real whistles
of encounter 214 (all its recordings), under E7's limits, SNR bands and recording-disjoint halves, with two detectors:

- feat     E7's classifier: 14 hand-made features, gradient boosting (experiments/paper_covert.py);
- cnn      a small neural network on a spectrogram patch of the whistle, in dB above each bin's median level, so the steady
           colour of the sea is gone; its settings are fixed here before any run;
- context  the same network with the whistle and its 2nd and 3rd harmonics replaced by noise from the same patch: what is
           left is the background and the sounds around the whistle, so this is not the whistle's doing.
- whistle  (--only whistle) the reverse: only the whistle and its harmonics are left, the rest is noise drawn from the patch,
           so the background cannot be used. This is the network score to read as "what the whistle gives away".

Sides:

- real_191        real whistles of encounter 191 (40 recordings): two real encounters
- contours        real encounter-191 contours played by our sender in the data slots
- mixture         whole-mixture samples (tau 1, components by weight, no codebook), without wobble
- mixture_wobble  the same with real wobble
- v191            the current sender with recorded voices from encounter 191 only
- deployed        the current sender as it is (voices from encounters 191 and 214, so it shares material with the real side)
- contours_214    real encounter-214 contours played by our sender. It shares its shapes with the real side on purpose: only
                  our rendering and playing differ, so it measures those alone. It is a diagnosis and is never adopted
- random_halves   the reference's real whistles, half the recordings at random against the other half (several draws): 0.5 up
                  to sampling error, the check of the test itself. (An earlier check, even against odd recordings, scored
                  below 0.5 because neighbouring recordings resemble each other; score_halves.json keeps it.)

Every side can also be compared with real encounter-191 whistles (--ref 191): the encounter the model learned, and the only
comparison in which the sender's own material is the target.

    python whistlecode/experiments/floors_dev.py voices          # 191-only recorded voices (a few minutes)
    python whistlecode/experiments/floors_dev.py real 214 191
    python whistlecode/experiments/floors_dev.py coded contours mixture mixture_wobble v191 deployed contours_214
    python whistlecode/experiments/floors_dev.py score real_191 contours mixture mixture_wobble v191 deployed contours_214 random_halves
    python whistlecode/experiments/floors_dev.py score real_214 contours mixture mixture_wobble v191 deployed contours_214 random_halves --ref 191
    python whistlecode/experiments/floors_dev.py diagnose         # shape features alone, features in one SNR band, halves by time
    (--quick: 3 recordings and 1 message per SNR, into outputs/floors_dev_quick)

Results: whistlecode/outputs/floors_dev/ (gitignored): rows_<side>.pkl, score_<side>.json (score_vs191_<side>.json), voices_191.npz, record_<script>.json
(one lineage record per version of this script).
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import paper_covert as pc  # noqa: E402
import paper_eval as pe  # noqa: E402
import realism_score as rs  # noqa: E402
import shape_dev as sd  # noqa: E402
from wcode import channel, contour, detect, model, realism, sender  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

SEED = 20261202                     # [DECISION] WC-R9 development only; no other run uses it
ENCOUNTER = 214                     # [PLAN] 8.7: second-round development uses encounter 214 only
REAL_FILES_191 = 40                 # [DECISION] encounter 191 is about three times as dense in whistles as 214
MESSAGES_PER_SNR = 24               # [DECISION] twice EXP-021's
SPLITS = 5                          # [PLAN] as E7
PATCH_ROWS = (21, 213)              # [DECISION] 2-20 kHz in 93.75 Hz bins, first and last row of the patch
PATCH_FRAMES = 120                  # [DECISION] 0.64 s in 5.33 ms frames, centred on the whistle
HIDE_BINS, HIDE_FRAMES = 4, 2       # [DECISION] context control: cells this close to the whistle or a harmonic are replaced
CNN_EPOCHS, CNN_BATCH, CNN_LR = 25, 64, 1e-3   # [DECISION] fixed before any run
FINE_LO, FINE_HI, FINE_DB = 10.0, 30.0, 1.0     # [DECISION] fine matching: 1 dB bands over this range (as E7's 10-45, real whistles rarely exceed 30)
VARIANTS = ("contours", "mixture", "mixture_wobble", "v191", "deployed", "contours_214")
RANDOM_DRAWS = 4                    # [DECISION] random halvings of the recordings averaged by random_halves


def out_dir(quick: bool) -> Path:
    return PROJECT_ROOT / "whistlecode" / "outputs" / ("floors_dev_quick" if quick else "floors_dev")


# ---------------------------------------------------------------------------------------------- spectrogram patches
def patch(t: detect.Track, mag: np.ndarray, floor: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """(patch, the whistle's row in each patch frame or NaN): dB above each bin's median level, clipped to -10..40 dB and
    divided by 20, PATCH_FRAMES frames centred on the track. None when the patch does not fit in the recording."""
    n = len(t.freq_hz)
    first = int(round(t.start_s * realism.FS / realism.HOP))
    lo = first + n // 2 - PATCH_FRAMES // 2
    if lo < 0 or lo + PATCH_FRAMES > mag.shape[1]:
        return None
    a, b = PATCH_ROWS
    db = 20 * np.log10(np.maximum(mag[a:b + 1, lo:lo + PATCH_FRAMES], 1e-12) / floor[a:b + 1, None])
    rows = np.full(PATCH_FRAMES, np.nan)
    at = first - lo + np.arange(n)
    ok = (at >= 0) & (at < PATCH_FRAMES)
    rows[at[ok]] = np.asarray(t.freq_hz, dtype=np.float64)[ok] / realism.BIN_HZ - a
    return (np.clip(db, -10.0, 40.0) / 20.0).astype(np.float16), rows


def whistle_mask(shape: tuple, rows: np.ndarray) -> np.ndarray:
    """Cells within HIDE_BINS / HIDE_FRAMES of the whistle or its 2nd and 3rd harmonics."""
    mask = np.zeros(shape, dtype=bool)
    for k in (1, 2, 3):
        for f in np.flatnonzero(~np.isnan(rows)):
            row = int(round(k * (rows[f] + PATCH_ROWS[0]))) - PATCH_ROWS[0]
            if row - HIDE_BINS >= shape[0]:
                continue
            mask[max(0, row - HIDE_BINS):row + HIDE_BINS + 1, max(0, f - HIDE_FRAMES):f + HIDE_FRAMES + 1] = True
    return mask


def only_whistle(x: np.ndarray, rows: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The patch with everything except the whistle and its harmonics replaced by a shuffle of the other cells: the
    background's statistics stay, its structure and the sounds around the whistle go."""
    y = np.array(x, dtype=np.float32)
    keep = whistle_mask(y.shape, rows)
    rest = y[~keep]
    y[~keep] = rng.permutation(rest)
    return y


def hide_whistle(x: np.ndarray, rows: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The patch with the whistle and its 2nd and 3rd harmonics replaced by cells of the same row drawn from elsewhere in
    the patch, HIDE_FRAMES beyond its ends, so neither the whistle nor the hole it leaves can be read."""
    y = np.array(x, dtype=np.float32)
    mask = whistle_mask(y.shape, rows)
    for r in np.flatnonzero(mask.any(axis=1)):
        free = y[r, ~mask[r]]
        y[r, mask[r]] = rng.choice(free, int(mask[r].sum())) if len(free) else 0.0
    return y


def make_row(t: detect.Track, mag: np.ndarray, floor: np.ndarray, group: str) -> dict | None:
    got = rs.features(t, mag, floor)
    if got is None or not pc.in_range(t):
        return None
    p = patch(t, mag, floor)
    if p is None:
        return None
    return {"f": got[0], "snr": got[1], "group": group, "patch": p[0], "rows": p[1]}


# ---------------------------------------------------------------------------------------------- senders under test
def voices_191(cfg: dict, out: Path) -> dict:
    """Recorded voices of encounter 191 only (realism.build's voices, from its 363 recordings)."""
    path = out / "voices_191.npz"
    if path.exists():
        raise SystemExit(f"{path} exists; output files are never overwritten")
    jobs = [j for j in realism._jobs(cfg) if Path(j[0]).parent.name == "encounter_191_audio"]
    voices: list = []
    with ProcessPoolExecutor(max_workers=int(cfg["realism"]["workers"])) as pool:
        for got in pool.map(realism._process_recording, jobs, chunksize=4):
            voices += got["voices"]
    if not voices:
        raise SystemExit("no clean voices in encounter 191")
    out.mkdir(parents=True, exist_ok=True)
    np.savez(path, env_db=np.stack([v[0] for v in voices]).astype(np.float32), h2_db=np.stack([v[1] for v in voices]).astype(np.float32),
             h3_db=np.stack([v[2] for v in voices]).astype(np.float32), steady=np.array([v[3] for v in voices]))
    return {"recordings": len(jobs), "voices": len(voices), "steady": int(sum(v[3] for v in voices))}


def library_191(base: sender.Sender, out: Path) -> realism.Library:
    z = np.load(out / "voices_191.npz")
    return dataclasses.replace(base.library, env_db=z["env_db"], h2_db=z["h2_db"], h3_db=z["h3_db"], steady=z["steady"])


def in_limits(c: contour.Contour, cfg: dict) -> bool:
    d_lo, d_hi = cfg["codebook"]["duration_ms"]
    s_lo, s_hi = cfg["codebook"]["span_hz"]
    return d_lo <= c.duration_ms <= d_hi and s_lo <= c.span_hz <= s_hi


class MixtureSender(sender.Sender):
    """The deployed sender whose data shapes are samples of the whole Gaussian mixture (no codebook, no self-check); only
    shapes outside the codebook's length and span limits are drawn again."""

    def __init__(self, cfg: dict, base: sender.Sender, library: realism.Library):
        super().__init__(cfg, rhythm_bank=base.bank, library=library)
        g = model.load_gmm(cfg)
        self.weights = g.weights / g.weights.sum()
        self.mix_means = g.means
        self.mix_chols = np.linalg.cholesky(g.covariances)
        self.tried = self.kept = 0

    def _shapes(self, idx: np.ndarray, tau: float, rng: np.random.Generator):
        n = len(idx)
        out: list = [None] * n
        redraws = np.zeros(n, dtype=np.int64)
        pending = list(range(n))
        gap_max, thr = int(self.cfg["codebook"]["max_gap_cols"]), float(self.cfg["synth"]["contour_threshold"])
        while pending:
            comp = rng.choice(len(self.weights), len(pending), p=self.weights)
            z = self.mix_means[comp] + np.einsum("nij,nj->ni", self.mix_chols[comp], rng.standard_normal((len(pending), self.mix_means.shape[1])))
            still = []
            for p, img in zip(pending, model.decode(self.vae, z, int(self.cfg["model"]["decode_batch"]))):
                c, gap = contour.from_image(img, self.pcfg, thr)
                c = self._vary(c, rng) if c is not None else None
                self.tried += 1
                if c is not None and gap <= gap_max and in_limits(c, self.cfg):
                    out[p] = c
                    self.kept += 1
                else:
                    redraws[p] += 1
                    still.append(p)
            pending = still
        return out, redraws, np.zeros(n, dtype=bool)


class ContourSender(sender.Sender):
    """The deployed sender whose data shapes are real encounter-191 contours in the codebook's limits (no codebook)."""

    def __init__(self, cfg: dict, base: sender.Sender, library: realism.Library, pool: list[contour.Contour]):
        super().__init__(cfg, rhythm_bank=base.bank, library=library)
        self.real_pool = pool
        self.tried = self.kept = 0

    def _shapes(self, idx: np.ndarray, tau: float, rng: np.random.Generator):
        picks = rng.choice(len(self.real_pool), len(idx))
        return [self.real_pool[int(i)] for i in picks], np.zeros(len(idx), dtype=np.int64), np.zeros(len(idx), dtype=bool)


def real_contours(cfg: dict, encounter: int = 191) -> list[contour.Contour]:
    """Real whistles of an encounter in the codebook's limits, well observed (as [realism] min_observed_fraction)."""
    z = np.load(PROJECT_ROOT / "preprocessed" / f"encounter_{encounter}" / "contours.npz")
    offsets, freq, observed, hop = z["offsets"], z["freq_hz"], z["observed_fraction"], float(z["frame_s"])
    out = []
    for i in np.flatnonzero(observed >= float(cfg["realism"]["min_observed_fraction"])).tolist():
        c = contour.from_track(freq[offsets[i]:offsets[i + 1]].astype(np.float64), hop)
        if c.n_frames >= 8 and in_limits(c, cfg):
            out.append(c)
    return out


def make_sender(name: str, cfg: dict, base: sender.Sender, out: Path) -> sender.Sender:
    if name == "deployed":
        return base
    lib = library_191(base, out)
    c = copy.deepcopy(cfg)
    if name == "v191":
        return sender.Sender(c, rhythm_bank=base.bank, library=lib)
    if name in ("contours", "contours_214"):
        c["realism"]["wobble_scale"] = 0.0                      # real contours already have their own wobble
        return ContourSender(c, base, lib, real_contours(c, 214 if name == "contours_214" else 191))
    if name == "mixture":
        c["realism"]["wobble_scale"] = 0.0
        return MixtureSender(c, base, lib)
    if name == "mixture_wobble":
        return MixtureSender(c, base, lib)
    raise SystemExit(f"unknown variant {name!r}")


# ---------------------------------------------------------------------------------------------- collection
def real_rows(encounter: int, det: detect.Detector, cfg: dict, pcfg, n_files: int | None, out: Path) -> list[dict]:
    """In-range real whistles of n_files recordings spread over the encounter (all of them when None). Encounter 191 is
    read into a cache of its own (its noise is never used as a channel)."""
    cfg = cfg if encounter == ENCOUNTER else copy.deepcopy(cfg)
    if encounter != ENCOUNTER:
        cfg["channel"]["noise_cache_dir"] = str(out / "cache_noise")
    files = channel.noise_files(encounter)
    picks = range(len(files)) if n_files is None else np.linspace(0, len(files) - 1, n_files).astype(int).tolist()
    rows = []
    for g, i in enumerate(picks):
        x = channel.load_noise(files[i], cfg, pcfg)
        mag, floor = rs.spectrum(x)
        for t in det.tracks(x, realism.FS):
            r = make_row(t, mag, floor, f"{encounter}-{g}")
            if r is not None:
                rows.append(r)
    return rows


def coded_rows(name: str, tx: sender.Sender, det: detect.Detector, cfg: dict, n_messages: int) -> list[dict]:
    """The data whistles of n_messages messages per SNR through encounter-214 noise, as the same detector picks them up."""
    rng = np.random.default_rng([SEED, 1])
    alphabet = np.array(list(cfg["format2"]["alphabet"]))
    rows = []
    for snr in rs.S["snr_db"]:
        for m in range(n_messages):
            text = "".join(rng.choice(alphabet, int(rs.S["message_chars"])))
            seed = int(rng.integers(2 ** 31))
            sent = tx.send(text, f"r9-{seed}", seed % 256)
            heard = channel.through_channel(sent.audio, sent.fs, snr, tx.pool, ENCOUNTER, seed, cfg, tx.pcfg)
            start = heard.offset_s + sent.lead_in_s
            tracks = det.tracks(heard.audio, heard.fs)
            t0 = np.array([t.start_s for t in tracks])
            fc = np.array([t.centre_hz for t in tracks])
            mag, floor = rs.spectrum(heard.audio)
            for d in sent.data:
                at = start + d.slot.start_s
                ok = np.where((t0 >= at - rs.S["slot_early_s"]) & (t0 <= at + rs.S["slot_late_s"])
                              & (np.abs(fc - d.fc_hz) <= rs.S["pitch_window_hz"]))[0]
                if len(ok):
                    r = make_row(tracks[int(ok[np.argmin(np.abs(t0[ok] - at))])], mag, floor, f"{name}-{snr:g}-{m}")
                    if r is not None:
                        rows.append(r)
    return rows


# ---------------------------------------------------------------------------------------------- the network
def cnn_scores(train: np.ndarray, y: np.ndarray, test: np.ndarray, seed: int) -> np.ndarray:
    """Train on patches (N, rows, frames) with labels y and return the test patches' scores (higher = label 1)."""
    import torch
    from torch import nn

    torch.manual_seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            c = (16, 32, 64, 64)
            layers, inp = [], 1
            for k, ch in enumerate(c):
                layers += [nn.Conv2d(inp, ch, 5 if k == 0 else 3, stride=2 if k == 0 else 1, padding=2 if k == 0 else 1),
                           nn.BatchNorm2d(ch), nn.ReLU()]
                if k:
                    layers.append(nn.MaxPool2d(2))
                inp = ch
            self.f = nn.Sequential(*layers)
            self.head = nn.Sequential(nn.Dropout(0.3), nn.Linear(2 * c[-1], 1))

        def forward(self, x):
            x = self.f(x)
            return self.head(torch.cat([x.mean((2, 3)), x.amax((2, 3))], dim=1))[:, 0]

    net = Net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=CNN_LR, weight_decay=1e-3)
    X = torch.from_numpy(train.astype(np.float32))[:, None]
    lab = torch.from_numpy(y.astype(np.float32))
    n = len(X)
    g = torch.Generator().manual_seed(seed)
    for _ in range(CNN_EPOCHS):
        net.train()
        for b in torch.split(torch.randperm(n, generator=g), CNN_BATCH):
            xb, yb = X[b].to(dev), lab[b].to(dev)
            shift = int(torch.randint(-8, 9, (1,), generator=g))            # small time shift, pitch shift and gain
            xb = torch.roll(xb, (shift, int(torch.randint(-3, 4, (1,), generator=g))), dims=(3, 2))
            xb = xb * (1 + 0.1 * torch.randn(len(b), 1, 1, 1, generator=g).to(dev)) + 0.05 * torch.randn(xb.shape, generator=g).to(dev)
            loss = nn.functional.binary_cross_entropy_with_logits(net(xb), yb)
            opt.zero_grad()
            loss.backward()
            opt.step()
    net.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(test), 256):
            out.append(net(torch.from_numpy(test[i:i + 256].astype(np.float32))[:, None].to(dev)).cpu().numpy())
    return np.concatenate(out)


# ---------------------------------------------------------------------------------------------- scoring
def split(rows: list[dict], test: set) -> tuple[list[dict], list[dict]]:
    return [r for r in rows if r["group"] not in test], [r for r in rows if r["group"] in test]


def matched(a: list[dict], b: list[dict], rng: np.random.Generator, fine: bool) -> tuple[list[dict], np.ndarray]:
    """E7's SNR matching (5 dB bands from 10 dB), or with fine=True equal numbers in every FINE_DB band: our whistles are
    louder than the real ones, so E7's bands leave a loudness difference inside each band."""
    if not fine:
        return sd._matched(a, b, rng)
    ra, rb = (np.array([r["snr"] for r in side]) for side in (a, b))
    rows, y = [], []
    for lo in np.arange(FINE_LO, FINE_HI, FINE_DB):
        ia, ib = (np.flatnonzero((v >= lo) & (v < lo + FINE_DB)) for v in (ra, rb))
        n = min(len(ia), len(ib))
        if n:
            rows += [a[int(i)] for i in rng.choice(ia, n, replace=False)] + [b[int(i)] for i in rng.choice(ib, n, replace=False)]
            y += [0] * n + [1] * n
    return rows, np.array(y)


def patches_of(rows: list[dict], kind: str, rng: np.random.Generator) -> np.ndarray:
    if kind == "cnn":
        return np.stack([r["patch"].astype(np.float32) for r in rows])
    change = only_whistle if kind == "whistle" else hide_whistle
    return np.stack([change(r["patch"], r["rows"], rng) for r in rows])


def score_kind(real: list[dict], other: list[dict], kind: str, splits: int = SPLITS, fine: bool = False, cols: list[int] | None = None) -> dict:
    """AUC of telling `other` from `real` under E7's conditions: SNR bands equal, whole recordings and messages held out."""
    aucs, n_test = [], 0
    for s in range(splits):
        rng = np.random.default_rng(SEED + s)
        tr_sides, te_sides = [], []
        for side in (real, other):
            groups = sorted({r["group"] for r in side})
            tr, te = split(side, set(rng.permutation(groups)[:len(groups) // 2].tolist()))
            tr_sides.append(tr)
            te_sides.append(te)
        train, ytr = matched(*tr_sides, rng, fine)
        test, yte = matched(*te_sides, rng, fine)
        if kind == "feat":
            pick = cols if cols is not None else list(range(len(rs.FEATURES)))
            Xtr, Xte = (np.array([[r["f"][j] for j in pick] for r in rows], dtype=np.float64) for rows in (train, test))
            p = HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.08, random_state=s).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
        else:
            p = cnn_scores(patches_of(train, kind, rng), ytr, patches_of(test, kind, rng), s)
        aucs.append(float(roc_auc_score(yte, p)))
        n_test = int(len(yte))
    return {"auc": round(float(np.mean(aucs)), 4), "spread": round(float(np.std(aucs)), 4), "splits": [round(a, 4) for a in aucs],
            "test_whistles": n_test}


def random_halves(real: list[dict], rng: np.random.Generator) -> tuple[list[dict], list[dict]]:
    """Real whistles of a random half of the recordings against the other half, as two sides with disjoint groups."""
    groups = sorted({r["group"] for r in real})
    first = set(rng.permutation(groups)[:len(groups) // 2].tolist())
    return [r for r in real if r["group"] in first], [{**r, "group": "other-" + r["group"]} for r in real if r["group"] not in first]


def score_random_halves(real: list[dict], kind: str, fine: bool = False) -> dict:
    """The test on two random halves of the same recordings, RANDOM_DRAWS times: its own error, in AUC around 0.5."""
    got = [score_kind(*random_halves(real, np.random.default_rng([SEED, 7, d])), kind, splits=3, fine=fine) for d in range(RANDOM_DRAWS)]
    aucs = [a for g in got for a in g["splits"]]
    return {"auc": round(float(np.mean(aucs)), 4), "spread": round(float(np.std([g["auc"] for g in got])), 4),
            "splits": [round(a, 4) for a in aucs], "test_whistles": got[0]["test_whistles"]}


SHAPE_COLS = list(range(8))         # E7's shape features: duration to curve fit error (no loudness, no harmonics)
DIAG_SIDES = ("real_191", "contours_214", "contours", "mixture_wobble", "deployed")
DIAG_SNR_DB = (14.0, 16.0)          # [DECISION] the band in which the sides' features are compared, real 214 whistles' own level


def halves_by_time(real: list[dict]) -> tuple[list[dict], list[dict]]:
    """The encounter's real whistles of the earlier half of its recordings against the later half (recordings are in time order)."""
    ids = sorted({int(r["group"].split("-")[1]) for r in real})
    middle = float(np.median(ids))
    return ([r for r in real if int(r["group"].split("-")[1]) < middle],
            [{**r, "group": "later-" + r["group"]} for r in real if int(r["group"].split("-")[1]) >= middle])


def diagnose(out: Path) -> dict:
    """Why the sides differ from real encounter-214 whistles: shape features alone, the features in one SNR band, and the same
    test on the encounter's own halves by time."""
    real = _load(out / "rows_real_214.pkl")["rows"]
    res: dict = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "shape_columns": [rs.FEATURES[j] for j in SHAPE_COLS],
                 "snr_band_db": DIAG_SNR_DB, "shape_only_fine": {}, "features_in_band": {}}
    sides = {"real_214": real}
    for name in DIAG_SIDES:
        rows = _load(out / f"rows_{name}.pkl")["rows"]
        sides[name] = [{**r, "group": "o-" + r["group"]} for r in rows] if name.startswith("real_") else rows
        res["shape_only_fine"][name] = score_kind(real, sides[name], "feat", fine=True, cols=SHAPE_COLS)
    res["halves_by_time"] = score_kind(*halves_by_time(real), "feat")
    lo, hi = DIAG_SNR_DB
    for name, rows in sides.items():
        band = [r for r in rows if lo <= r["snr"] < hi]
        res["features_in_band"][name] = {"whistles": len(band), **{rs.FEATURES[j]: round(float(np.median([r["f"][j] for r in band])), 2)
                                                                   for j in range(len(rs.FEATURES))}}
    res["snr_median_db"] = {name: round(float(np.median([r["snr"] for r in rows])), 1) for name, rows in sides.items()}
    return res


# ---------------------------------------------------------------------------------------------- commands
def _save(obj, path: Path) -> None:
    if path.exists():
        raise SystemExit(f"{path} exists; output files are never overwritten (delete it by hand to redo)")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(obj, f)


def _load(path: Path):
    with open(path, "rb") as f:
        return pickle.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("voices", "real", "coded", "score", "diagnose"))
    ap.add_argument("names", nargs="*", default=[])
    ap.add_argument("--ref", type=int, choices=(214, 191), default=214, help="score: the real whistles compared with")
    ap.add_argument("--only", choices=("whistle",), default=None, help="score: only the whistle-only network, in its own file")
    ap.add_argument("--fine", action="store_true", help="score: match signal-to-noise in 1 dB bands (reported beside E7's 5 dB)")
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    out = out_dir(args.quick)
    cfg = default_config()
    rs.S["seed"] = SEED                                          # sd._matched reads the SNR bands of rs.S; the seed is this script's
    t_all = time.perf_counter()

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t_all) / 60:.1f} min]", flush=True)

    if args.command == "voices":
        info = voices_191(cfg, out)
        note(f"voices_191: {info}")
        return 0
    if args.command == "real":
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        n = {214: 3 if args.quick else None, 191: 3 if args.quick else REAL_FILES_191}
        for enc in (int(e) for e in args.names):
            rows = real_rows(enc, det, cfg, base.pcfg, n[enc], out)
            _save({"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "encounter": enc, "rows": rows}, out / f"rows_real_{enc}.pkl")
            note(f"real_{enc}: {len(rows)} in-range whistles from {'all' if n[enc] is None else n[enc]} recordings")
        return 0
    if args.command == "coded":
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        out.mkdir(parents=True, exist_ok=True)
        script = pe._sha256(Path(__file__).resolve())
        record = out / f"record_{script[:8]}.json"                # one lineage record per version of this script
        if not record.exists():
            rec = pe.frozen_record(cfg, base)
            rec.update(seed=SEED, script_sha256=script)
            record.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        for name in args.names:
            tx = make_sender(name, cfg, base, out)
            rows = coded_rows(name, tx, det, tx.cfg, 1 if args.quick else MESSAGES_PER_SNR)
            extra = {}
            if hasattr(tx, "tried"):
                extra = {"shapes_tried": tx.tried, "shapes_kept": tx.kept}
            _save({"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": name, "codebook_sha256": tx.codebook_sha256,
                   "script_sha256": script, **extra, "rows": rows}, out / f"rows_{name}.pkl")
            note(f"{name}: {len(rows)} data whistles" + (f"; {tx.kept}/{tx.tried} drawn shapes in limits" if extra and tx.tried else ""))
        return 0
    if args.command == "diagnose":
        path = out / "diagnostics.json"
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten")
        res = diagnose(out)
        path.write_text(json.dumps(res, indent=1), encoding="utf-8")
        for name, r in res["shape_only_fine"].items():
            print(f"shape features alone, {name}: {r['auc']:.3f} +/- {r['spread']:.3f}")
        print(f"real 214, earlier against later half: {res['halves_by_time']['auc']:.3f}; SNR medians {res['snr_median_db']}")
        return 0
    real = _load(out / f"rows_real_{args.ref}.pkl")["rows"]
    tag = "" if args.ref == ENCOUNTER else "vs191_"
    kinds = ("whistle",) if args.only else ("feat", "cnn", "context")
    for name in args.names:
        path = out / f"score_{tag}{name}{'_whistle' if args.only else ''}{'_fine' if args.fine else ''}.json"
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten")
        if name == "random_halves":
            res = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "side": name, "reference": args.ref, "real": len(real),
                   "other": len(real), "draws": RANDOM_DRAWS, **{kind: score_random_halves(real, kind, args.fine) for kind in kinds}}
        else:
            other = _load(out / f"rows_{name}.pkl")["rows"]
            if name.startswith("real_"):
                other = [{**r, "group": "o-" + r["group"]} for r in other]
            res = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "side": name, "reference": args.ref, "real": len(real),
                   "other": len(other), **{kind: score_kind(real, other, kind, fine=args.fine) for kind in kinds}}
        path.write_text(json.dumps(res, indent=1), encoding="utf-8")
        note(f"{name} (ref {args.ref}): {res['other']} against {res['real']} real | "
             + " | ".join(f"{k} {res[k]['auc']:.3f} +/- {res[k]['spread']:.3f}" for k in kinds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
