"""WC-R15 fourth step (PLAN.md section 8.7, "Added 2026-12-03 (WC-R15, fourth step)"): do pitch jitter and the natural loudness
fade make our synthesis harder to tell from real whistles?

Encounter 214 only. Each variant plays EXP-031's pool (real encounter-214 contours) in the same slots of the same messages and
noise, all through the simulated sea, with `[realism] jitter_hz` and `data_voices` set as named. Every variant is scored against
the quiet reference whistles of EXP-032 (and against all of them) with the whistle-only network and E7's features, at 1 dB
SNR matching. `base` (both options off) must reproduce EXP-031's `synth_sea` rows exactly.

The variant chosen by the rule set beforehand (`choose`) then meets the sender rule of 8.7 on the deployed sender (`adopt`):
experiments/shape_dev.py's messages, real whistles and E7 scoring, against the deployed sender's 0.872 and 49 of 50.

    python whistlecode/experiments/fix_dev.py coded base j5 j10 all j5_all j10_all
    python whistlecode/experiments/fix_dev.py score base j5 j10 all j5_all j10_all
    python whistlecode/experiments/fix_dev.py choose
    python whistlecode/experiments/fix_dev.py adopt <variant>

Results: whistlecode/outputs/fix_dev/ (gitignored): rows_<variant>.pkl, score_<variant>.json, choice.json, adopt_<variant>.json,
record_<script>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC))
sys.path.insert(0, str(WC / "experiments"))

import floors_dev as fd  # noqa: E402
import paper_eval as pe  # noqa: E402
import playing_dev as pd  # noqa: E402
import realism_score as rs  # noqa: E402
import shape_dev as sd  # noqa: E402
from wcode import detect, sender  # noqa: E402
from wcode.config import PROJECT_ROOT, default_config  # noqa: E402

VARIANTS = {"base": (0.0, "steady"), "j5": (5.0, "steady"), "j10": (10.0, "steady"), "all": (0.0, "all"),
            "j5_all": (5.0, "all"), "j10_all": (10.0, "all")}          # (jitter_hz, data_voices), set in PLAN.md 8.7
BASELINE = {"whistle": 0.754, "feat": 0.623}                            # EXP-031's synth_sea against the quiet reference (EXP-032)
NEEDED_DROP, FEATURE_SLACK = 0.03, 0.03                                 # the choice rule of PLAN.md 8.7
ADOPT_AUC_DROP, ADOPT_MIN_EXACT = 0.03, 47                              # the sender rule of 8.7 against the deployed sender
OUT = PROJECT_ROOT / "whistlecode" / "outputs" / "fix_dev"
FIRST = PROJECT_ROOT / "whistlecode" / "outputs" / "playing_dev"
EDGES = PROJECT_ROOT / "whistlecode" / "outputs" / "edges_dev"
SHAPE = PROJECT_ROOT / "whistlecode" / "outputs" / "shape_dev"


def playing_config(cfg: dict, name: str, wobble: bool) -> dict:
    """cfg with the variant's playing options; wobble=False as EXP-031 (real contours carry their own)."""
    c = json.loads(json.dumps(cfg))
    c["realism"]["jitter_hz"], c["realism"]["data_voices"] = VARIANTS[name]
    if not wobble:
        c["realism"]["wobble_scale"] = 0.0
    return c


def same_rows(a: list[dict], b: list[dict]) -> bool:
    return len(a) == len(b) and all(x["group"] == y["group"] and x["pool_index"] == y["pool_index"] and np.allclose(x["f"], y["f"])
                                    and abs(x["snr"] - y["snr"]) < 1e-9 for x, y in zip(a, b))


def choose(scores: dict) -> dict:
    """The rule of PLAN.md 8.7: the lowest whistle-only score against the quiet reference, if at least NEEDED_DROP below the
    baseline and with features at most FEATURE_SLACK above the baseline's; otherwise none."""
    ok = {n: s for n, s in scores.items() if n != "base" and s["quiet"]["feat"]["auc"] <= BASELINE["feat"] + FEATURE_SLACK}
    if not ok:
        return {"chosen": None, "why": "no variant kept its features score within the slack"}
    best = min(ok, key=lambda n: ok[n]["quiet"]["whistle"]["auc"])
    drop = BASELINE["whistle"] - ok[best]["quiet"]["whistle"]["auc"]
    if drop < NEEDED_DROP:
        return {"chosen": None, "best": best, "drop": round(drop, 4), "why": f"the best variant is only {drop:.3f} below the baseline"}
    return {"chosen": best, "drop": round(drop, 4), "settings": dict(zip(("jitter_hz", "data_voices"), VARIANTS[best]))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("coded", "score", "choose", "adopt"))
    ap.add_argument("names", nargs="*", default=[])
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    cfg = default_config()
    rs.S["seed"] = pd.SEED
    t_all = time.perf_counter()
    stamp = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def note(m: str) -> None:
        print(f"{m} [{(time.perf_counter() - t_all) / 60:.1f} min]", flush=True)

    def refuse(path: Path) -> None:
        if path.exists():
            raise SystemExit(f"{path} exists; output files are never overwritten (delete it by hand to redo)")

    for n in args.names:
        if n not in VARIANTS:
            raise SystemExit(f"unknown variant {n!r}")
    script = pe._sha256(Path(__file__).resolve())
    if args.command in ("coded", "adopt"):
        det, base = detect.Detector(cfg), sender.Sender(cfg)
        OUT.mkdir(parents=True, exist_ok=True)
        record = OUT / f"record_{script[:8]}.json"
        if not record.exists():
            rec = pe.frozen_record(cfg, base)
            rec.update(seed=pd.SEED, script_sha256=script)
            record.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    if args.command == "coded":
        pool = fd._load(FIRST / "pool.pkl")["pool"]
        lib = fd.library_191(base, fd.out_dir(False))
        for n in args.names:
            refuse(OUT / f"rows_{n}.pkl")
            c = playing_config(cfg, n, wobble=False)
            tx = pd.PoolSender(c, base, lib, pool, "synth")
            rows, messages = pd.coded_rows("synth_sea", tx, det, c)          # "synth_sea": every message through the sea
            if n == "base" and not same_rows(rows, fd._load(FIRST / "rows_synth_sea.pkl")["rows"]):
                raise SystemExit("with both options off the sender no longer reproduces EXP-031's synth_sea rows; nothing is written")
            fd._save({"created_utc": stamp(), "variant": n, "settings": VARIANTS[n], "script_sha256": script, "messages": messages,
                      "rows": rows}, OUT / f"rows_{n}.pkl")
            note(f"{n}: {len(rows)} data whistles from {messages} messages" + (" (identical to EXP-031's synth_sea)" if n == "base" else ""))
        return 0
    if args.command == "score":
        halves = fd._load(EDGES / "rows_reference.pkl")
        refs = {"all": halves["reference"], "quiet": [r for r in halves["reference"] if r["quiet"]]}
        pool = fd._load(FIRST / "pool.pkl")["pool"]
        for n in args.names:
            path = OUT / f"score_{n}.json"
            refuse(path)
            rows = fd._load(OUT / f"rows_{n}.pkl")["rows"]
            res = {"created_utc": stamp(), "variant": n, "settings": VARIANTS[n], "script_sha256": script}
            for k, ref in refs.items():
                res[k] = {"reference": len(ref), "other": len(rows), **{kind: fd.score_kind(ref, rows, kind, fine=True) for kind in ("feat", "whistle")}}
            res["paired_medians"] = {name: {"source_real": round(float(np.median([pool[r["pool_index"]]["f"][j] for r in rows])), 2),
                                            n: round(float(np.median([r["f"][j] for r in rows])), 2)}
                                     for j, name in enumerate(rs.FEATURES)}
            path.write_text(json.dumps(res, indent=1), encoding="utf-8")
            note(f"{n}: quiet reference: whistle-only {res['quiet']['whistle']['auc']:.3f} +/- {res['quiet']['whistle']['spread']:.3f}, "
                 f"features {res['quiet']['feat']['auc']:.3f} | all: whistle-only {res['all']['whistle']['auc']:.3f}, features "
                 f"{res['all']['feat']['auc']:.3f} | roughness {res['paired_medians']['contour roughness']}, "
                 f"loudness tilt {res['paired_medians']['loudness tilt']}")
        return 0
    if args.command == "choose":
        refuse(OUT / "choice.json")
        scores = {n: json.loads((OUT / f"score_{n}.json").read_text(encoding="utf-8")) for n in VARIANTS if (OUT / f"score_{n}.json").exists()}
        res = {"created_utc": stamp(), "baseline": BASELINE, "rule": {"needed_drop": NEEDED_DROP, "feature_slack": FEATURE_SLACK},
               "quiet_scores": {n: {"whistle": s["quiet"]["whistle"]["auc"], "feat": s["quiet"]["feat"]["auc"]} for n, s in scores.items()},
               **choose(scores)}
        (OUT / "choice.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        note(f"choice: {res.get('chosen')} ({res.get('why') or res.get('settings')})")
        return 0
    if len(args.names) != 1:
        raise SystemExit("adopt takes one variant")
    n = args.names[0]
    path = OUT / f"adopt_{n}.json"
    refuse(path)
    rs.S["seed"] = sd.DEV_SEED                                               # shape_dev's messages, splits and real whistles
    c = playing_config(cfg, n, wobble=True)                                  # the deployed sender with the variant's options
    tx = sender.Sender(c, rhythm_bank=base.bank, library=base.library)
    real = fd._load(SHAPE / "real_214.pkl")["rows"]
    coded = sd.coded_rows(f"fix-{n}", tx, det, c)
    full = sd.score(real, coded, list(range(len(rs.FEATURES))))
    msgs = sd.message_check(f"fix-{n}", tx, c, det)
    deployed = json.loads((SHAPE / "score_adopted.json").read_text(encoding="utf-8"))
    deployed_msgs = json.loads((SHAPE / "messages_adopted.json").read_text(encoding="utf-8"))
    passed = (deployed["auc"] - full["auc"] >= ADOPT_AUC_DROP and msgs["exact"] >= ADOPT_MIN_EXACT and msgs["wrong_text"] == 0)
    res = {"created_utc": stamp(), "variant": n, "settings": VARIANTS[n], "script_sha256": script,
           "auc": full["auc"], "spread": full["spread"], "splits": full["splits"], "clues": full["clues"], "coded": len(coded), "real": len(real),
           "deployed_auc": deployed["auc"], "exact": msgs["exact"], "wrong_text": msgs["wrong_text"], "messages": msgs["messages"],
           "deployed_exact": deployed_msgs["exact"], "rule": {"auc_drop": ADOPT_AUC_DROP, "min_exact": ADOPT_MIN_EXACT}, "passed": passed}
    path.write_text(json.dumps(res, indent=1), encoding="utf-8")
    note(f"adopt {n}: AUC {full['auc']:.3f} (deployed {deployed['auc']:.3f}); {msgs['exact']}/{msgs['messages']} exact at 10 dB "
         f"(deployed {deployed_msgs['exact']}), wrong text {msgs['wrong_text']} -> {'PASSES' if passed else 'fails'} the sender rule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
