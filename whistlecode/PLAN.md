# WhistleCode plan: hiding messages in whistles

Status: plan written 2026-11-17 and revised twice the same day (section 14). P0 (keys, framing, Reed-Solomon, tests, the `frame` and `roundtrip` commands) and P1 (the codebook, with the pieces of P2-P4 it needs: whistle synthesis, noise and SNR, the detector wrapper and classifier A) were built on 2026-11-18, followed by P2 (the transmitter and the `send` command). P1 changed some plan values after measuring them; section 14 lists the changes. The idea was finalised on 2026-11-18 (next section), and the complete format v2 pipeline was built the same day: `send`, `channel` and `receive` now use format v2. The `frame` and `roundtrip` commands still show format v1.

This enhancement replaces WhistleFlow. WhistleFlow was dropped and its folder removed. WhistleFlow's no-images rule does not apply here, because this enhancement reuses the reproduction's spectrogram detector and VAE.

How to read this document:

- `[DECISION]` marks a choice made here because nothing fixes it. It is the same tag the reproduction's configs use. Every one is listed again in section 13 with its default.
- Thresholds in sections 8.6 and 8.7 are frozen before the test runs they govern, so a result cannot move its own goalpost.
- The threat model and the claims that may be made today are in [`THREAT_MODEL.md`](THREAT_MODEL.md).
- "The reproduction" (since 2026-11-23 called "the whistle model" in the public documents, D-024) means `src/whistlepipe`, `configs/`, `models/`, `preprocessed/` and the encounter audio folders. WhistleCode only imports from them and never edits them.
- "Message encoder" is the transmitter and "message decoder" is the receiver. The VAE has its own encoder and decoder, which appear inside them: the VAE decoder makes the whistles, and the VAE encoder is one way to read them back.

## Final idea (2026-11-18)

**A text message is hidden in a stretch of real-sounding false killer whale whistling. Some whistles carry the message, the rest are cover, and a receiver holding the shared key turns the audio back into the exact text.** Where this section differs from older text below, this section wins.

```
SEND     text -> compact bits + CRC-16 -> scramble with the key -> Reed-Solomon over 6-bit symbols
              -> each symbol = one whistle: 16 shapes (4 bits) x 4 pitches (2 bits)
              -> placed at real whistle times from the rhythm bank, among cover whistles -> WAV

CHANNEL  WAV + real ocean noise at a set SNR

RECEIVE  WAV -> whistlepipe detector and tracker -> find the 3-whistle start signal -> read the header
              -> read each data slot's pitch and shape -> Reed-Solomon repair -> unscramble -> CRC check -> text
```

| Part | Final decision |
|---|---|
| Text | 5 bits per character for A-Z, space and `. , ? ! -`; raw UTF-8 for anything else |
| Error correction | CRC-16, then Reed-Solomon over GF(64), so one whistle is one code symbol |
| Whistle alphabet | The current 16 shapes from the VAE-GMM, **at their own lengths**, plus 1 signature whistle. Shapes are not stretched |
| Pitch | Four key-chosen candidates per slot, following the real pitch distribution |
| Timing | Real whistle times from a bank of encounters 191 and 214; about 1 played whistle in 4 carries data |
| Key | The shared key and a per-message nonce choose the bank position, pitches and scrambling |
| Decoder | Classifier A: compares each detected whistle with the 16 shapes |

Measured in the final gate run: about 3,200 data whistles per SNR in real encounter-214 noise, on the epoch-101 model. Message success in this table is predicted from the measured whistle error rates. Complete messages were decoded later; see "Pipeline results" below.

| Measure | 10 dB | 15 dB | 20 dB (outside the gate) |
|---|---|---|---|
| Whistles lost / wrong | 15.1 % / 4.5 % | 8.8 % / 3.8 % | 9.4 % / 3.0 % |
| Predicted success, 12 characters (v1 -> final) | 56 % -> 88 % | 92 % -> 97 % | 91 % -> 98 % |
| Predicted success, 20 characters (v1 -> final) | 44 % -> 84 % | 91 % -> 96 % | 90 % -> 98 % |
| Predicted success, 60 characters (v1 -> final) | 35 % -> 79 % | 97 % -> 96 % | 96 % -> 98 % |
| Rhythm detection score on quiet noise (limit 0.60; v1 scores 1.00) | 0.56 | 0.55 | 0.62 |
| Wrong pitch (limit 1 %) | 2.13 % | 1.53 % | 1.19 % |

"MEET AT DAWN" needs 31 data whistles, about 41-51 s.

**By its own rules the gate still FAILED, and this is recorded as measured.** These gaps stay open, to be corrected once the pipeline runs:

- Wrong pitch is above the 1 % limit at 10 and 15 dB.
- At 15 dB a 60-character message is predicted slightly below format v1 (96.2 % against 97.0 %).
- With many real whistles already in the noise, the rhythm score is 0.66-0.67, above the 0.60 limit.
- Whistle shape realism, loudness patterns and a hydrophone array locating one source are not covered by these results.

**Build order: the complete pipeline first, then correct the mistakes it makes.**

1. **Format v2:** compact alphabet, GF(64) code, frame, rhythm bank, slot schedule, transmitter.
2. **Channel:** real noise at a set SNR, and the `channel` command.
3. **Receiver:** start-signal search, header, slot reading, repair, and the `receive` command.
4. **End-to-end run:** text in, audio file, text out; then fix what it gets wrong.

**Left until the pipeline works:** multipath, absorption and Doppler; classifier B; the chirp baseline modem; the full evaluation sweeps; the epoch-150 model swap.

### Pipeline results (2026-11-18)

All four build steps are done. Each trial sent one message with its own key through real encounter-214 noise, and the receiver knew only the key (`experiments/e2e_run.py`, results in `outputs/e2e_final/`). There were 10 messages per cell, on the epoch-101 model.

| Exact messages | 12 characters | 20 characters | 60 characters | All | Whistles lost / wrong |
|---|---|---|---|---|---|
| 10 dB | 8/10 | 7/10 | 6/10 | 21/30 | 18.6 % / 5.3 % |
| 15 dB | 10/10 | 10/10 | 9/10 | 29/30 | 8.4 % / 4.1 % |
| 20 dB | 7/10 | 10/10 | 10/10 | 27/30 | 7.9 % / 4.0 % |

- **Overall:** 77 of 90 messages came back exact. The frame was found in all 90 recordings.
- **False messages:** no wrong text was accepted, and none of the 10 recordings without a message reported one. A separate check on the same recordings found no false message in 300 tries on empty recordings and 270 tries with a wrong key.
- **Two receiver fixes after the first run (73 of 90):** when several tracks fit a slot, the receiver reads the one closest to a codebook shape, and when a repair fails it retries with the most doubtful whistles marked as lost. They were chosen on these same recordings, so 77 of 90 is slightly optimistic, and a gain of 4 messages is within chance at this sample size.
- **Where the errors come from:** they are spread evenly over the 16 shapes, and the slot time and pitch windows are not too tight. Most missed whistles have no detector track near their slot.

Known gaps:

- **Messages take longer than planned.** The median recording for 12 characters is 66-88 s, against the 41-51 s estimated in section 4.6. Sparse bank stretches and the joins between stretches add the time.
- **20 dB is not better than 15 dB** for whistle errors. About 4 % of whistles stay wrong even in light noise.
- **The SNR differs slightly from the gate test.** The channel plays the whole message at one gain, as a real source would, so individual whistles sit above or below the target where the noise spectrum is uneven.
- **Not tested yet:** the epoch-150 model. Multipath, absorption, Doppler and encounter-276 noise were tested on 2026-11-19 (see "Sea channel test").

### Realism upgrade (2026-11-19)

The sender now plays recorded material, and the message format and the receiver are unchanged (`wcode/realism.py`, built once with `build-realism`). No sea background is added: the file is silent between sounds.

- **Real voices:** every whistle takes its loudness pattern and 2nd and 3rd harmonics from one of 3,383 clean recorded whistles.
- **Virtual animals:** six animals per message, each with its own loudness and tone. Cover whistles span 0-10 dB above the base level, and data whistles 5-10 dB, because quieter data whistles were lost in heavy noise.
- **Recorded clicks:** 53,729 clean 2 ms clicks in regular trains, played at the times they were recorded during the same bank stretches, and left out within 12 ms of a data whistle.
- **Real shapes (built, switched off):** `realism.real_shapes = true` gives data whistles the shape of a real whistle of their type. Type 15 has no usable real whistles and would keep its VAE shapes.

Two tests were run on the same 90 messages. The realism score is how well a trained detector separates our data whistles from real encounter-276 whistles (0.50 = it cannot, 1.00 = always). Two real encounters (214 against 276) score 0.751, which is about the lowest to expect.

| Version | Exact messages at 10 / 15 / 20 dB | Total of 90 | Realism score |
|---|---|---|---|
| Before the upgrade | 21 / 29 / 27 | 77 | 0.992 |
| Real shapes, data whistles as quiet as cover whistles | 6 / 23 / 27 | 56 | 0.908 |
| VAE shapes, data whistles as quiet as cover whistles | 15 / 28 / 28 | 71 | not measured |
| **VAE shapes, data whistles kept loud (in use)** | **26 / 28 / 28** | **82** | **0.954** |
| Real shapes, data whistles kept loud | 24 / 25 / 27 | 76 | 0.920 |

- **Choice:** the pass mark, set before the test, was at least 77 of 90. Real shapes missed it by one message, so VAE shapes stay in use. The gap of 6 messages is small at this sample size.
- **Part of the decoding gain is extra loudness.** Data whistles now sit 0-5 dB above the level the SNR refers to, where they used to sit exactly at it.
- **A trained detector still finds our data whistles easily.** The upgrade removed the harmonic clue, and the main clues left are in the whistle shapes (curve fit, net rise, length, span).
- **Not scored:** the clicks, the animal group as a whole, and human listening.

### Sea channel test (2026-11-19)

The channel of section 6 is built (`wcode/sea.py`, `channel --range --doppler`): four image-method paths, Thorp absorption over each path, and one Doppler time-scaling per message. `experiments/sea_run.py` sent the same 90 messages under four conditions in encounter-276 noise, which the receiver was never tuned on. Each message kept one random sea (range 0.2-2 km, water 50-1,000 m, closing speed up to 3 m/s) in every condition. The receiver was not changed. The SNR is the level of the direct path at the hydrophone. Results are in `outputs/sea_run/`.

| Condition | Exact at 10 / 15 / 20 dB | Total of 90 | Whistles lost / wrong |
|---|---|---|---|
| Ocean noise only | 21 / 23 / 21 | 65 | 13.3 % / 7.3 % |
| Echoes and absorption | 12 / 20 / 10 | 42 | 17.6 % / 13.5 % |
| Doppler | 16 / 12 / 11 | 39 | 36.6 % / 9.3 % |
| **Echoes, absorption and Doppler** | **7 / 10 / 6** | **23** | **38.5 % / 13.7 %** |

- **False messages:** no wrong text was accepted in 360 messages, and none of the 10 recordings without a message reported one.
- **Unseen noise costs 17 messages on its own.** The same sender and receiver decoded 82 of 90 in encounter-214 noise. On encounter 276 a stronger signal does not help (13 % of whistles lost at every SNR), so the loss is not explained by the noise level. The cause is not yet known.
- **Doppler fails through timing.** The receiver has no drift correction, so slots slide out of their -60 / +150 ms windows. Messages decoded by total drift: under 30 ms 9/12, 30-60 ms 8/16, 60-150 ms 18/33, over 150 ms 4/29. At 60-150 ms, whistles heard early lost 44.8 % and whistles heard late 13.8 %, as the narrower early window predicts. The pitch shift itself (at most 0.2 %) is small.
- **Echoes make whistles misread.** Wrong whistles nearly double, and range makes little difference (13/24, 11/24, 8/18 and 10/24 from 0.2 to 2 km).
- **Limits of the model:** the sea surface is still, all paths share one Doppler, and sound-speed layers are left out. A real sea is likely to be harder.
- **Encounter 276 has now been seen.** Receiver fixes must be developed on encounter-214 noise, and then checked once on 276.
- **These results predate the slot-reading fix below,** so the sea test must be run again before it is compared with anything newer.

### Normal conditions proved (2026-11-19)

Normal conditions means the sent file plus real ocean noise, with no echoes or movement. The target is the plan's final mark: at least 95 % of messages exact on encounter 276.

**The cause.** About 8 % of whistles were lost or misread even in almost silent audio, so noise was not the root problem. The detector often joins a little of the sound before or after a whistle onto its track. With those frames removed by hand, correct reads rose from 91.2 % to 99.0 % in clean audio and from 88.8 % to 97.5 % in encounter-214 noise.

**The fix** (`Receiver.read_slots`, the sender is unchanged). The key gives the moment each whistle starts, and each shape has its own length. Each of the 16 shapes is now compared with only the part of the track where that shape would sound, and the pitch is read from that part. A track that starts well before the slot can now be read too. The settings were tuned on the 90 encounter-214 tuning messages only.

| Test | Before the fix | After the fix | Whistles lost / wrong after |
|---|---|---|---|
| Almost silent audio, 30 messages | 30 | 30 | 98.0 % read right |
| Encounter-214 noise, the 90 tuning messages | 82 | 87 | 3.6 % / 2.3 % |
| **Encounter-214 noise, 90 fresh messages** | not run | **90** | 2.4 % / 1.1 % |
| **Encounter-276 noise, 90 messages** | 65 | **87** | 5.0 % / 4.0 % |

- **Encounter 276 by noise level:** 29/30 at 10 dB, 28/30 at 15 dB and 30/30 at 20 dB. The mark is met (96.7 %). No message that decoded before now fails.
- **Sample size:** with 90 messages, the true rate on encounter 276 lies between about 91 % and 99 % (95 % confidence).
- **False messages:** no wrong text was accepted in those 180 messages. The 20 recordings without a message reported none, and 360 tries with a wrong key reported none.
- **Not covered:** echoes, absorption and Doppler, and the epoch-150 model. Data whistles still sit 0-5 dB above the level the SNR refers to.

### Drift correction (2026-11-21, WC-R2)

**The change** (`Receiver.find_frame`, `Receiver._fit_drift`, `receiver.warp`; settings `[receiver] drift_*`; the sender is unchanged). A moving source or two mismatched sound-card clocks play the message at a time scale s (a moment t of the sent file is heard at t / s). The receiver now finds s in two steps:

1. **Frame search:** votes for a start and a time scale together, over 1 +/- 0.25 % in steps of 0.025 %. The header is read on that clock.
2. **Whole-message fit:** once a header reading gives the nonce, every whistle whose place the key and nonce give (data slots and cover whistles, start signal to last payload whistle) is matched again. A grid search over the same range in steps of 0.002 % finds the line most of them sit on, and a least-squares fit over the whistles within 40 ms of that line refines it.

The tracks are then moved onto the sender's clock and read as before. The number of frame starts and header readings tried is unchanged. With `drift_correction = false` the receiver is exactly campaign v1's: it reproduces v1's encounter-214 sweep message for message.

**How it was measured** (`experiments/drift_dev.py`, results in `outputs/drift_dev/`). Encounter-214 noise only, 50 new sweep-set messages from development seed 20261121 `[DECISION]`, both receivers on the same saved tracks. The Doppler and random-sea conditions are those of campaign v1's E3, moved to encounter 214.

| Condition (encounter 214) | Before | After | Whistles lost / wrong, read at the true start and time scale |
|---|---|---|---|
| Doppler -3 / -2 / -1 / -0.5 m/s, 15 dB | 0 / 4 / 28 / 45 | **49 / 49 / 50 / 49** | 1.8-3.1 % / 0.9-1.5 % |
| Doppler 0 m/s, 15 dB | 50 | 50 | 2.5 % / 1.1 % |
| Doppler +0.5 / +1 / +2 / +3 m/s, 15 dB | 49 / 36 / 11 / 4 | **49 / 49 / 49 / 50** | 1.6-2.9 % / 0.9-1.6 % |
| Random sea, 5 / 10 / 20 dB | 4 / 15 / 14 | **18 / 42 / 39** | 25.8 / 9.4 / 6.5 % lost; 9.7 / 4.9 / 7.4 % wrong |
| No sea, 5 / 10 / 15 / 20 dB (development sweep) | 14 / 46 / 50 / 50 | 15 / 46 / 50 / 50 | |

- **The time scale found** is within 19-38 ppm (median) of the true one at every speed, about 2-3 ms over a 90 s message.
- **Adoption check (rule of 8.7):** campaign v1's saved encounter-214 sweep tracks, which were not used while building the correction, decoded with both receivers. Before 8 / 50 / 49 / 50, after **10 / 50 / 49 / 50** exact at 5 / 10 / 15 / 20 dB. It was run once, on the version first built; nothing that changes a result was altered afterwards.
- **False messages:** no wrong text in 1,000 decoded recordings (800 development and 200 check), no wrong-key message in 1,000 tries, and none in 500 keyed tries on encounter-214 noise without a message, for either receiver.
- **Verdict: adopted.** It improves its target conditions, loses no message at 5, 10, 15 or 20 dB, and keeps wrong text at 0. Pass marks D and S are judged only in campaign v2, on encounter 276.
- **What is left in the random sea is echoes.** Read at the true start and time scale, sea recordings at 10 and 20 dB lose 9.4 and 6.5 % of their whistles and read 4.9 and 7.4 % wrong. With no sea the figures are 5.4 and 1.2 % lost, and 3.0 and 0.9 % wrong. 20 dB is no better than 10 dB, as in campaign v1's range test.
- **Failures at nonzero speeds:** 6 remain. One lost its frame. In the other 5, 22-48 % of the whistles are lost or wrong even when read at the true start and time scale, so whistle errors, not the time scale, explain them.
- **Sound-card clocks** (needed by the in-air test, WC-R5): tested on synthetic tracks only. Offsets of -120 to +250 ppm decode, and the scale is found within 50 ppm (`tests/test_wc_pipeline.py`).
- **Decoding time:** median 0.084 s before and 0.089 s after, per recording.
- **Campaign script:** `paper_eval.py`'s oracle synchronisation and whistle counts now read at the true start and the true time scale. This changes nothing without Doppler. Each trial also records the time scale found.

### Real wobble (2026-11-27, WC-R3)

**What gave the shapes away** (`experiments/shape_dev.py`, results in `outputs/shape_dev/`; encounter 214 only, development seed
20261127 `[DECISION]`). E7's features, classifier and splits, with the real side made of 1,486 in-range whistles from 80
encounter-214 recordings. Campaign v1's sender scores 0.914 +/- 0.006 against them.

- **The shapes, not the voices:** shape features alone score 0.905, loudness 0.674, harmonics 0.609.
- **Too smooth:** the strongest single clue is the curve-fit error (the contour's spread around its own cubic fit), median
  16 Hz against 35 Hz for real whistles. Frame-to-frame roughness and changes of slope direction are low as well. The VAE's
  decodes lose the fine frequency wander of real whistles.
- **Not the narrow mixture components (the audit's lead, WC-R3a):** within each type, coded whistles spread as much in
  duration and span as the real members of that GMM component (the realism library's), but wobble less in every type (12-23
  against 17-34 Hz).
- **Also shorter and narrower:** median 213 against 272 ms, span 639 against 769 Hz. These are the clues left after the fix.

**The change** (`realism.Wobble`, `build_wobble`; `Sender._vary`, called in `Transmitter._shapes`; settings `[realism]
wobble_*`). `build-wobble` stores, for every well-observed encounter-191 whistle in the codebook's ranges, its contour minus
its cubic fit (18,208 whistles, median 33 Hz). Each drawn data shape gets one from a whistle of similar length (0.8-1.25
times), stretched to its length, before the sender's self-check; a shape that falls back to its type's mean gets one too.
Encounter 191 trained the VAE and is never noise or the real side of a covertness test. The receiver and the message format
are unchanged, and with `wobble_scale = 0` the sender is exactly campaign v1's.

| Sender (encounter 214) | Shape AUC | Exact at 10 dB (of 50) |
|---|---|---|
| Campaign v1's | 0.914 +/- 0.006 | 50 |
| **Real wobble, scale 1.0 (adopted)** | **0.872 +/- 0.011** | **49** |
| Real wobble, scale 0.6 | 0.888 +/- 0.027 | - |
| Real wobble, scale 1.4 | 0.880 +/- 0.030 | - |
| Tau 0 (also drops the recorded voices) | 0.979 +/- 0.005 | - |
| Epoch-150 voice (Delphi), own codebook | 0.920 +/- 0.021 | - |

- **Verdict: adopted** (sender rule of 8.7: AUC down by at least 0.03, at most 2 of 50 messages lost at 10 dB; no wrong text).
  The built sender reproduces the prototype whistle for whistle (1,940 whistles, the same 49 messages).
- **The epoch-150 voice is not adopted.** Its whistles are as smooth as epoch 101's, and its codebook, built with v1's
  settings in `outputs/codebook_epoch150/`, failed verification (worst pair 2.3 % against 2 %).
- **Still far from the mark:** 0.872 against encounter 214, where two real encounters score about 0.70 against each other
  (E7). What is left is span and duration, which only a different choice of types can change.

### Limits of the covertness score (2026-12-02, WC-R9)

**What was measured** (`experiments/floors_dev.py`, results in `outputs/floors_dev/`; encounter 214 only, seed 20261202). Each
side against the real whistles of encounter 214 (2,273 whistles of 110 recordings with any), under E7's conditions, with
three detectors: E7's features, the network on the whole picture, and the network that sees only the whistle (everything
else replaced by shuffled noise). Scores at equal loudness (1 dB bands) unless stated. The planned part was written in 8.7
before the runs; the rows marked + were added after the first scores came in, to explain them (whistle-only network, 1 dB
matching, real 214 contours played by our sender, the reference of encounter 191). `[DECISION]`

| Side against real 214 (0.50 = cannot be told) | Features (1 dB) | Whistle-only network (1 dB) | Features, 5 dB as E7 | Network, whole picture |
|---|---|---|---|---|
| Random halves of the same recordings, the check (+) | 0.502 +/- 0.018 | 0.490 +/- 0.031 | 0.502 | 0.517 |
| Real whistles of encounter 191 | 0.879 +/- 0.009 | 0.707 +/- 0.012 | 0.862 | 0.833 |
| Real 214 contours played by our sender (+, perfect shapes) | 0.804 +/- 0.012 | 0.883 +/- 0.010 | 0.824 | 0.900 |
| Real 191 contours played by our sender | 0.822 +/- 0.006 | 0.868 +/- 0.027 | 0.847 | 0.904 |
| Whole mixture, with wobble | 0.846 +/- 0.015 | 0.900 +/- 0.010 | 0.859 | 0.921 |
| Whole mixture, without wobble | not run | not run | 0.871 | 0.906 |
| Current sender, 191-only voices | not run | not run | 0.890 | 0.903 |
| **Current sender** | **0.867 +/- 0.013** | **0.905 +/- 0.012** | **0.892** | **0.914** |

- **The test is sound.** Random halves of the same recordings score 0.49-0.52 on every detector. An earlier check, even
  against odd recordings, scored 0.40-0.47: neighbouring recordings resemble each other, so that check was the wrong one
  (kept in `score_halves.json`). Background matters, so whole-picture network scores are inflated: the same network with
  the whistle hidden (`context`) already scores about 0.80 against every side, including real 191 whistles, because
  recordings and background differ. Read the whistle-only column as what the whistle itself gives away.
- **Our playing is the main clue, not the shapes.** Perfect 214 shapes played by our sender still score 0.883 with the
  whistle-only network, against 0.707 for real whistles of another encounter, and 0.905 for the current sender. The
  codebook's share is at most 0.04 there (0.905 against 0.868 for real contours); the model's voice about 0.03.
- **What the features see in the playing (14-16 dB; real 214 / real 191 / our perfect shapes / our current sender):**
  frame-to-frame contour roughness 26.5 / 26.0 / 20.3 / 20.7 Hz, loudness depth 10.9 / 8.7 / 7.9 / 8.1 dB, loudness
  roughness 3.5 / 2.8 / 2.5 / 2.5 dB. The contour roughness is the clear one: both real encounters agree and every
  version we play is smoother. Loudness is also smoother, but the two real encounters differ there too. Harmonic levels
  agree for our shapes (`diagnostics.json`).
- **The shapes matter for the shape-only features:** at equal loudness, shape features alone score 0.862 for the current
  sender, 0.777 for the whole mixture with wobble, 0.739 for real 191 contours, 0.716 for perfect 214 shapes and 0.680
  for real 191 whistles. So the codebook costs about 0.085-0.12 by shape features, but the playing costs more.
- **Two encounters already differ.** Real 191 against real 214 scores 0.862 (features, 5 dB), and the halves of encounter
  214 by time 0.708, so the 0.892 of the current sender is mostly not "fakeness" alone.
  (its halves by time are in `diagnostics.json`). Encounter 276 is not touched here, so whether E7's mark (0.75) is reachable with encounter-191 material is unknown.
- **The voices from encounter 214 in the sender make no measurable difference:** 0.890 with voices from 191 only, 0.892
  deployed (features, 5 dB).
- **EXP-021's 0.872 was measured on 80 recordings and 24 messages.** The larger sample gives 0.892 +/- 0.010 (E7's
  conditions), so the score moves by about 0.02 with the sample, comparable to the 0.03 adoption threshold.
- **A flaw in E7's conditions:** its 5 dB SNR bands leave our whistles about 8 dB louder than the real ones (median 19
  against 11 dB), which raises the score of the current sender by 0.025 (0.892 against 0.867). The frozen mark and definition are
  unchanged; this is reported here so that campaign v2's E7 result can be read with it.
- **Against encounter 191, the model's own encounter:** current sender 0.951, real 214 shapes played by us 0.910, real
  191 contours played by us 0.891, against 0.844 for real 214 whistles (features, 5 dB; a 0.517 check for random halves).

- **Correction, same day: what "our playing" may include.** The test shows that the difference does not come from the choice
  of shapes. It does not show that the synthesis causes it. Three causes are not separated yet: (1) our synthesis is too
  smooth; (2) real whistles reached the hydrophone through the sea, with echoes, while ours were added to the noise with no
  sea channel (`through_channel` without `sea`); (3) the "perfect" shapes are contours the detector had already tracked and
  smoothed once, so playing and tracking them again smooths them twice. If (2) is large, part of the gap is made by the
  simulation and would shrink in real water. WC-R15 starts by separating the three.
- **Lineage:** the collected rows have a `record_*.json`; the `score_*.json` files do not carry the script's hash, and the
  scoring code gained options (whistle-only, 1 dB matching) between runs.

**Order that follows `[DECISION]`:** the playing (WC-R15) first, the codebook (WC-R10) next. The first target is that real
214 shapes played by the sender score near the cross-encounter level (whistle-only 0.71) instead of 0.883.

### What the playing gap is made of (2026-12-03, WC-R15 first step)

**What was measured** (`experiments/playing_dev.py`, results in `outputs/playing_dev/`; encounter 214 only, seed 20261203;
design in 8.7 "Added 2026-12-03", written before the run). 373 clean real whistles (15 dB or more) of a random half of the
encounter's recordings were each sent four ways, in the same slot of the same 12 messages and the same noise, and scored
against the real whistles of the other half (939; 1 dB SNR matching; 234-260 test whistles per side).

| Against the other half's real whistles (0.50 = cannot be told) | Features | Whistle-only network | Shape features alone |
|---|---|---|---|
| Check: the source half's real whistles | 0.500 +/- 0.034 | 0.531 +/- 0.044 | 0.521 +/- 0.023 |
| Real whistles of encounter 191 | 0.835 +/- 0.012 | 0.651 +/- 0.075 | 0.658 +/- 0.011 |
| `synth`: their contours played by our sender | 0.809 +/- 0.018 | 0.852 +/- 0.018 | 0.667 +/- 0.033 |
| `synth_sea`: the same through the simulated sea | **0.629 +/- 0.028** | 0.841 +/- 0.040 | 0.566 +/- 0.040 |
| `transplant`: their own sound, cut out and placed | **0.540 +/- 0.010** | **0.784 +/- 0.049** | 0.503 +/- 0.028 |
| `synth_rough`: contour deviation made 1.5 times larger | 0.757 +/- 0.022 | 0.825 +/- 0.032 | 0.630 +/- 0.035 |

The +/- is the spread over 5 splits; with about 250 test whistles a side, differences under about 0.05 are not reliable.

- **For E7's features, the gap is mostly the missing sea, then our synthesis.** Real sound placed into our messages passes
  (0.540, near the check). Our synthesized whistles score 0.809, and 0.629 once they pass through the simulated sea. The
  paired features (246 whistles picked up in every version, `paired.json`) show why: loudness depth 7.9 dB synthesized,
  12.6 through the sea, 11.9 for the same real whistles; 2nd-harmonic change 5.3, 6.3 and 6.6. Echoes give our tones the
  loudness ripple real whistles have, because real whistles reached the hydrophone through the sea. Contour roughness
  stays low (20.6, 22.9 through the sea, 25.9 real; 27.0 transplanted).
- **For the whistle-only network, something about placing a whistle into our messages is still caught.** Even the real
  sound scores 0.784, against 0.531 for the check and 0.651 for another encounter. Synthesis adds about 0.07 on top (0.852);
  the sea does not lower it (0.841). Not yet known what the network reads. Candidates: the starts and ends (a transplant
  begins where the tracker started the whistle, about 21 ms after it really begins, so its onset is cut; ours start with a
  5 ms fade), the cut-out's own traces, and the quiet space the slot rules keep around a data whistle.
- **Rougher contours help a little** (features 0.809 to 0.757, network 0.852 to 0.825), not enough on their own.
- **For the frozen E7 test:** E7 sends coded whistles through noise without a sea, while real whistles came through one.
  E7's definition and mark stay as frozen; development scores are reported both without and with the sea from now on.

**Next `[DECISION]`:** find what the network reads in a placed real whistle (the onset and end first), then make our
synthesis match on the sea-channel test.

### What the network reads in a placed whistle (2026-12-03, WC-R15 second step)

`experiments/edges_dev.py`, results in `outputs/edges_dev/`; the first step's pool (373 whistles, rebuilt identically),
messages and halves; design in 8.7, written before the run. Scores against all reference-half whistles (939) and against
the 595 that have the quiet gap the bank keeps around a data whistle; features / whistle-only network, 1 dB matching.

| Side | Against all reference whistles | Against quiet ones only |
|---|---|---|
| Check: source-half real whistles (quiet ones against quiet ones) | 0.500 / 0.523 | 0.466 / 0.491 |
| `transplant` (first step) | 0.540 / 0.782 | 0.554 / 0.708 |
| `transplant_wide`: 43 ms more at each end, faded | 0.511 / 0.755 | 0.528 / 0.715 |
| `home`: cleaned as for `transplant`, left in place | 0.974 / 0.992 | 0.973 / 0.984 |
| `synth` (first step) | 0.809 / 0.853 | 0.798 / 0.799 |
| `synth_sea` (first step) | 0.629 / 0.844 | 0.623 / 0.754 |

Spreads over splits: 0.01-0.05 against all, up to 0.10 against the quiet ones (140-152 test whistles a side).

- **Edges: not shown to be a clue.** Wider, faded cuts lower the network's score by 0.027 (0.782 to 0.755), under the 0.05
  set beforehand.
- **The quiet gap is a clue for the network, not for the features.** Against quiet real whistles the network's score falls
  in every version: 0.074 for `transplant`, 0.054 for `synth`, 0.090 for `synth_sea`; the features move by 0.01 or less.
  Real whistles often overlap others; our data whistles never start near another. The quiet-reference scores are less
  certain (spread up to 0.10).
- **Cutting: the test was not clean, and says only that the cleaning is visible.** Cleaned whistles left in their own
  recordings are caught almost always (0.97 / 0.99): the spectral subtraction leaves the cells around each whistle almost
  free of noise. When a cut is placed into a message, new noise covers those cells, so `home` overstates what survives
  placing. By the rule set beforehand (`home` well above the check) part of `transplant`'s 0.71-0.78 may be the cutting's
  doing; how much is not known.
- **Where this leaves the comparison:** against quiet real whistles, our synthesis scores 0.799 (0.754 through the sea),
  real sound placed by us 0.708-0.715, the check 0.491. About 0.05-0.09 is synthesis; about 0.2 above the check is still
  unexplained, possibly the cutting.

**Next `[DECISION]`:** cut whistles without spectral subtraction (keeping their own noise), so the cutting leaves no hole,
and score them against quiet real whistles; then let cover whistles overlap data whistles as real ones do.

**Third step (2026-12-03, EXP-033): the cleaning was a clue.** `transplant_raw` (the same cuts, without spectral
subtraction) scores 0.618 +/- 0.064 against quiet real whistles (whistle-only network), 0.09 below the cleaned cuts' 0.708:
past the 0.05 set beforehand. Against all reference whistles 0.745 +/- 0.086 (0.782 cleaned). Its features score higher,
0.619 / 0.623 (0.540 / 0.554 cleaned), because the raw cut adds its own noise around the whistle on top of the new noise.

**The picture after three steps** (whistle-only network / features, against quiet real whistles, 1 dB matching):

| | Network | Features |
|---|---|---|
| Check: real against real | 0.491 | 0.466 |
| Real sound placed by us, uncleaned | 0.618 | 0.623 |
| Our synthesis through the simulated sea | 0.754 | 0.623 |
| Our synthesis without the sea | 0.799 | 0.798 |

- **Most of the 0.78 that placed real sound scored was the test's own doing:** the cleaning (about 0.09) and the quiet gap
  (about 0.07). What is left for placed real sound, about 0.13 above the check, is within reach of the raw cut's added
  noise and the spread (up to 0.09).
- **Our synthesis is the main thing left for the network:** 0.754 through the sea against 0.618 for placed real sound,
  about 0.14. For the features, our whistles through the sea already score as placed real sound does (0.623 both).
- **What still differs in our synthesis through the sea** (paired features of EXP-031, the same whistles): contour
  roughness 22.9 Hz against 25.9 real, loudness tilt -2.3 against -3.6 dB (real whistles fade more towards their end),
  mean slope 5,016 against 5,592 Hz/s.
- **The development test from now on** `[DECISION]`: against real whistles with the quiet gap, through the simulated sea,
  with the whistle-only network beside E7's features. E7 stays as frozen.

**Next:** a synthesis fix aimed at those three (finer pitch jitter, the loudness fade, steeper slopes), judged on that test
with real 214 contours, then the quiet gap (cover whistles that overlap data whistles), then WC-R10.

### The synthesis fix (2026-12-03, WC-R15 fourth step): helps on the fair test, not adopted

**What was built:** two sender options, `[realism] jitter_hz` (random pitch jitter per frame on every synthesized whistle) and
`[realism] data_voices` (`"steady"` or `"all"`), both off; with both off the sender reproduced EXP-031's sea-test whistles
exactly (295 of 295). Design, variants, choice rule and adoption path in 8.7, written before the runs.

**Development test** (EXP-034, `experiments/fix_dev.py`): EXP-031's pool and messages through the sea, against the quiet
reference whistles; whistle-only network / features, 1 dB matching.

| Variant | Whistle-only network | Features |
|---|---|---|
| Both off (EXP-031's rows, scored again) | 0.765 +/- 0.052 | 0.623 |
| Jitter 5 Hz | **0.716 +/- 0.038** | 0.570 |
| Jitter 10 Hz | 0.728 +/- 0.051 | 0.562 |
| All voices | 0.755 +/- 0.050 | 0.580 |
| Jitter 5 Hz and all voices | 0.716 +/- 0.048 | 0.587 |
| Jitter 10 Hz and all voices | 0.747 +/- 0.056 | 0.595 |

- **Chosen by the rule: jitter 5 Hz**, 0.038 below the baseline set beforehand (0.754), features 0.053 better. It ties with
  jitter 5 Hz and all voices on the network and wins on the features.
- **The same rows score 0.754 in EXP-032 and 0.765 here:** the network's training on the GPU is not exactly repeatable, so
  each score carries about +/- 0.01 from that alone, besides the spread over splits.
- **All voices fixes the loudness fade** (-3.1 dB against -3.5 real; -2.5 with steady voices) but not the network's score.
- **Jitter barely changes the measured contour roughness** (23.1 to 23.2 Hz at 5 Hz, 24.2 at 10 Hz; real 25.9): the
  detector's tracker smooths most of it away, yet the network's score falls.

**Adoption check** (EXP-035, `fix_dev.py adopt j5`, the sender rule of 8.7 on the deployed sender): E7's AUC against
encounter-214 whistles **0.870 +/- 0.018** against the deployed sender's 0.872 (needed: 0.842 or less); 49 of 50 messages
exact at 10 dB (deployed 49), no wrong text. **Not adopted** ([D-035](../project/DECISIONS.md#d-035)); `jitter_hz` stays 0.
The rule's test (E7's features, no sea, all real whistles, the codebook's shapes) reads duration, span and loudness
roughness first, which jitter does not touch; the many-shape codebook (WC-R10) is aimed at those.

## 1. The idea

A text message is turned into a sequence of synthetic false killer whale whistles. The sequence is sent through an underwater channel, and a receiver turns the whistles back into the exact text.

The whistles must sound like the species, not like a modem. This is biomimetic covert underwater communication. The whistle types come from the VAE-GMM V1 trained in the reproduction, so the trained model becomes the modem's alphabet.

## 2. Overview

```
MESSAGE ENCODER (transmitter)
"MEET AT DAWN" -> bytes -> + CRC-16 -> scramble with key + nonce -> Reed-Solomon -> 4-bit symbols
  -> whistle type from a 16-type codebook -> VAE decoder -> contour -> FM tone + envelope + harmonic
  -> each whistle placed at a key-chosen time and centre frequency, after a 3-whistle preamble -> WAV

CHANNEL ("sending")
WAV -> multipath echoes -> absorption -> Doppler -> + real ocean noise from encounters 214 / 276
       (real whistles included) at a set SNR

MESSAGE DECODER (receiver)
WAV -> whistlepipe detector + tracker -> find preamble -> header (length, nonce) -> expected slots
  -> pick the whistle in each slot -> classify its contour -> symbol, or "erased"
  -> Reed-Solomon (fixes errors and erasures) -> unscramble -> CRC check -> "MEET AT DAWN"
```

This diagram shows format v1, as built through P2. Phase F replaces the 4-bit symbols with the shorter format v2 (section 4.6). The stages stay the same.

## 3. The model it depends on, and the order of work

WhistleCode uses the V1 model files:

- the VAE checkpoint `models/vaegmm/V1_L64_b1e-4_critic_E191/checkpoints/final.pt`;
- the GMM `gmm_K3000/gmm.npz` fitted on that checkpoint's latents.

WhistleCode always reads `final.pt`, never `last.pt`, because `final.pt` only changes once a training run is completely finished. The code does not depend on which model it uses. Everything built from the model (the codebook, the tuned thresholds and the results) is tied to these exact files.

### 3.1 K stays at 3,000

The codebook needs 17 whistle types. The epoch-101 fit already has 203 components holding at least 65 whistles each, enough for a full-rank 64-dimensional covariance. A larger K would only make components smaller and closer together, because the median component already holds 10 whistles and 220 hold fewer than 2. Distinct types come from selection (section 5), not from K. A smaller K is not needed either, unless the section 5 filter finds fewer than 17 candidates.

### 3.2 Development model and final model

`[DECISION]` WhistleCode is built in two stages:

- **Development model, epoch 101:** the current `final.pt`, a byte copy of the epoch-101 `last.pt` (SHA-256 `fcb1a2e6...`), with the current `gmm_K3000/gmm.npz`. P1-P4 are built and debugged on it.
- **Final model, epoch 150:** the `final.pt` of the resumed run (section 3.3), with a GMM refitted on its latents. The full evaluation (P5-P7) runs on it, once.

| Carries over from the development model | Redone on the final model (section 3.4) |
|---|---|
| All the code: framing, error correction, transmitter, channel, receiver, both classifiers, evaluation scripts, tests | The codebook, the tuned thresholds, every result |

Rules for the development model:

- **Smoke tests only:** E1 and the E2 smoke subset (section 8.3). The overnight sweeps, the freezing of settings and the encounter-276 runs wait for the final model, so the full evaluation's detector time (section 8.4) is spent once.
- **No keeper demo recordings.** The final codebook will have different whistle types, so message WAVs made with the development codebook will not decode afterwards.

If training is not resumed after all, the development model is the final model: skip sections 3.3 and 3.4 and go straight to P5.

### 3.3 Training resume to epoch 150 (phase M)

The resume of the remaining 49 epochs happens in the reproduction, not in `whistlecode/`.

1. **Resume on Colab** from the Drive run folder `G:\My Drive\whistle_vaegmm_E191\runs\V1_L64_b1e-4_critic_E191`, with the same configuration (`BATCH = 5772`) and the code bundle already on Drive. This takes about 1.75 A100 hours at the measured 128 s per epoch. What a check on 2026-11-17 found:
   - The Drive `last.pt` is byte-identical to the local one.
   - The Drive checkpoints folder has **no** `final.pt`, and the Drive `train_info.json` still says "running". So the resumed run writes a proper epoch-150 `final.pt` and closes `train_info.json` itself.
   - The `final.pt` trap exists only in the local folder. `train_vae` writes `final.pt` only if it does not exist yet, and `post_training/finalize_run.py` made a local one from epoch 101. Never resume from the local folder without renaming that file first.
   - The resume checks only that the run spec matches. The partial epoch-102 log line at the end of the Drive log is harmless, because only epoch summaries are read.
2. **Copy** the new `final.pt`, `last.pt` and `train_info.json` from Drive to the local run folder, replacing the epoch-101 files.
3. **On the laptop,** with the reproduction's own commands:
   - encode the latents again;
   - refit the GMM at K = 3,000, before anything rebuilds the codebook;
   - recompute the component features;
   - redo Table 1, Table 3, Fig. 12 and Figs. 7-10. Table 6 does not change, because the architecture is the same.

   The epoch-101 results stay in git history. The epoch-101 backups in the Drive run folder (`eval`, `figures`, `gmm_K3000*`) become out of date at this point.

### 3.4 The swap in WhistleCode (phase S)

After phase M:

1. Rebuild the codebook (section 5): about 30-45 minutes, including the confusion pass.
2. Rerun E1 to confirm the system still works end to end.
3. Run P5-P7 on the final model. P5 includes the tuning on encounter 214: classifier choice, erasure thresholds, slot windows and tau. Classifier B's margin depends directly on the GMM, so none of the development-model values are kept.

### 3.5 Pinning

`[DECISION]` The chain of files is checked by hash:

- `build-codebook` checks that the GMM was fitted on latents of this `final.pt`. `latents_mu.json` records the checkpoint's SHA-256, and `gmm.json` records the latents' SHA-256.
- `codebook.json` then records the SHA-256 of `final.pt` and `gmm.npz`.
- Every other WhistleCode command refuses to run if either file has changed since the codebook was built.

This makes the swap safe. Once the new `final.pt` arrives, nothing runs until the codebook is rebuilt, and the in-between state (new VAE, old GMM) is caught as well.

P0 and P3 contain no model, so they do not depend on any of this.

## 4. Message encoder (transmitter)

### 4.1 The shared key and the nonce

Sender and receiver share a key string. Every message also carries a random 1-byte nonce in its header `[DECISION]`. Without a nonce, every message under the same key would repeat the same rhythm and reuse the same scrambler stream.

| Stream | Seeded from | Used for |
|---|---|---|
| header scrambler, preamble and header timing and pitch | SHA-256(key) | the first 15 whistles |
| payload scrambler | SHA-256(key, nonce) | XOR mask for the payload bytes |
| payload timing | SHA-256(key, nonce) | start-to-start interval of every payload whistle |
| payload pitch | SHA-256(key, nonce) | centre frequency of every payload whistle |
| variation | SHA-256(key, nonce) | the random latent offset of every whistle (the receiver never needs this one) |

`[DECISION]` How the streams are derived (as built in P0, `wcode/keys.py`):

- Every stream has its own SHA-256 seed, taken over length-prefixed parts: the domain string `whistlecode/v1`, the part (header or payload), the stream name, the key and, for the payload, the nonce. The streams are therefore independent, and adding a stream later never shifts an existing one.
- The scrambler bytes come from SHA-256 in counter mode, so they never depend on the NumPy version.
- Timing, pitch and variation draws come from NumPy PCG64 generators seeded with the stream's digest.

The scrambler makes the bytes look random, so the whistle sequence never repeats unnaturally, even for a message like "AAAA". It is not encryption, just a shared secret.

The preamble and header still share one rhythm per key, about 11 s. Section 12 lists this as a remaining limitation.

### 4.2 Frame

Sections 4.2 to 4.5 describe format v1, as built through P2. Section 4.6 describes the format that replaces it.

| Part | Content | Whistles |
|---|---|---|
| Preamble | 3 repeats of the reserved signature whistle | 3 |
| Header | payload length L (1 byte) and nonce (1 byte), scrambled with the key-only stream, protected by Reed-Solomon RS(6, 2): 4 parity bytes, correcting 2 wrong or 4 erased bytes | 12 |
| Payload | L message bytes + CRC-16, scrambled with the key-and-nonce stream, then Reed-Solomon with `nsym = max(8, ceil(k / 2))` parity bytes, where k = L + 2 | 2 x (k + nsym) |

- Text is encoded as UTF-8. `[DECISION]` The longest payload is 140 bytes, so the payload always fits one Reed-Solomon codeword (n <= 213 <= 255) and needs no interleaver. The shortest is 1 byte; an empty message is refused.
- `[DECISION]` The CRC is CRC-16/CCITT-FALSE (polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR; check value 0x29B1 for "123456789"). It catches the rare case where Reed-Solomon "corrects" to a wrong codeword.
- Each byte becomes two 4-bit symbols, high nibble first. Each symbol is one whistle.
- Reed-Solomon with `nsym` parity bytes fixes any mix of e wrong bytes and f erased bytes with 2e + f <= nsym. An erased whistle (a missed or ambiguous one) costs half as much as a wrong one, which is why the receiver marks doubtful whistles as erased instead of guessing.

### 4.3 Schedule from the key

- `[DECISION]` Start-to-start intervals are drawn uniformly from 0.55-0.95 s. The codebook's whistles last 100-450 ms (section 5), so consecutive whistles never overlap.
- `[DECISION]` Each whistle's centre frequency is drawn from the centre frequencies of the encounter-191 training whistles (`preprocessed/encounter_191/images.csv`, the same source `infer.training_centre_frequencies` reads), restricted to 5-12 kHz. Because every codebook type spans at most 5 kHz (+/- 2.5 kHz around its centre), every whistle stays within 2.5-14.5 kHz whatever symbol it carries.
- Timing and pitch do not depend on the symbols. The receiver re-creates both from the key and the nonce, so it knows when each whistle comes and roughly at what pitch. This works like frequency hopping and lets it ignore real animals whistling at other times or pitches.
- As built (`wcode/schedule.py`): the 15 preamble and header slots come from the key alone, and the payload slots from the key and nonce, starting one drawn interval after the last header slot. Each pitch is an index into the sorted pool of centre frequencies, so sender and receiver must share that pool.

### 4.4 Making one whistle

For each slot i, with the type of its symbol (the signature whistle in the preamble):

1. Sample a latent from the type's GMM component: z = mu_s + tau * L_s * eps, where L_s is the Cholesky factor of the component covariance and eps comes from the variation stream. `[DECISION]` tau = 0.5 to start; the final value is chosen by measurement (E5). This variation is only meaningful because every codebook component holds at least 32 whistles (section 5), so its covariance has at least 31 directions of real variation rather than the ridge alone. With tau > 0, repeated symbols never sound identical.
2. Decode z with the VAE decoder to a 128 x 128 image, then take its contour with `sonify.image_contour` (threshold 0.05).
3. Synthesise a phase-continuous FM tone at fc_i + contour offset. Add:
   - the amplitude envelope of the synthetic generator (Tukey window with a slow amplitude ripple), ported from `src/whistlepipe/synth/whistles.py`. `[DECISION]` The Tukey taper is drawn from 0.15-0.3 instead of the generator's 0.15-0.6, so the fade-in lasts at most 68 ms and the detector does not find the start late.
   - `[DECISION]` a 2nd harmonic at -12 dB.

   `[DECISION]` The sample rate is 96 kHz and the output is a float32 WAV.
4. **Self-check:** the transmitter classifies the whistle's own contour (from step 2, without running the detector) with classifier A, among all 17 types. `[DECISION]` The shape must also stay within the codebook's duration, span and gap limits. If it fails, the transmitter draws a new eps, up to 20 times, and otherwise falls back to the type's mean (tau = 0).
5. Place the whistle at its slot start time t_i. `[DECISION]` The WAV has 0.5 s of silence before the first whistle and after the last, and its peak is -3 dBFS; the channel sets the SNR afterwards.

All the variation, including the envelope, comes from the message's variation stream, so the same message, key and nonce always give the same audio.

### 4.5 Worked example

"HI" is 2 bytes. With 2 CRC bytes k = 4 and nsym = 8, so the payload is 12 bytes = 24 whistles. With the 12 header and 3 preamble whistles that makes 39 whistles, about 29 s at a mean interval of 0.75 s.

A 20-character sentence: k = 22, nsym = 11, so 33 bytes = 66 whistles, plus 15, giving 81 whistles, about a minute. That is about 2.5-3 bits per second of payload, normal for covert communication that imitates animals. Section 4.6 is the faster format.

### 4.6 Compact format v2 (built 2026-11-18)

"MEET AT DAWN" takes 59 whistles and about 44 s in format v1. Only 24 of those whistles carry the text; the other 35 are parity (16), CRC (4), header (12) and preamble (3). Format v2 makes four changes.

**1. Borrowed real rhythm.** A steady stream gives the message away. On 44 s windows of encounters 191, 214 and 276, a classifier trained on two encounters and tested on the third scored as follows (0.50 = guessing, 1.00 = always caught):

| Timing of the whistles | Detection score |
|---|---|
| Steady gaps of 0.55-0.95 s (format v1) | 1.00 |
| Steady gaps of 0.40-0.60 s (the first v2 idea, dropped) | 1.00 |
| Borrowed real rhythm, data whistles with codebook lengths | 0.66 |
| Borrowed real rhythm, cover whistles dropped where they collide | 0.71-0.78 |
| **Borrowed real rhythm with the rules below** | **0.50** |

`[DECISION]` The rules:

- **Rhythm bank:** the times, lengths, pitches and contours of the real whistles of encounters 191 and 214, in 44 s stretches with at least 10 whistles (about 7 hours). Encounter 276 stays out, as the unseen real reference for the final test. Sender and receiver hold the same bank, pinned by its SHA-256.
- **Where a message sits in the bank:** the key alone picks the stretch for the preamble and header. The key and nonce pick the stretch for the payload, which joins the first one at a real silence of at least 1 s.
- **Every whistle of the stretch is played** at its real time and length. Cover whistles are re-synthesised from their real contours (`preprocessed/encounter_*/contours.npz`).
- **A real whistle can carry data** if it lasts 100-450 ms, no other whistle starts from 60 ms before it to 150 ms after it, and the previous data whistle started at least max(0.35 s, its length + 0.1 s) earlier. About 26 % of the played whistles carry data.
- **A data whistle keeps the real whistle's start and its own shape's length.** The receiver reads the slot times from the bank. (Stretching each shape to the real whistle's length was tested and dropped; see the results below.)
- **Collisions:** a cover whistle that overlaps a data whistle within 1 kHz of its pitch, or follows it within 100 ms at that pitch, moves to another pitch and keeps its time and length. About 10 % of cover whistles overlap a data whistle in this way. Dropping them instead raised the detection score to 0.71-0.78.

The 0.50 is expected, because the played timing is a copy of real timing. It shows only that the rhythm is safe. Whistle shape, loudness and the fact that every whistle comes from one place are separate questions (section 8.5).

**2. Pitch carries 2 extra bits.** `[DECISION]` Each data whistle carries 6 bits: 4 in its shape (16 types) and 2 in its pitch.

- The key draws a position u from 0 to 1 for each slot. The four candidate pitches are the quantiles (b + u) / 4 of the real centre-frequency pool, for b = 0 to 3, and the two data bits choose b.
- Scrambled data uses the four values equally, so the pitches keep exactly the distribution of the real whistles.
- Neighbouring candidates are at least 1,054 Hz apart (median 1,177 Hz). The detector placed whistle pitch within about +/- 100 Hz at 10 dB (10th to 90th percentile).
- The receiver takes the candidate nearest the track's mid-range, then classifies the shape from that pitch. A track more than 500 Hz from every candidate is not a match.
- The preamble carries no data, so its pitch comes straight from the key.

**3. Compact alphabet for text.** `[DECISION]` Text made only of the 32 characters A-Z, space and `. , ? ! -` uses 5 bits per character instead of 8. Anything else, including lowercase letters, is sent as raw UTF-8 bytes. Letters are never changed to capitals, because the receiver must return the exact text.

**4. One whistle = one code symbol.** `[DECISION]` Reed-Solomon works on 6-bit symbols (GF(64)) instead of bytes, so one lost whistle costs exactly one symbol. This change was added after calculation: packing 6-bit whistles into the byte code would have weakened the protection. For example, a 60-character message at 6 % lost and 3 % wrong whistles would fall from 95 % to about 85 % success.

| Part | Content | Whistles |
|---|---|---|
| Preamble | 3 signature whistles | 3 |
| Header | mode (1 bit), a spare bit, length (8 bits), nonce (8 bits) = 3 symbols, scrambled with the key-only stream, RS(7, 3) over GF(64): fixes 2 wrong or 4 lost whistles | 7 |
| Payload | data bits + CRC-16 in 6-bit symbols, scrambled with the key-and-nonce stream; parity = max(8, ceil(data symbols / 2)) per block | data + parity |

- `[DECISION]` A code block holds at most 63 symbols. Longer messages use equal blocks, and their symbols are interleaved in time so a burst of losses spreads across them.
- `[DECISION]` The length counts characters in compact mode and bytes in raw mode, from 1 to 140. The CRC also covers the mode and the length.
- reedsolo 1.7.0 supports GF(64): 1,000 of 1,000 random codewords were repaired within the 2e + f limit.

Data whistles and time from the first to the last of them. The v2 times are medians measured with the rules above on the bank's two encounters (191 and 214). Cover whistles play in between, so about four whistles are heard for every data whistle.

| Message | v1 today | v2 data whistles | v2 time |
|---|---|---|---|
| "HI" | 39 whistles, 30 s | 23 | 30-37 s |
| "MEET AT DAWN" (12 characters) | 59 whistles, 44 s | 31 | 41-51 s |
| 20 characters | 81 whistles, 61 s | 40 | 53-67 s |
| 60 characters | 201 whistles, 151 s | 90 | 120-158 s |
| 140 characters | 441 whistles, 331 s | 190 | 257-350 s |

Hiding the rhythm therefore costs the speed that the other changes gain: short messages take about as long as in v1, and long messages about the same or slightly less.

Calculated message success at the same per-whistle error rates, with independent losses:

| Lost / wrong whistles | 12 characters (v1 -> v2) | 20 characters | 60 characters | 140 characters | 140 raw bytes |
|---|---|---|---|---|---|
| 6 % / 3 % | 89 % -> 99 % | 88 % -> 99 % | 95 % -> 99 % | 98 % -> 99 % | 98 % -> 99 % |
| 10 % / 3 % | 75 % -> 98 % | 69 % -> 97 % | 74 % -> 97 % | 82 % -> 98 % | 82 % -> 98 % |
| 12 % / 4 % | 55 % -> 94 % | 43 % -> 92 % | 33 % -> 91 % | 24 % -> 92 % | 24 % -> 88 % |

These figures assume that pitch bits, stretched shapes and cover whistles do not raise the whistle error rates. The gate test below measures that.

**Gate test (F1), before any format code is written.** Play real bank stretches with their cover whistles, and put the current 16 shapes into the data slots, stretched to the real lengths and placed at the four candidate pitches, 200 times per shape, in encounter-214 noise at 10, 15 and 20 dB. Read every detected data whistle twice: once with the true pitch given and once choosing among the four candidates. `[DECISION]` The format is adopted only if all of these hold at 10 and 15 dB:

- the wrong pitch is chosen for at most 1 % of detected data whistles;
- the predicted v2 message success for 12, 20 and 60 characters, using the measured rates, is at least that of v1 measured in the same noise;
- the rhythm of the tracks the detector finds scores at most 0.60 against real whistles.

**If the gate fails:**

- **Pitch bits are unreliable:** format v2 drops pitch bits and GF(64) and keeps the byte code with the borrowed rhythm and the compact alphabet. "MEET AT DAWN" then needs 51 data whistles, about 70-85 s.
- **Stretched shapes cannot be read:** data whistles keep their codebook lengths. The rhythm score then rises to about 0.66, which fails the 0.60 pass mark, and the write-up reports that failure.

**Gate result, 2026-11-18: FAILED** on wrong pitch and on message success; rhythm passed. About 3,200 data whistles per SNR, on the epoch-101 codebook (`experiments/f1_gate.py`). The 20 dB column is not part of the gate.

| Measure | 10 dB | 15 dB | 20 dB |
|---|---|---|---|
| Whistles lost / wrong, format v1 | 11.6 % / 4.1 % | 6.3 % / 2.0 % | 6.7 % / 2.6 % |
| Whistles lost / wrong, v2 with the true pitch given | 21.6 % / 10.3 % | 17.9 % / 5.8 % | 17.4 % / 5.5 % |
| Whistles lost / wrong, v2 choosing among four pitches | 21.4 % / 11.1 % | 17.8 % / 6.3 % | 17.3 % / 5.9 % |
| Wrong pitch (limit 1 %) | 2.52 %, fail | 1.41 %, fail | 1.30 % |
| Predicted success, 12 characters, v1 -> v2 | 56 % -> 35 %, fail | 94 % -> 73 %, fail | 90 % -> 77 % |
| Predicted success, 20 characters, v1 -> v2 | 44 % -> 20 %, fail | 94 % -> 63 %, fail | 89 % -> 68 % |
| Predicted success, 60 characters, v1 -> v2 | 35 % -> 4 %, fail | 98 % -> 45 %, fail | 96 % -> 52 % |
| Rhythm score on quiet noise (limit 0.60) | 0.55, pass | 0.56, pass | 0.61 |
| Rhythm score on all noise (for information) | 0.66 | 0.66 | 0.69 |

What the result means:

- **Pitch bits are not the main problem.** Even with the true pitch given, v2 loses almost three times as many whistles as v1 at 15 dB. The losses come from the stretched shapes, the cover whistles, or both; this test cannot separate them.
- **The byte-code fallback is not applied.** With the measured rates it would be worse than the format tested: 34 % predicted success for 12 characters at 15 dB, against 73 %.
- **Not yet tried:** the codebook was chosen for its original lengths, and the erasure threshold was not tuned for stretched shapes.
- F2 was put on hold after this run. The final gate run below settled the design.

**Follow-up test, 2026-11-18: stretching causes the loss, not the cover whistles.** The same 1,600 data whistles per SNR were played four ways, at real bank times, with the four-pitch format (`experiments/f1b_diagnose.py`). The repair budget is lost + 2 x wrong whistles per data whistle, with the true pitch given; lower is better.

| Condition | Repair budget, 10 dB | Predicted success for 12 / 20 / 60 characters, 10 dB | Repair budget, 15 dB | Predicted success for 12 / 20 / 60 characters, 15 dB |
|---|---|---|---|---|
| Format v1 (reference) | 0.198 | 56 % / 44 % / 35 % | 0.103 | 94 % / 94 % / 98 % |
| Shapes at their own length, no cover whistles | 0.181 | 94 % / 92 % / 91 % | 0.120 | 98 % / 98 % / 98 % |
| Shapes at their own length, with cover whistles | 0.214 | 90 % / 86 % / 82 % | 0.153 | 97 % / 96 % / 96 % |
| Stretched shapes, no cover whistles | 0.406 | 38 % / 24 % / 6 % | 0.292 | 73 % / 63 % / 46 % |
| Stretched shapes, with cover whistles | 0.437 | 30 % / 16 % / 2 % | 0.316 | 66 % / 54 % / 33 % |

- **Cover whistles cost little:** they add about 0.03 to the repair budget.
- **Stretching more than doubles the repair budget.** Whistles stretched by almost nothing (0.75 to 1.25 times) still score 0.28 at 15 dB, against 0.12 at their own length. The likely cause is that the current 16 types are told apart partly by their length, and a stretched whistle no longer has that clue. This explanation is not yet tested.
- **Wrong pitch stays over the 1 % limit in every condition** (1.4 % to 2.7 %), even without stretching or cover whistles. Its cost in message success is small, but the limit still stands.

**Final gate run, 2026-11-18: own-length whistles.** The same test and limits as F1, with data whistles at their own lengths (`experiments/f1_gate.py --own-length`). The results are in the "Final idea" section at the top of this plan.

- **Reliability recovered:** at 15 dB, predicted success for 12 characters is 97 %, against 73 % with stretched shapes.
- **The rhythm still passes after the detector:** 0.56 at 10 dB and 0.55 at 15 dB on quiet noise. The earlier figure of about 0.66 was measured before the detector and did not hold.
- **The gate still fails by its rules:** wrong pitch is 2.13 % at 10 dB and 1.53 % at 15 dB (limit 1 %), and a 60-character message at 15 dB is predicted at 96.2 % against 97.0 % for v1.
- **Decision:** stretching is dropped. No further gate tests are run before the pipeline is built, and the two misses stay open as known gaps.

## 5. The whistle alphabet (codebook)

Built from the model in use (section 3.2): first on the development model, then rebuilt on the final model. K = 3,000.

1. **Eligible components.** `[DECISION]` Only components holding at least 32 whistles (N_k >= 32). Smaller components have covariances stuck at the ridge, so the variation in section 4.4 would do nothing and a shape-stability check would pass trivially. The epoch-101 fit has 539 such components. (The first version required 65 whistles; on epoch 101 that left only 20 components after the shape filter, too few to choose 17 from. At 32 the covariance still has at least 31 directions of real variation.)
2. **Filter.** Decode each eligible component's mean and 32 samples, extract the contours, and `[DECISION]` keep a component when:
   - its mean decode gives one clean contour, with no gaps longer than 3 columns;
   - its duration is 100-450 ms (the mean decodes are short, median 128 ms, and 100 ms whistles were detected at 10 dB);
   - its frequency span is 300 Hz to 5 kHz;
   - its samples stay close to its mean (median DTW distance below the median over all eligible components).
3. **One confusion pass.** Send every remaining candidate 50 times through the channel at 10 dB SNR on encounter-214 noise (even-index files). Classify each received whistle against all candidates with classifier A, which gives one confusion table. `[DECISION]` Candidates detected in less than 80 % of their sends are dropped. (The first version used 5 dB, where the detector found almost no whistles in the readiness probe.)
4. **Select 16 + 1.** Pick 17 types greedily so that the worst confusion between any two chosen types is as low as possible, breaking ties by the larger DTW distance. The candidate least confused with the other 16 becomes the signature whistle (preamble only), and the other 16 carry symbols 0-15.
5. **Verify.** Send each of the 17 types 200 times under the same conditions. If any pair is confused more than 2 % of the time, replace the worse type of that pair with the next candidate and verify again.
6. **Outputs:**
   - `codebook.npz`: component ids, mean latents, Cholesky factors, template contours, symbol mapping;
   - `codebook.json`: lineage (model hashes, settings, the confusion table);
   - a gallery: each type's contour plot and WAV.

**Fallback.** If fewer than 17 candidates survive, because the decodes are too blurry, the types come from medoids of real contours in `preprocessed/encounter_191` instead. The rest of the plan is unchanged, except that the VAE is not used at transmit time and tau has no meaning.

## 6. The channel ("sending")

The channel acts on the signal in this order: multipath, absorption, Doppler, then noise. The noise is added last because it was recorded at the hydrophone and has already been through the sea.

| Effect | How |
|---|---|
| Multipath | Image method: direct, surface (reflection -0.9), bottom (0.4) and surface-bottom paths. `[DECISION]` Water depth 50-1,000 m, source depth 5-30 m, receiver depth 5-50 m, range 0.2 / 0.5 / 1 / 2 km. Amplitude falls as 1/path length; delays are applied as fractional delays. |
| Absorption | Thorp's frequency-dependent loss over each path's length. |
| Doppler | Time-scaling by 1/(1 + v/c) with c = 1,500 m/s, v drawn from +/- 3 m/s. |
| Noise | Real channel-0 audio, resampled 500 to 96 kHz (polyphase 24/125) and high-passed at 2 kHz with the reproduction's 4th-order zero-phase Butterworth. **Encounter 214** for tuning, **encounter 276** for the final test. Encounter 191 is never used as noise, because the VAE trained on it. The noise contains real whistles, a realistic source of interference. Each file is tagged "quiet" or "busy" by its old-detector whistle count (from `preprocessed/`), as metadata for breakdowns. |
| SNR | Narrowband, as in the synthetic generator. Each whistle's direct path is scaled so that its level in its own 93.75 Hz bin is the target SNR above the median noise level in that bin; the echoes keep their relative gains. Swept from -5 to +25 dB in 2.5 dB steps. |
| Air test (optional) | Play the WAV through the laptop speaker and record it with the laptop microphone, as a real demonstration. |

`[DECISION]` The "clean" condition (E1) is never digital silence. It uses faint white noise at 40 dB SNR. In pure silence the detector's local noise floor drops to about -240 dB, so the faint spread of energy around a whistle would look strong. The detector never saw that in training, and the tracker drops frames where more than 30 % of the band is active.

Messages longer than one noise file use consecutive files of the same encounter (files follow each other with no gaps).

## 7. Message decoder (receiver)

P4 builds the receiver for the format phase F settles. With format v2 (section 4.6), the slots and their lengths come from the rhythm bank, cover whistles are ignored, the header has 7 whistles, slot matching and classification choose among the four candidate pitches, and Reed-Solomon works on 6-bit symbols. The steps below are otherwise unchanged.

1. **Detect.** Run the reproduction's S1-S7 chain (`whistlepipe.infer.preprocess`, with ridgenet-v2c and its tracker) on the received WAV. This gives every whistle track with its start time, frame-by-frame frequency contour and centre frequency.
   - `[DECISION]` Long recordings are processed in 60 s blocks with a 2 s overlap, and duplicate tracks in the overlaps are merged.
   - Every trial's tracks are cached. Tuning the classifiers, erasure thresholds and slot windows reuses them and never reruns the detector.
2. **Synchronise.**
   - Every track that classifies as the signature whistle is a candidate preamble start.
   - For each candidate, check whether the other two preamble slots (from the key's timing) also hold signature-like tracks.
   - Accept the best candidate with at least 2 of 3. This fixes the time origin t0.
3. **Header.** Match and classify the 12 header slots (steps 4 and 5) and decode RS(6, 2). This gives the length and the nonce, and from the nonce the payload's slot times and pitches. If the header fails, the message is lost.
4. **Slot matching.** For each expected slot, take a track that:
   - starts between 60 ms before and 150 ms after the expected time `[DECISION]` (late starts are the common error, and the next whistle starts at least 550 ms later, so the windows never overlap);
   - has its centre within +/- 1.5 kHz of the expected pitch `[DECISION]`.

   If several qualify, take the one with the closest start; ties go to the longer track. An empty slot is marked **erased**. A running linear fit of observed against expected start times, over confident matches only, corrects clock drift from Doppler. (Built in WC-R2, 2026-11-21, as a time-scale search plus a whole-message linear fit: "Drift correction" at the top of this plan, and section 13.)
5. **Classify.** Two classifiers are built. The one with the lower symbol error on encounter-214 noise becomes the default; both are reported.
   - **A, DTW templates:** DTW distance between the track's contour and each template contour, plus a duration term. Measured on encounter-214 noise at 10 dB (17 types x 40 sends) during P1:
     - `[DECISION]` The track's offsets are measured from the centre frequency the key gives for its slot, not from the track's own mid-range. The detector trims faint ends (median 21 ms shorter at 10 dB), which shifts a re-centred track; correct calls rose from 59 % to 79 %.
     - `[DECISION]` The duration term is asymmetric: 0.5 Hz per ms when the track is shorter than the template, 2 Hz per ms when it is longer.
     - `[DECISION]` Erased when best distance / second-best > 0.85.
     - Together these lowered the repair budget used per whistle (2e + f) from 0.29 to 0.21 at 10 dB.
   - **B, VAE encoder + GMM:** build the track's S8 image, encode it with the VAE encoder, and score it under the 16 chosen GMM components. The S8 image is a clean re-rendering of the detected contour, not the noisy spectrogram, so B sees exactly the information A sees and differs only in how it measures distance. It is kept as the reproduction-native comparison. Because the component covariances are narrow, its posteriors sit near 0 or 1 and cannot flag doubt. `[DECISION]` B therefore erases a call when the log-likelihood gap between the best and second-best component is below 10 nats (starting value).

   Both erasure thresholds are tuned on encounter 214.
6. **Repair and check.** Decode the payload with Reed-Solomon, passing the erased positions, then unscramble. Check the CRC. Only a passing CRC releases the text.
7. **Report:** the text (or "failed"), whistles detected, slots matched, erasures, bytes corrected, CRC result, and the time and frequency of every slot.

## 8. Evaluation

Every test message is generated, so the true text is known. No listening labels are needed.

### 8.1 Test messages

`[DECISION]`

- **Sweep set:** 50 messages per test point, random payloads of 8-32 bytes (about a minute of audio each).
- **Full set:** 200 messages, 150 random-byte payloads of 4-64 bytes and 50 English sentences in capitals, so that format v2's compact alphabet is tested too. Used only for E1 and the frozen final run.

Each trial uses a new random key, a new nonce and a new channel draw.

### 8.2 Reliability measures

- Sync success rate and header success rate.
- Symbol error rate (among whistles not erased) and erasure rate.
- Byte error rate before Reed-Solomon.
- **Message success rate:** exact text and CRC passed.
- **False accepts:** CRC passed but the text is wrong. Must be 0.
- Throughput: payload bits per second of airtime.
- **No-message test:** run the receiver on 50 minutes of noise-only audio from encounter 276 with random keys. Any accepted message is a false alarm. Must be 0.

### 8.3 Experiments

| ID | What varies | Noise | Messages |
|---|---|---|---|
| E1 | Clean (40 dB white noise, no channel effects) | white | full set |
| E2 | SNR -5 to +25 dB (13 points), quiet vs busy files | 214, then 276 | sweep set |
| E3 | Multipath range (4) x SNR 5, 10, 20 dB; Doppler drawn per trial | 214, then 276 | sweep set |
| E4 | Format v1 vs v2 x 5 SNRs (0-20 dB): speed vs reliability | 214 | sweep set |
| E5 | Variation tau = 0 / 0.25 / 0.5 / 1 x 5 SNRs: naturalness vs reliability | 214 | sweep set |
| E6 | Classifier A vs B, on the cached E2 tracks | 214, then 276 | (reuses E2) |
| E7 | Covertness (8.5), on the coded whistles detected in E2 | 276 | (reuses E2) |
| E8 | Baseline modem (8.5), 13 SNRs | 214, then 276 | sweep set |
| E9 | Rhythm test (8.5): 44 s windows of detected tracks, coded streams vs real whistles | 276 | (reuses E2) |
| Final | Frozen settings, SNR 10 dB, no multipath | 276 | full set |

All of the table above runs on the final model. Defaults (tau, classifier, erasure thresholds, slot windows) are chosen on encounter 214, written into `config.toml` and frozen. Only then do the encounter-276 runs start.

On the development model only two smoke tests run `[DECISION]`:

- E1;
- the **E2 smoke subset:** SNR 5, 10 and 20 dB, 10 sweep-set messages each, on quiet encounter-214 files.

Together they take under an hour of detector time.

Possible later upgrade, measured before adoption: overlapping whistles.

### 8.4 Computing budget

The detector (S2-S9) takes about 5-10 s per minute of audio on the laptop: 0.6-1.5 s per 8 s clip in the two saved runs in `runs/infer/`.

| Work | Audio | Detector time |
|---|---|---|
| P1 confusion pass (<= 203 candidates x 50) | about 2 h | 10-20 min |
| P1 verification (17 x 200) | about 45 min | 4-7 min |
| E4 codebook verifications (8 + 32 + 64 types x 200) | about 4.3 h | 20-45 min |
| E1 (200 messages) | about 5 h | 25-50 min |
| E2 (13 x 2 x 50, two encounters) | about 43 h | 3.5-7 h |
| E3 (12 x 50, two encounters) | about 20 h | 1.7-3.3 h |
| E4 and E5 (20 x 50 each, one encounter) | about 33 h | 2.8-5.6 h |
| E8 (13 x 50, two encounters) | about 22 h | 1.8-3.6 h |
| Final run + no-message test | about 6 h | 0.5-1 h |
| **Total** | | **about 11-23 h**, run unattended (overnight) |

E6 and E7 reuse the E2 tracks and cost no detector time. The budget is for the final model. The development-model smoke tests and the P1 runs on the development model add about 1.5 hours.

This table is the original estimate, for format v1 at 5-10 s of detector time per minute of audio. Two things have since made it too high: the detector measured about 2.5 s per minute when the dataset was built, and the borrowed rhythm makes format v2 messages in the sweep set about 1.3 times as long as in v1. The revised estimate for the full evaluation is about 5-8 hours of detector time.

### 8.5 Covertness and the baseline

Covertness asks whether the coded whistles can be told apart from real ones. Each measure compares coded whistles, as detected by the receiver in E2, with real whistles from encounter 276. Two real references are used:

- **all** real whistles;
- **in-range** real whistles: those within the codebook's limits (duration 100-450 ms, span 0.3-5 kHz, centre 5-12 kHz).

Against all whistles a classifier can win from the limits alone. The in-range comparison isolates whether the shapes themselves look real.

- **Feature distance:** Wasserstein-1 distance for each of the reproduction's 7 contour features (L, f_min, f_max, df, f_start, f_end, f_c).
- **Likelihood:** mean GMM log-likelihood of the VAE-encoded latents, coded vs real.
- **Discriminator:** a classifier (scikit-learn gradient boosting) trained to tell coded from real on the per-whistle features. 5-fold cross-validated ROC AUC: 0.5 means indistinguishable, 1.0 means obvious.
- **Rhythm (E9):** a classifier trained to tell coded streams from real whistles using 11 timing features of 44 s windows: rate, spacing, irregularity, burstiness, silences, overlap and clumping. It reads the tracks the detector finds, and encounter 276 is the unseen real reference.
- **Not measured:** loudness patterns, and whether a hydrophone array could show that every whistle comes from one place. The write-up states both as limitations.

**Baseline modem:** identical framing, key, nonce, schedule and receiver, but the 16 whistle shapes are replaced by 16 straight-line chirps of 200 ms with evenly spaced slopes from -1.5 to +1.5 kHz `[DECISION]`. The four pitch candidates stay, because 64 constant tones between 5 and 12 kHz would sit only about 110 Hz apart. The baseline should be at least as reliable and clearly artificial. Comparing it with WhistleCode shows the price paid for sounding natural.

### 8.6 Pass marks `[DECISION]`, frozen before the encounter-276 runs

| Test | Pass mark |
|---|---|
| E1 clean | 100 % of the 200 messages exact |
| Final run: encounter 276, SNR 10 dB, no multipath | >= 95 % of messages exact |
| False accepts and no-message false alarms | 0 |
| E7 discriminator AUC against in-range real whistles (chosen tau) | <= 0.75 |
| E9 rhythm detection score against real whistles of encounter 276 | <= 0.60 |

A failed mark is reported as failed, with the measured value; it is never rewritten as a pass.

### 8.7 Second round: protocol and pass marks v2 `[DECISION]`, frozen 2026-11-21 before any second-round work

The project now presents WhistleCode as covert biomimetic communication. Its threat model and current claims are in [`THREAT_MODEL.md`](THREAT_MODEL.md). The second round works on the sea channel, shape covertness and baselines, adds an in-air test and a listening test, and then reruns the whole evaluation once as **campaign v2**. Everything in this section is fixed before that work starts, and it follows the same rule as 8.6: a mark is never moved and a failure is reported as measured.

| Step | Work |
|---|---|
| R0 | Threat model, claims and this section (done 2026-11-21) |
| R1 | Literature: the base paper's references [1]-[11]; comparison table and novelty statement (done 2026-11-21: [`RELATED_WORK.md`](RELATED_WORK.md)) |
| R2 | Sea channel: Doppler and clock-drift correction in the receiver |
| R3 | Shape covertness: diagnosis, epoch-150 voice ablation, tau and codebook selection |
| R4 | Baselines and listeners: matched-filter modem, listening test, likelihood under the species model |
| R5 | In-air test between two computers |
| R6 | Freeze, then campaign v2 |
| R7 | Documents and project page reframed |
| R8 | Write-up and review |

**Data hygiene**

- Development in R2-R4 uses encounter-214 noise and encounter-214 real whistles only. During development, shape covertness is measured against in-range encounter-214 whistles with the E7 features and classifier.
- Encounter 276 is used only by campaign v2. Its v1 results are known, but nothing is tuned on it.
- **Optional fresh test encounter:** encounter 308, which WhistleCode has never used. It needs every fifth raw file (33 files, about 6 GB) downloaded from NOAA's public bucket, and the download needs the owner's approval. If those files are present, campaign v2 repeats the final run on encounter-308 noise and the E7 test against encounter-308 whistles.
- Campaign v2 generates its messages from seed **20261205**, which no development run may use. v1's seed 20261120 is not reused either. v1's records stay in `outputs/paper/`; campaign v2 writes to its own folder and never overwrites them.

**Adoption rules for second-round changes** (decided on encounter 214 only):

- **Sender** (voice model, codebook, tau): adopted only if the shape AUC against encounter-214 whistles falls by at least 0.03 (about twice v1's split-to-split s.d. of 0.013), and exact messages at 10 dB (sweep set) fall by at most 2 of 50.
- **Receiver:** adopted only if it improves the condition it targets, costs at most 1 of 50 messages at each of 5, 10, 15 and 20 dB of the encounter-214 sweep, and keeps wrong text at 0.
- The epoch-150 voice (Delphi) is one such sender change. Its codebook is built in a separate folder, and if it is adopted, campaign v2's frozen record pins the epoch-150 files.

**Pass marks v2** (campaign v2 unless marked):

| Id | Test | Pass mark |
|---|---|---|
| E1 | Clean channel, full set | 100 % exact (unchanged) |
| Final | Encounter 276, 10 dB, full set | >= 95 % exact (unchanged) |
| False | Wrong text accepted, wrong-key messages, messages found in noise without one | 0 (unchanged) |
| E7 | Shape AUC against in-range encounter-276 whistles, deployed sender | <= 0.75 (unchanged) |
| E9 | Rhythm AUC against encounter 276, for the stream on its own and inside encounter-276 noise at 10 dB | <= 0.60 for both (unchanged) |
| D | Doppler alone, encounter 276, 15 dB, sweep set, closing speeds -2, -1, -0.5, +0.5, +1 and +2 m/s | >= 90 % exact at every one of the six speeds |
| S | Random sea per message (as E3 `sea`), encounter 276, 20 dB, sweep set | >= 80 % exact |
| A | In-air test (R5) | >= 18 of 20 messages exact, and no wrong text |
| L | Listening test (R4) | The 95 % Wilson interval of the pooled accuracy includes 50 % |
| F308 | Encounter 308, 10 dB, full set (only if downloaded) | >= 95 % exact |

Reported without a mark: closing speeds of ±3 m/s, random sea at 5 and 10 dB, the echo-only ranges, the matched-filter modem, the Delphi ablation, E7 against encounter 308, and the likelihood under the species model.

**New tests, defined now:**

- **In-air test (A):** two laptops 2 m apart in an ordinary quiet room. One plays the sent WAV through its speaker at a comfortable listening level, set once before the first message and never changed. The other records it with the project page's Record button (`serve --lan`), with the key typed beforehand. The messages are the first 20 of the v2 sweep set. Also reported, without a mark: 10 messages each at 1 m and 4 m.
- **Listening test (L):** two-alternative forced choice. Each pair holds two 30 s clips of encounter-276 recordings. One clip is untouched; the other has a WhistleCode message added at 15 dB, with the whole clip lying inside the message. The order is random. Listeners hear audio only, on headphones, with no training and no feedback. There are 10 listeners with 20 pairs each, drawn from the v2 sweep set's messages without repeats, which gives exactly 200 judgements, fixed in advance. Listeners are volunteers, anonymous, and no personal data is stored.
- **Matched-filter modem (R4):** the same frame, Reed-Solomon code and 16 chirps x 4 pitches as the E8 baseline, but at a steady 0.5 s symbol spacing with no cover whistles. It has its own receiver, which correlates against the 64 chirp-pitch templates at the known symbol times after start-signal synchronisation. It is run as an SNR sweep in encounter-276 noise with the sweep set, as a reliability reference only.

**Added 2026-11-21 after R1** (reported only; no pass mark is added or changed). These make campaign v2 comparable with published schemes ([`RELATED_WORK.md`](RELATED_WORK.md) section 3):

- SNR given in in-band terms (signal power against all noise in 2.5-14.5 kHz) beside the narrowband SNR;
- the whistle (symbol) error rate before repair, against SNR;
- the share of coded data whistles that a whistle-against-noise classifier accepts as whistles;
- the ECSM3 covertness score, if its definition can be obtained.

Definitions `[DECISION]` (added the same day, after the R1 review, and before any second-round work):

- **In-band SNR, per trial:**
  - **Formula:** 10 log10((A^2 / 2) / P), as in [`experiments/snr_inband.py`](experiments/snr_inband.py).
  - **A** is the amplitude `through_channel()` gives the quietest data whistle for the trial's narrowband SNR.
  - **P** is the mean power of the trial's noise level window (`channel.level_window_s`) after an 8th-order zero-phase Butterworth band-pass to 2.5-14.5 kHz.
  - **Reporting:** results give, per condition, the median and the 5-95 % range over trials.
  - **Measured beforehand** on 12 files per encounter (narrowband minus in-band):
    - encounter 214: 22.3 dB median (20.6-33.4);
    - encounter 276: 25.3 dB median (23.0-43.2).
- **Whistle-against-noise classifier,** the weaker test used by Bilal *et al.* 2026:
  - **Model:** a small CNN (two convolutional layers, as theirs) on 0.5 s log-spectrogram patches of 2-16 kHz.
  - **Training data:** encounter-214 recordings only. The whistle class is patches centred on real whistles that the reproduction's detector finds. The noise class is patches at random times with no detected track within 0.5 s.
  - **Acceptance:** a patch counts as accepted when the whistle probability exceeds 0.5.
  - **Reported:** the share accepted among coded data whistles detected in encounter-276 noise at each campaign SNR, beside the share among real encounter-276 whistles.
  - **Difference from theirs:** their noise class also held music and boat noise. This one holds only what the sea recordings contain.

**Added 2026-12-02 (WC-R9), before any run of it** (reported only; no pass mark and no adoption rule is added or changed;
[D-033](../project/DECISIONS.md#d-033)). E7's classifier sees 14 hand-made features. Development now also uses a stronger
detector and measures what limits the score, with `experiments/floors_dev.py`, on encounter 214 only:

- **Stronger detector `[DECISION]`:** a small neural network on a spectrogram patch of each whistle, 2-20 kHz by 0.64 s, in
  decibels above each frequency bin's median level (which removes the steady colour of the sea), trained and tested on the
  same signal-to-noise bands and the same recording-disjoint halves as E7: 5 splits, fixed training settings. E7's own
  classifier is scored on the same whistles.
- **Context control:** the same network on patches whose whistle and harmonics are replaced by noise drawn from the same
  patch, so the score left is background and neighbouring sounds, not the whistle.
- **Sides, each against real encounter-214 whistles (all 124 recordings):**
  - real whistles of encounter 191 (40 recordings): two real encounters;
  - real encounter-191 contours played by our sender in the data slots: what a perfect shape model would score;
  - whole-mixture samples (tau 1, components by weight, no codebook), with and without real wobble: the model's voice;
  - the current sender, and the same with recorded voices from encounter 191 only. The realism library holds voices from
    both encounters, so the current sender shares material with the real side;
  - a check that is not a result: real whistles of even against odd recordings, which should score near 0.5.
- **Coded whistles:** 24 messages per SNR at 15 and 20 dB of encounter-214 noise (twice EXP-021's), seed 20261202.
- **What is read off:** real 191 against 214 is roughly the floor a better model cannot pass; contours above that is the
  rendering's share; the mixture above the contours is the model's; the current sender above the mixture is the codebook's.

**Added 2026-12-03 (WC-R15, first step), before any run of it** (reported only; nothing is adopted from it). WC-R9 found
that real encounter-214 contours played by our sender still score 0.883 (whistle-only network) and named three possible
causes: our synthesis, the missing sea channel, and contours tracked twice. `experiments/playing_dev.py` separates them on
encounter 214 only, seed 20261203 `[DECISION]`:

- **Recordings `[DECISION]`:** encounter 214's recordings are split once at random into a source half and a reference half.
  Every played whistle comes from the source half; every score is against the real whistles of the reference half (from
  EXP-030's rows), so no whistle is on both sides. Check: real source-half whistles against the reference half.
- **Pool `[DECISION]`:** the in-range real whistles of the source half at 15 dB or more above the noise (clean enough to cut
  out), each used once, in a fixed random order. Messages of 12 characters are sent, alternating 15 and 20 dB of
  encounter-214 noise, until the pool runs out. Every version plays the same whistle in the same slot of the same message,
  in the same noise, at the whistle's own pitch: the versions are paired and differ only in how the whistle is made.
- **Versions:**
  - `synth`: the whistle's tracked contour played by our sender (recorded voice, as deployed);
  - `synth_sea`: the same through the simulated sea (`sea.draw` per message, closing speed 0, so echoes and absorption only);
  - `transplant`: the real whistle's own sound, cut out of its recording (2nd and 3rd harmonics included, its echo tail
    kept for 20 ms), with the noise in the cut reduced by spectral subtraction `[DECISION]`;
  - `synth_rough`: as `synth`, with the contour's deviation from its cubic fit made 1.5 times larger `[DECISION]`.
- **Scores:** E7's features and the whistle-only network of WC-R9, both at 1 dB SNR matching, and shape features alone.
- **What is read off:**
  - `transplant` near the check: nothing is wrong with placing a whistle into a message, and the gap is in how ours
    are made. `transplant` high as well: the gap is in the test or the placement, not in the synthesis;
  - `synth` above `transplant`: the cost of synthesis plus tracking twice;
  - `synth_sea` against `synth`: what echoes change;
  - `synth_rough` against `synth`: whether rougher contours help.

**Added 2026-12-03 (WC-R15, second step), before any run of it** (reported only; nothing is adopted from it). The first step
found that the whistle-only network catches even real sound placed into our messages (0.784). `experiments/edges_dev.py`
tests three suspects, on encounter 214 only, with the first step's pool, messages and halves:

- **Edges:** `transplant_wide` cuts each pool whistle 8 frames (43 ms) earlier and later than the tracker's ends, fading in and
  out over those frames `[DECISION]`, and sends it in the same slots and messages as `transplant`.
- **Quiet gap:** the bank places a data whistle only where no other whistle starts from 60 ms before it to 150 ms after it.
  Each side is also scored against only those reference whistles that meet the same rule (`[bank] slot_early_s`,
  `slot_late_s`), with the check made the same way.
- **Cutting traces:** `home` cleans each pool whistle exactly as for `transplant` but leaves it in its own recording at its
  own place (the cells cut out are replaced by their cleaned version), then detects again.
- **Scores:** E7's features and the whistle-only network, both at 1 dB SNR matching. `transplant`, `synth` and `synth_sea`
  are the first step's rows, scored again here.
- **What is read off** (a difference counts only from 0.05, about the splits' spread):
  - `transplant_wide` at least 0.05 below `transplant`: the edges are a clue;
  - against the quiet-gap reference at least 0.05 below against all: the quiet gap is a clue;
  - `home` near the check: cutting leaves no trace the network uses; `home` well above it: the first step's `transplant`
    score is partly the cutting's doing, not the placing's.

**Added 2026-12-03 (WC-R15, third step), before any run of it** (reported only). The second step's cutting test was not
clean. `edges_dev.py` gains `transplant_raw`: each pool whistle cut out with the same cells as `transplant` but without
spectral subtraction, so it keeps its own noise and leaves no hole `[DECISION]`; sent in the same slots, messages and noise.
Scored as in the second step. **Read off:** `transplant_raw` at least 0.05 below `transplant` against the quiet reference
(0.708, whistle-only network): the cleaning was a clue; otherwise the clue is in the placing.

**Added 2026-12-03 (WC-R15, fourth step: the synthesis fix), before any run of it.** Two sender options, off by default, so
the sender is unchanged until one is adopted:

- `[realism] jitter_hz` `[DECISION]`: a random pitch jitter, this many Hz rms per frame, independent from frame to frame,
  drawn from the key's stream and added to the contour of every synthesized whistle (data and cover) before it is played.
  5 Hz is the estimate that closes the measured roughness gap (frame-to-frame roughness is the spread of the second
  difference; sqrt(25.9^2 - 22.9^2) = 12 Hz more, and white jitter of s Hz adds about 2.45 s).
- `[realism] data_voices` `[DECISION]`: `"steady"` (as now: data whistles use only voices that stay above -9 dB through their
  middle 80 %) or `"all"` (any recorded voice, as cover whistles). Steady voices fade less, which matches the loudness fade
  measured (-2.3 dB against -3.6 real).

**Development test** (`experiments/fix_dev.py`, encounter 214 only): EXP-031's pool, messages and noise, all through the
simulated sea, scored against the quiet reference whistles of EXP-032 with the whistle-only network and E7's features (1 dB).
Variants: jitter 5 and 10 Hz, each with steady and with all voices, and all voices alone. With both options off the run must
reproduce EXP-031's `synth_sea` rows exactly (a check of the change, not a result).

**Choice rule, set now:** the variant with the lowest whistle-only score is chosen if it is at least 0.03 below the
baseline (0.754) and its features score at most 0.03 above the baseline's (0.623); otherwise none is.

**Added 2026-12-03 (WC-R16, a receiver for a loudspeaker in a room), before any run of it.** The owner's informal in-air try
(phone speaker to laptop microphone) failed at the header. Its recording, against the file played: constant offset 0.069 s,
no drift; the receiver took a frame start 86 ms late; 181 tracks against 33 (68 overtones at 2x or 3x a whistle's pitch that
the file does not hold, 14 echo tails, 69 with nothing sent there); 2nd harmonic -21.8 dB against -32.6; the whistle's band
16 dB above the room's noise 30-150 ms after a whistle ends (43 dB under the whistle); and the detector gave almost no
response to some loud whistles. The key was not stored, so that recording cannot be decoded again here.

- **Simulated speaker and room** (`experiments/inair_dev.py`, `[DECISION]` values): the sent file through a memoryless
  speaker nonlinearity y = x + a2 x^2 + a3 x^3, with a2 and a3 set so a whistle's 2nd and 3rd harmonics reach the
  recording's -22 and -39 dB; then a room: the direct sound plus an exponentially decaying noise tail (reverberation time
  0.4 s) scaled so the band 30-150 ms after a whistle sits 43 dB under it; then encounter-214 noise at 30 dB, as loud as a
  near speaker in a quiet room allows here. 50 sweep-set messages from development seed 20261208.
- **Receiver options, off by default:**
  - `[receiver] drop_overtones`: before the frame search, a track whose pitch is 2 or 3 times that of other tracks sounding at
    the same moments (within 3 %, on at least 70 % of its frames, the other tracks may be several pieces) is dropped;
  - `[receiver] drop_echo_tails`: a track that starts within 60 ms of another track's end, within 300 Hz of that track's last
    pitch, and lasts under 120 ms is dropped.
- **Variants:** neither, overtones only, overtones and tails. Reported: exact messages, the stage each failure reached, the
  frame-start error, and the tracks per message, against the same messages without the speaker and room.
- **Adoption (the receiver rule of 8.7):** an option is adopted only if it raises exact messages in the simulated speaker and
  room, costs at most 1 of 50 messages at each of 5, 10, 15 and 20 dB of campaign v1's saved encounter-214 sweep tracks
  (decoded again, as R2's check), and keeps wrong text at 0.

**Added 2026-12-03 (WC-R16, levelling loud recordings), before its adoption check.** The simulated speaker and room did not
break decoding (EXP-036: 50 of 50 for every receiver), so overtones and echoes are not the cause. Whistles far louder than
the noise are: the detector was trained on whistles at most about 25 dB over the noise, the channel caps tests at 40 dB
(`[channel] max_snr_db`, set after the detector missed a whistle 67 dB over the noise), and the in-air recording's whistles
sat 58-64 dB over the room's noise. EXP-037: 10 of 10 at 30 and 40 dB, 7 at 50, 0 at 60 and 70; with white noise added so the
loud whistles sit 40 dB over it, 10 of 10 at every level, at 96 and 48 kHz. On the in-air recording itself, the five header
whistles checked come back.

- **The change `[DECISION]`:** `[receiver] level_loud` (on when adopted) and `level_snr_db = 40`: a recording whose loud
  whistles (the 90th percentile of the strongest tone per frame) sit more than `level_snr_db` over its own noise (the median
  noise level of its bins from 2 kHz up) gets white noise added so they sit `level_snr_db` over it, with a fixed seed, as
  `channel.quiet_floor` already does for digital silence. A recording at or under that level is left exactly as it is.
- **Adoption (the receiver rule of 8.7):** it raises exact messages in its target condition (EXP-037); on campaign v1's
  encounter-214 sweep at 5, 10, 15 and 20 dB it must cost at most 1 of 50 at each, with no wrong text. Campaign v1's saved
  tracks cannot show an audio change, so the sweep's recordings are made again (the same messages and channel seeds, today's
  sender); any that levelling would touch is detected and decoded with and without it.

**Result (EXP-038), and one change of design before adoption `[DECISION]`.** Remade at 5-20 dB with today's sender, 197 of the
200 sweep recordings sit at or under 40 dB (medians 21-29 dB) and levelling would leave them exactly as they are. The other
3 (one each at 5, 15 and 20 dB) all use the same two noise files, which hold a loud sound of their own (55 dB over their
noise); those messages fail with and without levelling, and no wrong text appears. So the rule is met. But levelling as
registered adds noise to a whole recording whenever any loud sound is in it, and in the sea a loud ping could cost a message
that would decode. Levelling was therefore changed to a second reading only: a recording is first read as it is, and read once
more, levelled, only when that fails and it is loud (`Receiver.listen`, used by the page's Decode and the `receive` command).
A message that decodes as it is can no longer be lost; on the sweep this gives exactly the results above. Checked end to end
(`inair_dev.py listen-check`, 48 kHz as the page records): at 30 dB 10 of 10, never read twice; at 60 dB 10 of 10, all on
the second reading; no wrong text, no wrong-key message. **Adopted** ([D-037](../project/DECISIONS.md#d-037)): `level_loud =
true`. The in-air recording itself measures 56.5 dB. A second reading doubles the decoding time of a loud recording that
fails at first and gives a wrong key a second chance on it; no false message appeared.

**Adoption:** the chosen variant then meets the sender rule of 8.7 on the deployed sender, with `experiments/shape_dev.py`
(E7's features against encounter-214 whistles: AUC at least 0.03 below the deployed sender's 0.872, and at least 47 of
the 50 check messages exact at 10 dB with no wrong text, against the deployed sender's 49). Only then does `config.toml`
change.

**Added 2026-12-04 (an in-air test kit with known keys), before any run of it** (development only; no pass mark and no
adoption rule is added or changed; D-036). The informal try of 2026-12-03 could not be decoded again because its key was not
kept. Before WC-R5, a kit of known messages and keys, made with the deployed sender, lets every in-air recording be decoded
and diagnosed later (`experiments/inair_kit.py`):

- **Messages `[DECISION]`:** 41 from development seed 20261204 (never campaign v2's 20261205), laid out as test A: m01-m20
  for 2 m, m21-m30 for 1 m, m31-m40 for 4 m, and m00 first to set the volume. Texts as the sweep set's (8-32 characters of
  capital words); short keys that are easy to type (`air07-k3pz`: no i, l, o, 0 or 1); nonces drawn.
- **Files `[DECISION]`:** 48 kHz 16-bit mono WAVs (the page's play and recording rate; any laptop or phone plays them), with
  one gain for the whole kit so that the loudest file peaks at the page's 0.89, so a volume set once suits every file. The
  texts and keys are kept in the kit's `kit.json` (the answer key; never in git); the run sheet lists files and keys only.
- **Ready check:** every file, read back from disk, decodes exactly with its key through `Receiver.listen`, as the page
  decodes, and a wrong key reads nothing.
- **Scoring `[DECISION]`:** a recording is matched to the file played in it by its spectrogram (2-16 kHz in 281 Hz bands,
  5 ms frames; each band's level over its median, less 6 dB, at most 24 dB; normalised cross-correlation over every lag;
  accepted at 0.3 and at least 1.5 times the next kit file's). The first and last 12 s of sound are matched again for where
  the file starts and for the clock drift between the two devices. The recording is then decoded with that file's key only,
  as the page does, and with a wrong key. Reported per recording: exact, wrong text, wrong-key message, the stage reached,
  header and payload whistles read, missed and doubtful, whether the second (levelled) reading was used, loudness,
  frame-start error against the matched start, the drift measured and the receiver's own, and whether the recording holds
  the whole file. Recordings made with the page's Record button are copied from its job folders into the kit (the page keeps
  only its newest 60 jobs), once each.
- **Dry run in software, before the owner plays anything:** 12 kit files (m00-m05, m21-m23, m31-m33) through EXP-036's
  simulated speaker and room, a recording clock 120 ppm fast, 0.5-2.5 s of lead and 1-3 s of tail, white room noise with the
  loud whistles 56 dB over it at 2 m (as the 3 Dec recording measured), 62 dB at 1 m and 50 dB at 4 m, and the page's own
  16-bit copy; then the scorer reads them. Expected: each matched to its file, with the start and drift it was given, and
  exact. The matcher is also run on the 3 Dec recording against its own sent file among the kit's 41, a real in-air check of
  the matching only (that message's key is lost).
- **Not the test:** the formal test A plays the first 20 messages of campaign v2's sweep set; its kit is built with the same
  script once campaign v2's messages are frozen, not now.

**Result (EXP-039), and one change to the scoring before use `[DECISION]`.** The kit `dev1` is ready: 41 files of 49-156 s
(60 min in all, 30 min for the 2 m block), one gain of 0.693 (the sender's loudest file peaks above 1 in float); every file
decodes exactly from disk and a wrong key reads nothing in all 41. The first build stopped at m04 on its own check that a
second send is bit for bit the first: the sender's VAE runs with TF32 convolutions until the receiver's detector is built in
the same process, and in full float32 after (BUG-23); the build now builds the detector first.

- **Matching:** all 12 dry-run recordings matched to their files (0.60-0.84), start within 1.3 ms of the truth, drift 108-125
  ppm against the 120 given. On the 3 Dec recording, its own file among the kit's 41: 0.71 against 0.08 for the next, start
  -0.065 s (the hand analysis: 0.069 s), drift -36 ppm; with that file left out nothing is identified. It also shows the
  receiver's frame start that day 76 ms late.
- **Change:** four pairs of kit files share stretches of sound (as clean files m03 and m23 score 0.60 against each other; the
  median pair 0.05), because the sender plays real recorded stretches between data whistles. In the dry run m03's match was
  only 1.55 times m23's. So every file within the 1.5 margin of the best is a candidate, and the recording is decoded with
  their keys, best first, until one decodes; a clear match is scored exactly as before. The dry run's scores are unchanged.
- **Decoding, not as expected:** 7 of the 12 simulated recordings decoded exactly (volume file 1 of 1, 2 m 2 of 5, 1 m 3 of
  3, 4 m 1 of 3; 3 failed at the header and 2 at the payload), no wrong text and no wrong-key message. A scratch
  separation on the same 12 messages, with new noise: loud white noise alone 12 of 12, with the 120 ppm clock 12 of 12, with
  the speaker and room 8 of 12, with both 8 of 12; the overtone and echo-tail options on: 8 and 8. So the clock drift and the
  kit are not the cause; EXP-036's speaker and room, which broke nothing at 30 dB, do break messages at the loudness of a
  real in-air recording (50-62 dB, read levelled at 40 dB, where the overtones stand about 18 dB over the noise), and the
  receiver's options do not repair it. In the failures the receiver's drift estimate is far off (-1148 to +2506 ppm).

**Added 2026-12-04 (WC-R16, why a speaker and room break messages at in-air loudness), before any run of it** (diagnosis
only; nothing is adopted from it; a receiver change found here goes through the receiver rule of 8.7 afterwards). The
EXP-039 dry run failed 4-5 of 12 messages through EXP-036's speaker and room at 50-62 dB, though loud noise alone and a
120 ppm clock failed none. `experiments/inair_dev.py factors`:

- **Messages:** the 41 files of kit `dev1` (development seed 20261204), as they will be played: 48 kHz 16-bit, brought back
  to the sender's level, at 96 kHz for the speaker so its overtones do not fold.
- **Conditions `[DECISION]`, each message with the same lead (1 s), tail (1 s) and white room noise seed in every condition,
  no clock drift (EXP-039 showed none needed), then the page's 16-bit 48 kHz copy:** no speaker or room at 56 dB (the
  control); the speaker alone at 56 dB, and its 2nd-order term (a2) and 3rd-order term (a3) alone; the room alone at 56 dB;
  speaker and room at 30, 40, 50, 56 and 62 dB.
- **Readings:** both of the receiver's readings are kept (as recorded, and levelled to 40 dB), and each is decoded by four
  receivers: the deployed one (`listen`'s rule: the levelled reading only when the first fails); without the drift fit
  (`drift_correction = false`); with the overtone and echo-tail options; and both. Reported: exact, wrong text, the stage
  reached, which reading decoded, header and payload whistles missed and doubtful, frame-start error and the receiver's drift.
- **Track census:** the clean file's own tracks are what was sent (data and cover whistles, clicks). Each track of the
  levelled reading is counted as a sent sound (within 300 Hz of a clean track on at least half its frames), an overtone (2 or
  3 times a clean track's pitch, within 3 %), a sum or difference tone of two clean tracks sounding together (f1 + f2, |f1 -
  f2|, 2 f1 - f2, within 3 %), or other; and the clean tracks found again are counted.
- **What is read off:** which part of the speaker and room breaks messages and from what loudness; whether the drift fit, the
  slot reading or the frame search fails (the stage, the drift estimates and the no-drift-fit receiver); and which extra
  tracks the speaker and room add.

**Added 2026-12-05, after the first results and before this check** (EXP-040, still diagnosis): the room, not the speaker,
breaks messages, from 40 dB; the frame search finds the true start, and slot reading fails there because the room's echo
makes tracks run on 13-61 ms (median) past the whistle. If that is the mechanism, levelling lower should sink the echo into
the noise. `inair_dev.py factors-level`: the conditions plain 56, room 56 and speaker and room at 40, 56 and 62 dB, built
exactly as before, each read as recorded and levelled to 40 (as deployed), 30 and 25 dB `[DECISION]`; reported per level:
exact (that reading alone, and `listen`'s rule with that level), wrong text, a wrong key, and how far the sent whistles'
tracks run on past their ends (median and 90th percentile).

**Result (EXP-040).** No wrong text and no wrong-key message in any condition or reading.

- **Which part: the room.** Exact of 41 with the deployed receiver: the control 39; the speaker alone 39 (each of its terms
  alone 39); the room alone 28; speaker and room 41 at 30 dB, then 28, 30, 28 and 29 at 40, 50, 56 and 62 dB. The speaker
  adds about 3,500 tracks (2,900 sum and difference tones of overlapping sounds, 530 overtones) and costs no message. The
  receiver without its drift fit, or with the overtone and echo-tail options, changes 0 to 2 messages.
- **Which part of the receiver: slot reading.** The frame search is not at fault: on six messages checked by hand (scratch)
  its first candidate is the true start, within 6 ms, with 19-32 votes against at most 8. The late starts reported for
  failed messages (46-168 ms) are later candidates, tried after the true one failed. At the true start the slots fail: in the
  room more whistles are doubtful (header 49 of 287 against 11; payload 61 against 17), because the room's echo makes each
  whistle's track run on past its end: median 85 ms (90th percentile 156) as recorded, 8 (72) levelled to 40 dB, against 3
  (8) without the room. The slot reader charges for track past a shape's end and tells shapes apart partly by their length.
  The 3 Dec recording's frame start, 76 ms late, is probably the same: later candidates after the true start failed.
- **Levelling lower:** to 30 dB, 41 of 41 in every condition, the control included (39 at 40 dB), with run-on 3 (13) ms;
  to 25 dB, 41 of 41 with run-on as without the room. EXP-039's 12 dry-run recordings (clock drift, speaker, room and the
  page's copy together) decode 12 of 12 levelled to 30 dB against 7 at 40 (scratch).
- **Next, not adopted:** `[receiver] level_snr_db = 30`, the smallest change that repairs every message here, through the
  receiver rule of 8.7. It changes only recordings that fail as they are and are louder than 30 dB, so the 214 sweep is
  remade and its recordings over 30 dB that fail are decoded with and without it, as EXP-038 did.

**Added 2026-12-05 (WC-R16, levelling to 30 dB), before its adoption check.**

- **The change `[DECISION]`:** `[receiver] level_snr_db = 30` instead of 40, and nothing else. A recording is still read as
  it is first, and read once more, levelled, only when that fails and it is louder than the level; the level is now 30 dB
  both for that test and for the faint noise added.
- **Adoption (the receiver rule of 8.7):**
  - **Target condition:** the change must raise exact messages there. EXP-040 already shows it: the simulated room at
    40-62 dB goes from 28-29 to 41 of 41, and EXP-039's dry run from 7 to 12 of 12.
  - **The sea sweep:** campaign v1's encounter-214 sweep at 5, 10, 15 and 20 dB is made again as in EXP-038 (its messages
    and channel seeds, today's sender), and each recording is decoded by the deployed receiver and by the candidate. The
    candidate may lose at most 1 of 50 at each level, with no wrong text.
  - **No false messages `[DECISION]`:** a lower level gives more recordings a second reading, so two more counts must also
    be 0. No message may be read with a wrong key from these recordings. No message may be found in the same noise without
    the message (the same channel seed with nothing played, read with that trial's key).
  - **Where:** `experiments/inair_dev.py level-rule`.

**Result (EXP-041): the rule is met, and the change is adopted** ([D-038](../project/DECISIONS.md#d-038)). On the remade
sweep the deployed receiver and the candidate decode exactly the same messages: 5, 48, 49 and 49 of 50 at 5, 10, 15 and
20 dB, none lost and none gained. Wrong text, wrong-key messages and messages found in the same noise without one: 0 for
both. The change was exercised: at 30 dB, 9 failed message recordings and 19 no-message recordings were read a second
time, against 3 and 3 at 40 dB, and none of those readings gave a message. `config.toml` now has `level_snr_db = 30`.

**Added 2026-12-05 (WC-R17, messages that never repeat), before any run of it.** Nothing in the sender or receiver changes
until a stage below passes its rules. The owner asked for a complete plan for this after noticing on the page that cover
whistles arrive as strips copied from the bank.

**The problem (measured 2026-12-05 from layouts alone, with a scratch script; Stage 0 makes it a proper experiment).** A
message is two pieces of real chorus copied from the rhythm bank: the opening strip (start signal and header) and the
payload strip. The receiver re-creates both from the key and nonce, and it uses the cover whistles as known sync points
too. So whatever the receiver can re-create, a listener hears again:

- **Same key:** the opening strip is identical in every message. For key `UUU` it is 15.7 s of encounter 191 with 20 cover
  whistles and 15 data whistles at the same times; a second message ("MEET AT DAWN", nonce 7) had the same 20 covers at
  the same times. [`THREAT_MODEL.md`](THREAT_MODEL.md) already lists this ("Unlinkability: No").
- **Same key and nonce:** the payload strip repeats as well. The nonce has 8 bits, so it repeats with a 50 % chance within
  about 19 messages.
- **Any keys:** the bank holds 7.41 h of chorus in 19 active stretches with 4,234 start points, and a message uses a median
  74 s of it. Of 1,500 messages laid out with random keys and nonces, 1.44 % of pairs share at least 5 s of the same real
  chorus (1.01 % at least 15 s). Among about 10 messages heard by one listener, two share 5 s or more half the time.
- **Clicks:** the recorded clicks of a strip are replayed with it, so they repeat with it.
- **Finding a repeat is cheap:** tracked whistles, hashed in pairs by time gap and pitch as in audio fingerprinting, match
  two recordings in seconds and need no knowledge of the species. An index of the bank built the same way finds the
  public recording a strip came from.

**The idea.** One strip does two jobs today; split them.

1. **Skeleton (shared with the receiver):** the times and candidate pitches of the data whistles and the start signal. It
   comes from the key, a header seed `s` and the nonce, as the layout does now.
2. **Chorus (sender only):** the cover whistles and clicks. They are drawn for every transmission from a cover seed that
   does not come from the key, so they are never the same twice, even for the same message sent twice. The receiver no
   longer uses them.

The header seed is one of `K` values drawn by the sender, and the receiver tries all `K`. The opening skeleton then repeats
only when `s` repeats (1 in `K` per pair of messages), and the payload skeleton only when `s` and the nonce both repeat
(1 in 256 `K`).

**Stage 0: a repeat hunter, and today's numbers** (reported only; nothing changes in the sender or receiver).

- New `experiments/repeat_dev.py`. Each detected track is reduced to (onset, centre pitch). Pairs of tracks starting within
  2 s are hashed as (time gap in 20 ms steps, both pitches in 250 Hz steps) `[DECISION]`. The score of two recordings is
  the largest number of hash matches that agree on one time offset.
- Pairs scored: (a) two messages with one key and different nonces; (b) two messages with different keys; (c) two real
  60 s windows of encounter 214 from different times, the false-alarm floor. Messages clean, and through the sea in
  encounter-214 noise at 10 and 15 dB, because a listener records what comes through the water.
- Reported: the repeat AUC (message pairs against real pairs) and the share of message pairs flagged at the threshold that
  flags 1 % of real pairs. Also reported, without a mark: each message matched against an index of the bank built from
  encounter 191 alone, with encounter-214 windows as the floor (the public-recording match).
- **Stop rule:** if the hunter does not catch today's same-key repeats clearly (AUC below 0.9 for (a)), it is too weak to
  judge a fix, and it is improved before Stage 2.

**Stage 1: a receiver that does not need the covers** (receiver option, off by default).

- `[receiver] cover_anchors = false`: the frame search and the whole-message drift fit use only the data whistles and the
  start signal. For key `UUU` the header then offers 15 known whistles instead of 35.
- Judged by the receiver rule of 8.7 on the encounter-214 sweep (5, 10, 15 and 20 dB), on the drift set at +/-2 m/s, on the
  in-air kit `dev1` in the simulated room, and by the false-message counts.
- If it fails, in this order: a higher start-signal weight; a longer start signal (5 signature whistles instead of 3); a few
  anchor whistles that belong to the skeleton (so they change with `s`). **Stop rule:** if none passes, format v2 stays and
  the result is reported.

**Stage 2: a fresh chorus from real pieces** (sender change; the skeleton stays as it is now).

- **Run library:** from the bank, every stretch of real material between two whistles that could carry data, inside one
  active stretch: its whistles (times, contours, pitches), its clicks, and the gap between the two. Built once and pinned
  by SHA-256, like the bank.
- **Filling:** each gap between two data slots (and the lead-in and lead-out) gets a run drawn with the cover seed whose gap
  is within 5 % of it `[DECISION]`, its times stretched to fit exactly. A run whose covers would sit within 1 kHz of a data
  whistle they overlap is skipped. This replaces moving clashing covers to a random pitch between 3 and 17 kHz (7 of 72 in
  the owner's message of 2026-12-05, against 11 % of real whistles above 12 kHz).
- **Small changes per run,** drawn with the cover seed: the whole run's pitch scaled within +/-3 %, and each whistle's
  start moved with a 5 ms s.d. `[DECISION]`. Both are run as variants (off, and these values).
- **Cover seed:** from the operating system for real messages; written into the sender's record, and given by tests, so the
  same audio can be made again. The sender stops being repeatable from message, key and nonce alone.
- **Variant, adopted only by the rules:** runs in which covers may overlap a data whistle that is at least 2 kHz away, as
  real whistles overlap (80.8 % of bank whistles overlap another). This is the quiet gap of EXP-032 (0.05-0.09).

**Stage 3: a skeleton that changes (format v3).**

- The opening layout comes from the key and `s`, with `s` from 0 to `K` - 1, and the payload layout from the key, `s` and
  the nonce. `s` travels in nothing; the receiver finds it.
- **Receiver:** one frame search per value of `s`. The candidates of all values are ranked together, and the same 8 frame
  starts and 3 header readings as today are tried, so the number of CRC checks, and with it the chance of a false message,
  stays as it is. `K` = 16, then 64 and 256 while the rules still pass `[DECISION]`. With CRC-16 unchanged, any false
  message moves the frame check to CRC-32 (two more bytes, about three more whistles), decided by measurement.
- **Variant needing the owner's agreement:** `s` from the key and the UTC date, plus a small counter; the receiver tries the
  dates either side. Repeats then need the same day and the same counter. It adds a clock assumption.
- The receiver keeps reading format v2, so old recordings still decode.

**Stage 4: a generated chorus** (only if Stage 2 or 3 fails gate R, or the owner wants the public-recording match closed).

- An event model trained on encounters 191 and 214 (276 stays out), with half of encounter 214's stretches held out: each
  whistle is an event (gap since the last onset, length, centre pitch, span, type), and clicks are events too. A small
  autoregressive network.
- Cover contours stay real (a real contour of the event's type, length and span, with real wobble); only the arrangement is
  new. The skeleton also comes from the model, seeded by the key, `s` and the nonce, so no timing is copied anywhere.
- **Memorisation gate:** generated 44 s windows matched against the training material must score no higher than the
  held-out encounter-214 windows do.

**Stage 5: adoption and records.** Format v3 is adopted only when every gate below passes on encounter 214. Campaign v2
then reports it on encounter 276. The "Unlinkability" row and the claims in `THREAT_MODEL.md` are updated with the measured
numbers, and the page's Encode film follows (`web/PLAN.md`).

**Gates `[DECISION]`, frozen now, decided on encounter 214 only:**

| Gate | Test | Mark |
|---|---|---|
| R (new) | Repeat hunter, pairs of messages with one key (and, separately, with different keys), clean and through the sea at 10 dB | At most 2 % of message pairs flagged at the threshold that flags 1 % of real window pairs; AUC reported |
| Rhythm | E9's 11 timing features on 44 s windows against real encounter-214 windows, stream alone and in encounter-214 noise at 10 dB | At most 0.60, and at most 0.03 above today's sender on the same splits |
| Delivery | The 214 sweep at 5, 10, 15 and 20 dB | At most 1 of 50 lost at each level (receiver rule of 8.7) |
| Drift | Drift set at -2, -1, -0.5, +0.5, +1 and +2 m/s | At most 1 of 50 lost at each speed |
| False | Wrong text; messages read with a wrong key; messages found in noise without one | 0 |
| Cost | Median decoding time per message | Reported; `K` is lowered if it passes 3 times today's |
| Bank match | Each message against the bank index | Reported; a mark (gate R's) only in Stage 4 |

**What it changes, if every stage passes:**

| | Today | After Stage 3 |
|---|---|---|
| Two messages, one key | The same 15.7 s opening every time | Covers never the same; data-whistle times the same once in `K` pairs |
| One key, same nonce | The whole rhythm repeats; 50 % within about 19 messages | Covers never; the skeleton needs the nonce and `s` to repeat (50 % within about 75 messages at `K` = 16) |
| Any keys | 50 % chance that two of about 10 messages share 5 s or more | Covers never; skeletons meet only by chance |
| Clicks | Repeat with the strip | Fresh |
| Clashing covers | Moved to a random pitch | None moved |
| Public recordings | Whole 40-75 s pieces can be found | Stage 2: short runs can be found; Stage 4: nothing is copied |

Unchanged: the codebook and shapes, voices, wobble, Reed-Solomon, the header fields, the drift method and levelling.

**Costs:** the receiver loses most of its known sync whistles (the main risk, so Stage 1 comes first); `K` frame searches;
tests and the page need the cover seed to remake a file; a format change (v3), with v2 still readable; the run library
(Stage 2) and the event model (Stage 4, the largest job). **Order:** D-036 puts delivery first (WC-R16, then WC-R5). Stage 0
is measurement only and can run at any time; Stages 1-5 follow WC-R5 unless the owner decides otherwise (YOU-20).

**Added 2026-12-05 (WC-R17, order of work: steps that never need undoing), before any run of it.** The owner asked how
WC-R17 can start while more important items are open, as steps that are each an improvement and never have to be taken back.
Where this block differs from the one above, this block wins. The gates above are unchanged.

**Why it fits beside the open items.** The open items that matter here are mostly measurement runs of the played sound:
the rehearsal (YOU-19), the in-air test (WC-R5), the water test (WC-R14) and campaign v2 (WC-R6). A change to the played
sound that lands after such a run makes that run stale. So WC-R17 is built beside them and switched on before the runs
that measure what it changes. The other open sender work (WC-R15 playing, WC-R10 codebook) changes the data whistles;
WC-R17 changes only the covers and where the message sits, so the two can be adopted in either order.

**Rules for every step `[DECISION]`:**

1. **Build beside, switch on later.** Until a step passes its check it exists only as new files or as an option that is off
   by default. The live page and every open test keep running on the adopted code.
2. **One change per check,** compared with the system as adopted at that moment (today's, then after each adopted step).
3. **Better and nothing worse.** A step is adopted only if its target improves by the margin set below and no frozen gate
   gets worse: delivery, drift, false messages, rhythm, and the in-air kit `dev1` in the simulated room.
4. **Receiver changes are second chances,** as levelling is (D-038): today's reading runs first, unchanged, and the new one
   runs only when it fails. A recording that decodes today decodes the same way.
5. **Old messages stay readable:** format v2 stays the receiver's first reading for good.
6. **One format change only** (Step 4), carrying everything that needs one: the header seed, draws that do not depend on
   NumPy's version (OPS-13), the stronger check for v3, and a longer start signal if Step 2 fails.
7. **Measure once:** WC-R5, WC-R14 and WC-R6 run after the last WC-R17 step they would measure.
8. **A failed step is left off.** There is nothing to undo; the table below says in advance where the work goes next.

**Step 1: measure** (small; now, beside YOU-19; nothing the live system uses changes).

- New `experiments/repeat_dev.py` and `tests/test_wc_repeat.py`; an EXP row before it runs. The repeat hunter and pair
  scores of Stage 0 above, on today's deployed sender, clean and in encounter-214 noise at 10 and 15 dB.
- Also: the encounter-214 sweep and the drift set decoded with the cover whistles removed from the receiver's known whistles,
  inside the experiment only (`receiver.py` is not edited). This shows how much today's receiver leans on the covers.
- **Done when** the hunter catches today's same-key repeats (AUC at least 0.9) and the real-pair floor is measured. The
  numbers go to the "Unlinkability" row of `THREAT_MODEL.md` as a dated revision.

**Step 2: a second reading without covers** (small; after the YOU-19 recordings are scored, so the rehearsal is judged on a
fixed receiver). **Skipped** if Step 1 shows decoding without covers loses at most 1 of 50 at every level of the sweep and at
every speed of the drift set.

- `receiver.py`: `_known_whistles` gets a switch for the covers; `decode_tracks` tries once more without them, frame search
  and drift fit both, when every candidate has failed and `[receiver] cover_free_retry = true`. `config.py` checks it.
- **Adopted by the receiver rule of 8.7:** the target condition (messages played with their covers removed) must gain; the
  sweep loses at most 1 of 50 at each level; wrong text, wrong-key messages and messages found in noise without one stay 0;
  the `dev1` kit and the YOU-19 recordings, decoded again, lose nothing.

**Step 3: a fresh chorus** (medium; after Step 2 is adopted or skipped).

- New `wcode/chorus.py`: the run library of Stage 2 above (built once, pinned by SHA-256 like the bank) and the filling of
  each gap. In `sender.py`, one switch where the cover list is made (`[chorus] fresh`, off by default); clicks come from the
  chosen runs. The sender's record and the page's record gain the cover seed, and `send` gets `--cover-seed`.
- The data whistles are played exactly as today, which the tests check, together with: the same cover seed gives the same
  file, different seeds give different covers, and no run breaks the 60 ms before / 150 ms after rule around a data whistle.
- **Adopted when:** pairs with different keys flagged at most 2 %, and the median hunter score of same-key pairs at least
  halved; rhythm at most 0.60 and at most 0.03 above the adopted sender; at most 2 of 50 more messages lost at 10 dB and at
  most 1 of 50 at each level of the sweep; the drift set and `dev1` no worse; false messages 0.
- It also ends moving clashing covers to a random pitch, and gives WC-R12's "fewer cover whistles where the noise already
  holds whistles" a setting (`[chorus] density`), checked on its own later.

**Step 4: the one format change, v3** (medium; after Step 3).

- `keys.py`: v3 draws from SHA-256, as the scrambler does (OPS-13). `layout.py`: the opening from the key and the header
  seed `s`; the payload from the key, `s` and the nonce. The frame check for v3 is CRC-32. The receiver reads v2 first,
  then without covers (Step 2), then v3 for each `s`. The sender writes v3 when `[format] version = 3`.
- Useful even without Step 3: the opening strip, its covers included, is chosen by the key and `s`, so it changes too.
- **Adopted when:** gate R is met (at most 2 % of pairs flagged, one key and different keys); v3 messages on the sweep lose
  at most 1 of 50 against v2 at each level; the drift set and `dev1` no worse; every v2 record (the sweep, `dev1`, YOU-19)
  decodes exactly as before; false messages 0 over all readings; decoding time at most 3 times today's (`K` = 16, then 64
  and 256 while this holds). The page's Decode shows the format and `s`.

**Step 5: a generated chorus** (large; only by the table below). Stage 4 above, under the same rules.

**If a step fails:**

| Result | Next |
|---|---|
| Step 1: decoding without covers loses at most 1 of 50 everywhere | Skip Step 2 |
| Step 2 fails (a false message, or a loss) | Step 4 adds the longer start signal (5 signature whistles); Step 3 comes after Step 4 |
| Step 3 fails a gate | The chorus stays as it is; Step 4 still goes ahead; Step 5 becomes the route for the chorus |
| Step 4: false messages at `K` = 16 | `K` = 4: still one opening in 4 instead of the same opening every time |
| Gate R not met after Step 4 | Step 5 |

**Where the measurement runs go (YOU-20 decides):** recommended, WC-R5's recorded run after Step 4, so test A measures the
format that will be used. The rehearsal (YOU-19) is development and goes ahead now on v2. If WC-R5 runs first, test A is
played once more after Step 4 (20 messages at 2 m, about 30 minutes of playing, then scoring).

## 9. Phases

| Phase | Model | Work | Done when |
|---|---|---|---|
| P0 | none | Folder, `config.toml`, key and nonce streams, framing (UTF-8, CRC, scrambler, header), Reed-Solomon, unit tests | Bytes -> symbols -> bytes round trip passes, including with erasures and errors up to the RS limit |
| P1 | development | Codebook: eligibility, filter, confusion pass, selection, verification, gallery, hash pinning | `codebook.npz` + gallery |
| P2 | development | Transmitter: schedule, preamble, header, synthesis, self-check, `send` command | A message becomes a WAV |
| F | development | Format v2 as finalised at the top of this plan: compact alphabet, GF(64) code, frame, rhythm bank, slot schedule, transmitter and tests. The gate runs are done, and the current codebook is kept | Message round trips pass, including damaged whistles up to the code's limit; `send` writes a v2 WAV with the borrowed rhythm |
| P3 | none | Channel: noise at SNR and the `channel` command first; multipath, absorption and Doppler after the pipeline works | A WAV goes through the noise channel at any SNR |
| P4 | development | Receiver: detect with track cache, sync, header, slots, classifier A, Reed-Solomon, CRC, `receive` command; E1 and the E2 smoke subset. Classifier B follows after the pipeline works | **E1 passes: working send -> channel -> receive demo** |
| M | (reproduction) | Training resume to epoch 150 on Colab, then on the laptop re-encode, refit the GMM at K = 3,000, recompute the component features and redo the reproduction's evaluations (section 3.3) | New `final.pt` and `gmm.npz` in place; the reproduction's tables and figures redone |
| S | final | Swap: rebuild the codebook, rerun E1 (section 3.4) | Codebook pinned to the epoch-150 files; E1 passes |
| P5 | final | Sweeps E2-E6, tune on 214, freeze, encounter-276 runs | Reliability curves and tables |
| P6 | final | Covertness E7, baseline E8, no-message test | Covertness table |
| P7 | final | README, figures, results; optional air test; optional "send a message" panel on the project web page | Write-up |

Order:

- P0-P2 are built. F comes next, once the owner decides to build the final idea, because the receiver (P4) is built around the message format.
- P3 and P4 follow F, on the development model. The aim is one complete working pipeline before any further tuning.
- M can run at any time, in parallel, because it touches only the reproduction.
- S needs both P4 and M.
- P5-P7 come after S.
- If training is not resumed, skip M and S.

Effort:

- **P0-P4:** about 1.5 days of work.
- **F:** about one day of work.
- **M:** about 1.75 A100 hours on Colab, then under an hour on the laptop.
- **S:** about 1-1.5 hours, mostly unattended.
- **P5-P7:** about 1.5 days of work, plus about 5-8 hours of unattended detector time (section 8.4).

No model is trained in WhistleCode itself; the only fitted model is the covertness discriminator, which takes seconds.

P0-P4 is the part to have first: it is a complete, demonstrable system. P5-P7 measure and explain it.

## 10. Folder layout and commands

```
whistlecode/
  PLAN.md            this document
  README.md          what it is, how to run it, results (P7)
  config.toml        every parameter with its tag
  whistlecode.py     command-line entry point (adds src/ to sys.path, like whistle.py)
  wcode/
    keys.py          key and nonce -> random streams
    framing.py       text <-> bytes, CRC, scrambler, header, symbols
    fec.py           Reed-Solomon wrapper with erasures
    codebook.py      build, check, pin and load the codebook
    synth.py         contour -> audio (envelope and harmonic ported from the synthetic generator)
    rhythm.py        the rhythm bank of real whistle times, lengths and contours (format v2)
    schedule.py      slot times and pitches from the key and nonce
    transmitter.py   message -> WAV
    channel.py       multipath, absorption, Doppler, noise, SNR
    classify.py      classifiers A (DTW) and B (VAE encoder + GMM)
    receiver.py      WAV -> message, with the track cache
    baseline.py      straight-line chirp modem
    evaluate.py      experiments E1-E9 and the final run
  experiments/
    f1_gate.py       gate test F1 for format v2
    f1b_diagnose.py  separates stretched shapes from cover whistles
  tests/
  outputs/           gitignored (codebook gallery, WAVs, track cache, results)
```

| Command | Does |
|---|---|
| `build-codebook` | Section 5 |
| `send "TEXT" --key K --out msg.wav [--nonce N] [--tau T] [--manifest] [--force]` | Message -> WAV. `--manifest` adds a .json of the slots, without the key or the text |
| `channel msg.wav --noise 276 --snr 10 [--range 1 --doppler 1.5] --out rx.wav` | Sends the WAV through the simulated channel |
| `receive rx.wav --key K` | WAV -> message and report |
| `evaluate E2` (etc.) | Runs one experiment |

## 11. Reuse, boundaries and requirements

**Imported from the reproduction (read-only):**

- `whistlepipe.audio`;
- `whistlepipe.infer.preprocess` (S1-S7, ridgenet-v2c and the tracker);
- `whistlepipe.sonify.image_contour`;
- the VAE model, `GaussianMixtureEM` and `vaegmm.features`.

**Ported (copied, with an equivalence test against the original):** the envelope part of `src/whistlepipe/synth/whistles.py`. The only intended difference is the narrower taper range (section 4.4).

**Never edited by WhistleCode:** `src/`, `configs/`, `models/`, `preprocessed/`, the encounter audio folders, `web/` (until the optional P7 panel, and only with your go-ahead). Phase M changes `models/` through the reproduction's own commands, not through WhistleCode.

**Model files needed:** the V1 `final.pt` and `gmm_K3000/gmm.npz`, matching the hashes in `codebook.json`. `gmm.npz` is about 100 MB and is not in git, so any other machine needs it copied over.

**Installs (each needs your approval first):**

- `reedsolo`, a small pure-Python Reed-Solomon library. If it is declined, P0 includes writing a Reed-Solomon codec by hand.
- `sounddevice`, only for the optional air test.

**Data:** only the three local encounters (191 for the codebook and centre frequencies, 214 and 276 for noise). No downloads.

## 12. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The model changes after the codebook is built (training resume) | The codebook no longer matches the decoder and encoder | Planned: phase S rebuilds the codebook on the final model; hash pinning (section 3.5) refuses a mismatched model and catches a new VAE with an old GMM |
| Heavy runs done on the development model | The full evaluation's detector time spent twice | Development model limited to smoke tests (section 3.2) |
| Pitch bits raise whistle errors | Format v2 protects messages less than calculated | Gate test F1 before any format code; fallback to the byte code without pitch bits (section 4.6) |
| Cover whistles confuse the receiver or merge with a data whistle | Lost or wrong symbols | No other whistle may start inside a data slot's window; colliding cover whistles move to another pitch; gate test F1 measures the effect |
| Wrong pitch stays above the 1 % limit (1.53 % at 15 dB) | A few more wrong symbols | Known gap from the final gate run; the error correction absorbs it in the predicted success, and it is corrected after the pipeline works |
| A small code (GF(64)) "repairs" to a wrong result more often | A wrong header or block | A wrong header cannot release text, and the CRC-16 over the mode, length and data rejects a wrong payload; false accepts must stay at 0 (section 8.2) |
| Decodes are blurry (epoch-101 Table 1 PSNR 32.8 dB vs the paper's 44.5) | Some components give broken contours | Eligibility and filter (section 5); fallback to real-contour medoids |
| Real whistles land in a slot | Wrong symbols | Key-based time and pitch windows, Reed-Solomon, erasure on ambiguity; measured separately on busy files |
| Preamble or header missed | Whole message lost | 3 signature whistles, 2 of 3 enough; header can lose 4 of 6 bytes; sync and header rates reported on their own |
| Detector finds a start late or splits a whistle at low SNR | Wrong or missing symbol | Shorter fade-in, asymmetric slot window, closest-start then longest-track rule, erasure on ambiguity |
| Detector time | Long evaluation runs | Sweep set of 50 short messages, track cache, unattended overnight runs (section 8.4) |
| Low speed (about 2.5-3 bit/s) | Long airtime | Accepted: format v2 spends its speed gain on hiding the rhythm, so "MEET AT DAWN" still takes about 41-51 s; E4 measures the real figures |
| Doppler drift over long messages | Slots slide out of their windows | Running drift correction from confident matches |
| Preamble and header rhythm repeats per key | 15 whistles with the same timing in every message under one key | Accepted; a new key changes it. Stated as a limitation |
| The rhythm gives the message away | Anyone listening can suspect a signal | Borrowed real rhythm (section 4.6), checked by the rhythm test E9 with a pass mark |
| The same bank stretch is heard twice, or matched against the public recordings | Repeated timing reveals the method | The key and nonce choose among about 7 hours of stretches; the risk remains and is stated as a limitation |
| Other giveaways: whistle shape, loudness, one source location | Covertness weaker than the rhythm score suggests | E7 tests shapes; loudness and source location are stated as limitations (section 8.5) |

**Ethics:** this project is simulation only (plus the optional air test). Playing synthetic whistles near wild animals would need permits; the README will say so.

## 13. Parameters

All `[DECISION]` unless stated.

| Parameter | Default | Set in |
|---|---|---|
| GMM components K | 3,000 (unchanged) | 3.1 |
| Model file read | `final.pt`, never `last.pt` | 3 |
| Development model | epoch 101 (`final.pt` SHA-256 `fcb1a2e6...`), smoke tests only | 3.2 |
| Final model | epoch 150 from the resumed run, GMM refitted | 3.3, 3.4 |
| Model pinning | checkpoint -> latents -> GMM chain checked by `build-codebook`; SHA-256 of `final.pt` and `gmm.npz` in `codebook.json` | 3.5 |
| Key -> streams | one SHA-256 seed per stream over domain `whistlecode/v1`, part, stream name, key (and the nonce for the payload); scrambler bytes from SHA-256 in counter mode; other draws from NumPy PCG64 | 4.1 |
| Nonce | 1 random byte per message, in the header | 4.1 |
| Max payload | 140 bytes | 4.2 |
| Min payload | 1 byte (an empty message is refused) | 4.2 |
| CRC | CRC-16/CCITT-FALSE | 4.2 |
| Erased byte fill | 0, written into erased positions before decoding (the decoder ignores it) | 4.2 |
| Payload parity | max(8, ceil(k / 2)) bytes | 4.2 |
| Header code | RS(6, 2): length + nonce | 4.2 |
| Bits per whistle | 4 (M = 16), high nibble first | 4.2, E4 |
| Preamble | 3 signature whistles, 2 of 3 to sync | 4.2, 7 |
| Interval (start to start) | uniform 0.55-0.95 s | 4.3 |
| Centre frequency | encounter-191 distribution, 5-12 kHz | 4.3 |
| Variation tau | 0.5 (set by E5) | 4.4 |
| Envelope taper | Tukey 0.15-0.3 | 4.4 |
| Harmonic | 2nd at -12 dB | 4.4 |
| Self-check | classifier A on the contour among all 17 types, plus the codebook's duration, span and gap limits; 20 redraws, then tau = 0 | 4.4 |
| Sample rate | 96 kHz, float32 WAV | 4.4 |
| WAV padding and level | 0.5 s before and after; peak -3 dBFS | 4.4 |
| Codebook eligibility | N_k >= 32 | 5 |
| Codebook duration | 100-450 ms | 5 |
| Codebook span | 300 Hz - 5 kHz | 5 |
| Confusion pass | 50 sends per candidate, 10 dB, 214 noise (even-index files); drop candidates detected < 80 % | 5 |
| Verification | 200 sends per type, <= 2 % confusion per pair | 5 |
| Channel order | multipath, absorption, Doppler, then noise | 6 |
| SNR definition | narrowband, per 93.75 Hz bin, on the direct path | 6 |
| Clean condition | 40 dB SNR white noise, never digital silence | 6 |
| Noise for tuning / test | encounter 214 / 276 | 6 |
| Receiver blocks | 60 s with 2 s overlap | 7 |
| Slot time window | -60 ms to +150 ms around the expected start | 7 |
| Slot pitch window | +/- 1.5 kHz | 7 |
| Classifier A input | track offsets from the slot's expected centre frequency | 7 |
| Classifier A duration term | 0.5 Hz/ms if the track is shorter, 2 Hz/ms if longer | 7 |
| Erasure, classifier A | distance ratio > 0.85 (re-tuned on 214 in P5) | 7 |
| Erasure, classifier B | log-likelihood gap < 10 nats (tuned on 214) | 7 |
| Sweep set | 50 messages of 8-32 bytes per point | 8.1 |
| E2 smoke subset (development model) | SNR 5, 10, 20 dB x 10 messages, quiet 214 files | 8.3 |
| Full set | 150 random (4-64 bytes) + 50 sentences | 8.1 |
| No-message test | 50 min of encounter-276 noise | 8.2 |
| Covertness references | all and in-range real whistles of encounter 276 | 8.5 |
| Pass marks | section 8.6 | 8.6 |

Format v2 values (section 4.6). They replace the v1 values above once phase F is built:

| Parameter | Default |
|---|---|
| Rhythm bank | encounters 191 and 214, 44 s stretches with at least 10 whistles; pinned by SHA-256 |
| Bank position | key alone for the preamble and header; key and nonce for the payload, joined at a silence of at least 1 s |
| Data slot | real whistle of 100-450 ms; no other start from -60 to +150 ms; at least max(0.35 s, length + 0.1 s) after the previous data whistle |
| Data whistle | real start time, codebook shape at its own length |
| Cover whistles | real contours at real times; moved in pitch if they collide within 1 kHz or follow within 100 ms |
| Bits per data whistle | 6: 4 from the shape, 2 from the pitch |
| Pitch candidates | quantiles (b + u) / 4 of the real pitch pool, b = 0-3, u from the key |
| Slot pitch window | within 500 Hz of a candidate pitch |
| Compact alphabet | 5 bits: A-Z, space and `. , ? ! -` |
| Error-correcting code | Reed-Solomon over GF(64), one whistle per symbol |
| Header | mode, spare bit, length, nonce; RS(7, 3); 7 whistles |
| Payload parity | max(8, ceil(data symbols / 2)) per block |
| Code block | at most 63 symbols; several blocks are interleaved in time |
| Gate test | at 10 and 15 dB: wrong pitch on at most 1 % of detected data whistles, predicted success at least that of v1, and a rhythm score of at most 0.60 |
| Rhythm pass mark (E9) | detection score <= 0.60 against encounter 276 |
| Baseline modem | 16 straight-line chirps of 200 ms, slopes -1.5 to +1.5 kHz, same four pitch candidates |

Drift correction (WC-R2, added 2026-11-21; `config.toml` `[receiver]` `drift_*`):

| Parameter | Default |
|---|---|
| Time scales searched | 1 +/- 0.25 % (+/- 3.75 m/s at 1,500 m/s) |
| Frame search | votes for (start, time scale) over a grid in steps of 0.025 %; starts within 0.1 s are one candidate, ranked by votes and read at the time scale whose matches sit tightest (Gaussian score, 20 ms) |
| Whole-message fit | after each header reading: every known whistle of the frame, grid search in steps of 0.002 % (30 ms offset windows), then least squares over whistles within 40 ms of the line; at least 8 matches, else the frame search's values |
| Reading | tracks moved onto the sender's clock, then read as before; frame starts and header readings tried are unchanged |

Playing options (WC-R15, added 2026-12-03; `config.toml` `[realism]`): `jitter_hz` 0 (random pitch jitter per frame,
Hz rms, on every synthesized whistle; 5 Hz tried, not adopted, D-035) and `data_voices` "steady" ("all" lets data whistles
use any recorded voice). Both off = the sender of D-032.

Real wobble (WC-R3, added 2026-11-27; `config.toml` `[realism]` `wobble_*`):

| Parameter | Default |
|---|---|
| Wobble scale | 1.0 (0 = campaign v1's sender) |
| Source | encounter 191: well-observed whistles (observed fraction >= 0.9) of 100-450 ms, span 0.3-5 kHz, centre 5-12 kHz; contour minus cubic fit |
| Length match | the real whistle is 0.8-1.25 times the shape's length; stretched to it |
| When | each drawn shape before the self-check; a fallback mean shape too; none at tau 0 |

## 14. Revision history

- **2026-11-17, first version.**
- **2026-11-17, after review:**
  - Added the model dependency, the K = 3,000 decision, the training-resume steps with the `final.pt` trap, and hash pinning (section 3, phase M).
  - Codebook components must hold at least 65 whistles. The 10-round swap test became one confusion pass plus a verification.
  - Classifier B is described as seeing the same contour as A, and erases on a log-likelihood gap instead of a posterior.
  - Slot window -60/+150 ms; envelope taper 0.15-0.3.
  - The clean test uses a 40 dB noise floor, not silence.
  - Per-message nonce (header RS(6, 2), 12 whistles).
  - Channel order fixed: noise is added last.
  - The self-check classifies the contour directly.
  - Sweep set of 50 short messages, track cache and a computing budget (section 8.4).
  - Covertness also against in-range real whistles; the sequence-level limitation is stated.
  - No-message test added.
- **2026-11-17, build now, swap later:**
  - WhistleCode is built on the epoch-101 model as a development model, with smoke tests only.
  - The epoch-150 model becomes the final model: new phase S rebuilds the codebook, then P5-P7 run once on it.
  - Recorded the Drive check: no `final.pt` on Drive, so the Colab resume is clean, and the trap is local only.
  - WhistleCode reads `final.pt`, never `last.pt`.
  - `build-codebook` checks the checkpoint -> latents -> GMM chain.
  - Sections 3.2-3.5 were rewritten and the phase table reordered.
- **2026-11-18, after the P0 review:**
  - Section 4.1 now describes the key derivation as built: per-stream SHA-256 seeds and counter-mode scrambler bytes, not one NumPy seed.
  - The CRC variant is named exactly: CRC-16/CCITT-FALSE.
  - The 1-byte minimum payload and the erased-byte fill are listed in section 13.
- **2026-11-18, P1 built (measured changes):**
  - Codebook eligibility lowered from N_k >= 65 to N_k >= 32, and the minimum duration from 150 to 100 ms: with the first values only 20 components passed the shape filter on epoch 101.
  - Confusion pass and verification at 10 dB instead of 5 dB (the detector misses almost every whistle at 0-5 dB); candidates detected < 80 % are dropped.
  - Classifier A measures a track from its slot's known centre frequency, uses an asymmetric duration term, and erases above a distance ratio of 0.85.
  - P1 needed parts of later phases, built now: whistle synthesis (P2), real noise and narrowband SNR (P3), the detector wrapper and slot matching (P4), classifier A (P4).
- **2026-11-18, P2 built:**
  - `wcode/schedule.py`, `wcode/transmitter.py` and the `send` command. The self-check also enforces the codebook's duration, span and gap limits.
  - First measurement on the development model: 8 messages of 12 bytes per setting in encounter-214 noise, read at the known slots (no synchronisation yet). At tau = 0.5, 7 of 8 messages decoded at each of 10, 15 and 20 dB. tau = 0.25 looked similar and tau = 1 was worse at 10 dB (4 of 8). The sample is small; E5 sets the final tau.
- **2026-11-18, compact format v2 planned (section 4.6, phase F):**
  - Shorter gaps (0.40-0.60 s, whistles of 100-300 ms), 2 data bits in the pitch, a 5-bit alphabet for capitals, and Reed-Solomon over 6-bit symbols so one whistle is one code symbol.
  - The 6-bit code was added after calculation showed that packing 6-bit whistles into the byte code would weaken the protection.
  - "MEET AT DAWN": 59 whistles and 44 s become a calculated 31 whistles and 16 s. A gate test must confirm the pitch bits before any format code is written.
  - E4 now compares the two formats instead of larger shape alphabets. The baseline modem uses 16 chirps with the same four pitch candidates.
  - The evaluation's detector time is re-estimated at about 2-4 hours.
- **2026-11-18, borrowed real rhythm replaces the fixed gaps:**
  - A rhythm classifier caught every 44 s coded stream with steady gaps (score 1.00), including the planned 0.40-0.60 s gaps, so those gaps are dropped.
  - Format v2 now plays real whistle timing from a bank of encounters 191 and 214. Data whistles keep the real start and length, and colliding cover whistles move in pitch. Under these rules the rhythm scores 0.50.
  - "MEET AT DAWN" now takes about 41-51 s instead of the 16 s first calculated, because fewer real whistles can carry data.
  - Added the rhythm test E9 with a pass mark of 0.60, extended gate test F1, and re-estimated the evaluation at about 5-8 hours of detector time.
- **2026-11-18, gate test F1 run: FAILED (section 4.6):**
  - Wrong pitch was 2.52 % at 10 dB and 1.41 % at 15 dB (limit 1 %), and predicted message success fell below format v1. The rhythm passed on quiet noise (0.55 and 0.56).
  - Most of the loss remains with the true pitch given, so it comes from stretched shapes, cover whistles, or both. F2 is on hold until they are separated.
- **2026-11-18, follow-up test: stretching is the cause:**
  - Cover whistles add about 0.03 to the repair budget; stretched shapes more than double it (0.120 to 0.292 at 15 dB).
  - The next step is to choose the 16 types again for shape differences at equal length, then repeat gate test F1 with unchanged limits.
- **2026-11-18, idea finalised (owner: no further tests, build the complete pipeline first):**
  - Final gate run with own-length whistles: reliable, and the rhythm passes on quiet noise (0.56 and 0.55). The gate still fails on wrong pitch and on one 60-character case; both stay open as known gaps.
  - Stretching is dropped and the current codebook is kept.
  - The "Final idea" section at the top of this plan is now the design. Multipath, Doppler, classifier B and the baseline modem wait until the pipeline works.
- **2026-11-21, presented as covert biomimetic communication (second round, step R0):**
  - New `THREAT_MODEL.md`: adversaries A1-A4, covertness levels, security properties, and claims C1-C13 with campaign v1's evidence.
  - New section 8.7 freezes the second round before any of its work: steps R0-R8, data hygiene (development on encounter 214 only; encounter 276 only in campaign v2; optional fresh encounter 308), adoption rules, pass marks v2 (new: Doppler D, random sea S, in-air A, listening L, fresh encounter F308), and the definitions of the new tests.
  - The v1 pass marks in section 8.6 are unchanged and stay in force for campaign v2.
- **2026-11-21, R1 literature review:**
  - New `RELATED_WORK.md`: the field in four families, a comparison with ten published schemes, how to make SNR, error and rate figures comparable, what appears new and what does not, a draft novelty statement, and the papers still to read in full.
  - Section 8.7 gains four reported-only measures for campaign v2 (in-band SNR, whistle error rate, whistle-against-noise acceptance, ECSM3 if obtainable); no pass mark changed.
  - `THREAT_MODEL.md` gains adversary A5, the single-hydrophone channel-stability interceptor.
- **2026-11-21, R1 review fixes:**
  - **SNR gap measured on real noise** with the new `experiments/snr_inband.py`: 22.3 dB (encounter 214) and 25.3 dB (276) median, not the flat-noise 21 dB. WhistleCode's 15 dB is about -10 dB in-band.
  - **`RELATED_WORK.md` revised:**
    - a second search over 2012-2023;
    - a learned-embedding family;
    - a narrower novelty statement;
    - an extended reading list.
  - **`THREAT_MODEL.md`** gains adversary A6, the projector-distortion detector, and names a published replay and forgery remedy (not built).
  - **Section 8.7** now defines the in-band SNR and the whistle-against-noise classifier. No pass mark changed.
- **2026-11-21, R2 drift correction (adopted):**
  - The receiver searches time scales of 1 +/- 0.25 % in the frame search and fits the drift over the whole message before reading the payload. The settings are new `[receiver] drift_*` values (section 13).
  - Measured on encounter-214 noise only, with the new `experiments/drift_dev.py`:
    - Doppler at 15 dB, -3 to +3 m/s: 49-50 of 50 exact at every speed (was 0-50);
    - random sea at 5 / 10 / 20 dB: 18 / 42 / 39 (was 4 / 15 / 14);
    - no loss on v1's encounter-214 sweep;
    - no false message.
    Details under "Drift correction" at the top of this plan.
  - `paper_eval.py`: oracle synchronisation reads at the true time scale as well as the true start.
- **2026-11-27, R3 shape covertness (real wobble adopted):**
  - Diagnosed on encounter 214 with the new `experiments/shape_dev.py`: the coded shapes are too smooth (curve-fit error
    16 Hz against 35 Hz real); the audit's narrow-component lead is not the main cause.
  - Each drawn data shape now gets a real encounter-191 whistle's wobble (`[realism] wobble_*`, `build-wobble`). Shape AUC
    0.914 -> 0.872, 49 of 50 messages at 10 dB (was 50). The epoch-150 voice scored 0.920 and its codebook failed
    verification; not adopted. Details under "Real wobble" at the top of this plan.
- **2026-12-02, WC-R9 (limits of the covertness score; nothing adopted or changed in the sender):**
  - New `experiments/floors_dev.py`, a stronger detector (spectrogram network) beside E7's classifier, and the sides and
    controls in section 8.7 "Added 2026-12-02" (reported only).
  - Our playing, not the shapes, is the main clue: perfect 214 shapes played by the sender score 0.883 (whistle-only network)
    against 0.707 for real whistles of another encounter. The order becomes WC-R15 (playing), then WC-R10 (codebook).
    Details under "Limits of the covertness score" at the top of this plan.
- **2026-12-03, WC-R15 first step (nothing adopted or changed in the sender):** new `experiments/playing_dev.py`. For E7's
  features the gap is mostly the missing sea (our whistles 0.809 without, 0.629 with it; real sound placed into our messages
  0.540). For the whistle-only network even placed real sound is caught (0.784), so something about placing a whistle is
  read; synthesis adds about 0.07. Details under "What the playing gap is made of" at the top of this plan.
- **2026-12-03, WC-R15 second step (nothing adopted or changed):** new `experiments/edges_dev.py`. Edges are not shown to be
  a clue (0.782 to 0.755); the quiet gap our timing rule keeps is one for the network (scores fall 0.05-0.09 against quiet
  real whistles); the cutting test was not clean (cleaned whistles left in place are caught at 0.97-0.99 because the
  cleaning leaves a hole the placed version does not have). Details under "What the network reads in a placed whistle".
- **2026-12-03, WC-R15 third step (nothing adopted or changed):** cuts without spectral subtraction score 0.618 against quiet
  real whistles (whistle-only network), 0.09 below the cleaned cuts: the cleaning was a clue. Placed real sound is near the
  check once the test's own effects are removed; our synthesis through the sea (0.754) is the main thing left for the
  network. The development test is now: quiet real whistles, the sea, the whistle-only network. Details under "What the
  network reads in a placed whistle".
- **2026-12-03, WC-R15 fourth step (the synthesis fix; nothing adopted):** new sender options `[realism] jitter_hz` and
  `data_voices`, both off (the sender is unchanged with them off). Jitter 5 Hz lowered the fair development test's score
  from 0.754 to 0.716 (whistle-only network, through the sea, quiet reference) but failed the sender rule of 8.7 on the
  deployed sender (E7 AUC 0.870 against 0.872; 0.842 needed): not adopted (D-035). Details under "The synthesis fix".
- **2026-12-03, WC-R16 (levelling loud recordings adopted, D-037):** the owner's in-air recording failed because its whistles
  sat about 56 dB over the room's noise, far above the 25 dB the detector learned on (EXP-037: 0 of 10 at 60 and 70 dB, 10 of
  10 once faint noise is added). New `channel.loudness_db`, `channel.level_loud` and `Receiver.listen`: a recording that does
  not decode and is louder than `[receiver] level_snr_db` (40 dB) is read once more with white noise added. The receiver rule
  of 8.7 is met (EXP-038). Overtone and echo-tail options built and not adopted (EXP-036: the simulated speaker and room broke
  nothing).
- **2026-12-04, in-air test kit (nothing adopted or changed in the sender or the receiver's decoding):** new
  `experiments/inair_kit.py` (build, score, simulate), and a reporting field `Reception.levelled`. 41 development messages
  with known keys, laid out as test A, so recordings can be decoded again; EXP-039. Kit ready (41 of 41); the scorer matched
  every dry-run recording and the 3 Dec recording; in the dry run the simulated speaker and room at in-air loudness broke 5
  of 12 messages (drift none), which the receiver's options do not repair. BUG-23 found (sender numerics).
- **2026-12-05, WC-R16 diagnosis (nothing adopted or changed in the receiver):** new `inair_dev.py factors` and
  `factors-level` (EXP-040). The room's echo, not the speaker, breaks messages from 40 dB: it makes tracks run on past their
  whistles and slot reading fails. Levelling to 30 dB instead of 40 decodes 41 of 41 in every condition; that change is next,
  under the receiver rule.
- **2026-12-05, WC-R16 (levelling to 30 dB adopted, D-038):** `[receiver] level_snr_db` 40 -> 30. The receiver rule of 8.7
  is met on the remade 214 sweep (EXP-041: the same 5, 48, 49 and 49 of 50 exact, no wrong text, no false message); the
  target condition goes from 28-29 to 41 of 41 (EXP-040). New `inair_dev.py level-rule`.
- **2026-12-05, WC-R17 plan (nothing built or changed):** new block in 8.7, "messages that never repeat". The opening strip
  repeats in every message under one key, and with random keys two of about 10 messages share at least 5 s of the same
  real chorus half the time (layouts of 1,500 messages). Plan: a shared skeleton of data-whistle times from the key, a
  header seed the receiver searches and the nonce; a chorus of covers and clicks drawn fresh for every transmission; a
  repeat hunter as the test (gate R), with rhythm, delivery, drift and false-message gates frozen beside it.
- **2026-12-05, WC-R17 order of work (nothing built or changed):** second block in 8.7. Five steps, each built beside the
  adopted code and switched on only if it improves its target with nothing worse: measure (now); a second reading without
  covers; a fresh chorus; one format change (v3, which also takes OPS-13); a generated chorus only if needed. A table routes
  each possible failure in advance, and the measurement runs (WC-R5, WC-R14, WC-R6) come after the last step they measure.
