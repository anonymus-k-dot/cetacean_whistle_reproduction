"""The receiver's loudspeaker-and-room options (WC-R16): dropping overtone tracks and echo-tail tracks."""
import copy

import numpy as np
import pytest

from wcode import receiver
from wcode.detect import Track

HOP = 1024 / 192000


def track(start_s, freqs):
    return Track(start_s, np.asarray(freqs, dtype=np.float64), HOP)


def sweep(f0, f1, n):
    return np.linspace(f0, f1, n)


def has(kept, t):
    """Identity, not ==: a track holds arrays."""
    return any(k is t for k in kept)


def test_an_overtone_is_dropped_even_when_its_whistle_came_out_in_pieces():
    whistle = sweep(6000, 7000, 60)
    pieces = [track(1.0, whistle[:25]), track(1.0 + 28 * HOP, whistle[28:])]          # the whistle, split with a gap
    overtone = track(1.0, 2 * whistle * 1.01)                                         # 1 % off, as a speaker's would be
    kept = receiver.drop_overtones(pieces + [overtone])
    assert not has(kept, overtone) and all(has(kept, p) for p in pieces)


def test_a_different_whistle_near_twice_the_pitch_is_kept():
    low = track(1.0, sweep(6000, 7000, 60))
    other = track(1.0, sweep(12500, 13500, 60)[::-1])                                 # falls while the low one rises
    third = track(1.0 + 50 * HOP, sweep(12000, 14000, 60))                            # overlaps only 10 frames
    kept = receiver.drop_overtones([low, other, third])
    assert has(kept, other) and has(kept, third)


def test_third_overtones_go_and_the_fundamental_stays():
    low = track(2.0, sweep(5000, 5600, 40))
    kept = receiver.drop_overtones([low, track(2.0, 2 * sweep(5000, 5600, 40)), track(2.0, 3 * sweep(5000, 5600, 40))])
    assert len(kept) == 1 and kept[0] is low


def test_an_echo_tail_after_a_whistle_is_dropped_but_a_long_whistle_there_is_kept():
    w = track(1.0, sweep(8000, 8400, 40))
    end = 1.0 + 40 * HOP
    tail = track(end + 0.02, np.full(10, 8390.0))                                     # 53 ms, starting 20 ms after the end
    long_next = track(end + 0.02, sweep(8350, 9000, 40))                              # 213 ms: a whistle, not a tail
    far = track(end + 0.02, np.full(10, 9500.0))                                      # another pitch
    late = track(end + 0.2, np.full(10, 8390.0))                                      # too late to be its tail
    kept = receiver.drop_echo_tails([w, tail, long_next, far, late])
    assert not has(kept, tail) and all(has(kept, t) for t in (w, long_next, far, late))


@pytest.mark.localdata
def test_options_off_decode_exactly_as_before_and_on_ignore_added_overtones(cfg):
    from test_wc_pipeline import KEY, fake_bank, tracks_of

    from wcode import sender

    b = fake_bank()
    tx = sender.Sender(cfg, rhythm_bank=b)
    sent = tx.send("MEET AT DAWN", KEY, 11)
    tracks = tracks_of(sent, b, 5.5)
    plain = receiver.Receiver(cfg, rhythm_bank=b)
    assert len(plain.clean(tracks)) == len(tracks) and all(x is y for x, y in zip(plain.clean(tracks), tracks))
    noisy = tracks + [Track(t.start_s, 2 * t.freq_hz * 1.005, t.hop_s) for t in tracks]   # every whistle gains an overtone
    on = copy.deepcopy(cfg)
    on["receiver"].update(drop_overtones=True, drop_echo_tails=True)
    rx = receiver.Receiver(on, rhythm_bank=b)
    assert len(rx.clean(noisy)) == len(tracks)
    got = rx.decode_tracks(noisy, KEY)
    assert got.ok and got.text == "MEET AT DAWN"


def test_receiver_settings_are_checked(cfg):
    from wcode.config import ConfigError, validate

    for key, bad in (("overtone_tolerance", 0.0), ("overtone_min_share", 1.5), ("overtone_orders", [1]), ("echo_max_s", 0.0), ("level_snr_db", 5.0)):
        c = copy.deepcopy(cfg)
        c["receiver"][key] = bad
        with pytest.raises(ConfigError):
            validate(c, check_library=False)


# ---------------------------------------------------------------------------------------------- levelling loud recordings
def _tone_in_noise(snr_db, cfg, fs=96000, seconds=6.0, seed=0):
    """White noise with a 7 kHz tone on for half the time, the tone snr_db over the noise in amplitude_for_snr's measure."""
    from wcode import channel

    rng = np.random.default_rng(seed)
    noise = 1e-3 * rng.standard_normal(int(seconds * fs))
    amp = channel.amplitude_for_snr(snr_db, 7000.0, channel.bin_levels(noise, fs), fs, {**cfg, "channel": {**cfg["channel"], "max_snr_db": 200.0}})
    t = np.arange(len(noise)) / fs
    on = (t % 1.0) < 0.5
    return (noise + amp * on * np.sin(2 * np.pi * 7000.0 * t)).astype(np.float32), fs


@pytest.mark.parametrize("snr_db", [20.0, 60.0])
def test_loudness_reads_the_narrowband_snr(cfg, snr_db):
    from wcode import channel

    x, fs = _tone_in_noise(snr_db, cfg)
    assert channel.loudness_db(x, fs, cfg) == pytest.approx(snr_db, abs=2.0)


def test_a_sea_level_recording_is_left_exactly_as_it_is(cfg):
    from wcode import channel

    x, fs = _tone_in_noise(25.0, cfg)
    assert np.array_equal(channel.level_loud(x, fs, cfg), x)


def test_a_very_loud_recording_is_brought_down_to_the_level(cfg):
    from wcode import channel

    x, fs = _tone_in_noise(60.0, cfg)
    y = channel.level_loud(x, fs, cfg)
    assert channel.loudness_db(y, fs, cfg) == pytest.approx(cfg["receiver"]["level_snr_db"], abs=2.0)
    assert np.array_equal(channel.level_loud(x, fs, cfg), y)                        # the same file, the same noise


def _spy_receiver(cfg, level_loud, first_ok):
    """A receiver whose detector records what it hears and whose decoder succeeds on the first read only if first_ok, and
    always on a second read."""
    heard, calls = [], []

    class Det:
        def tracks(self, x, fs):
            heard.append(np.asarray(x).copy())
            return [len(heard)]

    c = copy.deepcopy(cfg)
    c["receiver"]["level_loud"] = level_loud
    rx = object.__new__(receiver.Receiver)
    rx.cfg, rx._detector = c, Det()

    def decode(tracks, key):
        calls.append(tracks[0])
        ok = first_ok or tracks[0] == 2
        return receiver.Reception(ok, "done" if ok else "header", "")

    rx.decode_tracks = decode
    return rx, heard, calls


def test_a_loud_recording_that_fails_is_read_once_more_levelled(cfg):
    x, fs = _tone_in_noise(60.0, cfg)
    rx, heard, calls = _spy_receiver(cfg, True, first_ok=False)
    got, tracks = rx.listen(x, fs, "k")
    assert got.ok and got.levelled and tracks == [2] and calls == [1, 2]
    assert np.array_equal(heard[0], x) and not np.array_equal(heard[1], x)


def test_nothing_is_levelled_when_the_first_read_succeeds_or_the_option_is_off_or_it_is_not_loud(cfg):
    loud, fs = _tone_in_noise(60.0, cfg)
    quiet, _ = _tone_in_noise(25.0, cfg)
    for x, on, first in ((loud, True, True), (loud, False, False), (quiet, True, False)):
        rx, heard, calls = _spy_receiver(cfg, on, first_ok=first)
        got, _ = rx.listen(x, fs, "k")
        assert len(heard) == 1 and np.array_equal(heard[0], x) and calls == [1] and not got.levelled


# ---------------------------------------------------------------------------------------------- the factor diagnosis (EXP-040)
def _inair_dev():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
    import inair_dev

    return inair_dev


def test_the_census_names_sent_sounds_overtones_sum_and_difference_tones_and_echo_tails():
    ida = _inair_dev()
    a = track(2.0, sweep(6000, 7000, 60))
    b = track(2.0, np.full(60, 9500.0))
    lost = track(5.0, sweep(8000, 9000, 40))
    shift = 1.0
    rec = [track(3.0, sweep(6050, 7050, 60)),                                       # a, 1 s later: sent
           track(3.0, 2 * sweep(6000, 7000, 60) * 1.01),                            # a's overtone
           track(3.0, np.full(60, 9500.0) - sweep(6000, 7000, 60)),                 # b - a: a difference tone
           track(3.0 + 60 * HOP + 0.02, np.full(10, 7000.0)),                       # just after a ends at its last pitch: an echo tail
           track(8.0, np.full(30, 4000.0))]                                         # nothing was sent there
    c = ida.census(rec, [a, b, lost], shift)
    assert (c["sent"], c["overtone"], c["sum_difference"], c["echo_tail"], c["other"]) == (1, 1, 1, 1, 1)
    assert c["clean_found"] == 1 and c["clean_tracks"] == 3


def test_reading_as_listen_takes_the_levelled_tracks_only_when_the_first_fail(cfg):
    ida = _inair_dev()
    rx = object.__new__(receiver.Receiver)
    rx.decode_tracks = lambda tracks, key: receiver.Reception(tracks == "good", "done" if tracks == "good" else "header", "")
    assert ida.read_as_listen(rx, "good", "good", "k")[1] == 1
    assert ida.read_as_listen(rx, "bad", "good", "k")[1] == 2
    got, reading = ida.read_as_listen(rx, "bad", "bad", "k")
    assert not got.ok and reading == 1
    assert ida.read_as_listen(rx, "bad", None, "k")[1] == 1


def test_run_on_measures_how_far_tracks_outlast_the_whistles_they_carry():
    ida = _inair_dev()
    clean = [track(2.0, sweep(6000, 7000, 60)), track(4.0, np.full(40, 9000.0))]
    rec = [track(3.0, np.r_[sweep(6000, 7000, 60), np.full(15, 7000.0)]),            # 15 frames of echo on the end
           track(5.0, np.full(40, 9000.0)),                                         # ends on time
           track(3.0, np.full(60, 12000.0))]                                        # another pitch: not a match
    med, p90 = ida.run_on_ms(rec, clean, 1.0)
    assert med == pytest.approx(0.5 * 15 * HOP * 1000) and p90 == pytest.approx(0.9 * 15 * HOP * 1000)


def test_lazy_readings_follow_listen_at_any_level(cfg):
    ida = _inair_dev()
    x, fs = _tone_in_noise(35.0, cfg)                                               # louder than 30 dB, not than 40
    rx, heard, calls = _spy_receiver(cfg, True, first_ok=False)
    rd = ida.LazyReadings(rx, x, fs, cfg)
    got, reading = rd.read("k", 40.0)
    assert not got.ok and reading == 1 and len(heard) == 1                        # at 40 dB: no second reading
    got, reading = rd.read("k", 30.0)
    assert got.ok and reading == 2 and len(heard) == 2                            # at 30 dB: read once more, levelled
    assert channel_loudness(heard[1], fs, cfg) == pytest.approx(30.0, abs=2.0)
    rd.read("k", 30.0)
    assert len(heard) == 2                                                        # each reading is detected once
    rx, heard, _ = _spy_receiver(cfg, True, first_ok=True)
    assert ida.LazyReadings(rx, x, fs, cfg).read("k", 30.0)[1] == 1 and len(heard) == 1


def channel_loudness(x, fs, cfg):
    from wcode import channel

    return channel.loudness_db(x, fs, cfg)
