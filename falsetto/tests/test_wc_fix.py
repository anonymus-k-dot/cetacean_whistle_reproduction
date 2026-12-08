"""experiments/fix_dev.py (WC-R15, fourth step): the choice rule and the variant settings."""
import sys
from pathlib import Path

WC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WC / "experiments"))

import fix_dev as fx  # noqa: E402


def scores(**variants):
    return {n: {"quiet": {"whistle": {"auc": w}, "feat": {"auc": f}}} for n, (w, f) in variants.items()}


def test_the_lowest_network_score_wins_if_it_drops_enough_and_keeps_the_features():
    got = fx.choose(scores(base=(0.754, 0.623), j5=(0.70, 0.64), j10=(0.72, 0.62)))
    assert got["chosen"] == "j5" and got["settings"] == {"jitter_hz": 5.0, "data_voices": "steady"}


def test_a_variant_that_spoils_the_features_cannot_win():
    got = fx.choose(scores(base=(0.754, 0.623), all=(0.60, 0.70), j5=(0.71, 0.63)))
    assert got["chosen"] == "j5"                                 # "all" is lower, but its features are 0.077 worse


def test_nothing_is_chosen_without_a_drop_of_at_least_0_03():
    got = fx.choose(scores(base=(0.754, 0.623), j5=(0.73, 0.62)))
    assert got["chosen"] is None and got["best"] == "j5"


def test_variants_set_only_the_two_playing_options():
    cfg = {"realism": {"jitter_hz": 0.0, "data_voices": "steady", "wobble_scale": 1.0}}
    c = fx.playing_config(cfg, "j10_all", wobble=True)
    assert c["realism"] == {"jitter_hz": 10.0, "data_voices": "all", "wobble_scale": 1.0}
    assert fx.playing_config(cfg, "base", wobble=False)["realism"]["wobble_scale"] == 0.0
    assert cfg["realism"]["jitter_hz"] == 0.0                     # the caller's config is not changed
