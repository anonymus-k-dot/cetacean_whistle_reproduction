# The whistle detector: a complete study guide

**Detector name:** RidgeNet (stage S5) + the tracker (stage S6), version `ridgenet-v2c` (2–24 kHz). It finds the whistles
that build the whistle model's dataset, and it reads the whistles in the message receiver.

**About the numbers.** The worked examples were produced by running the project's real functions on small inputs and on a
real 2017 recording, unless marked *hand-picked illustration*. Results are copied from the saved result files in
`models/detector/`. The two figures are drawn by `tools/detector_figures.py`.

---

## 1. The idea in one page

A dolphin whistle, drawn on a spectrogram, looks like **one thin line that moves over time**. The detector's job is to find those
lines and write each one down as a list of *(time, frequency)* points.

It works in two halves:

| Half | Stage | Question it answers | Output |
|---|---|---|---|
| **The eye** | S5, RidgeNet (a small neural network) | "How likely is it that *this exact pixel* lies on a whistle line?" | A confidence picture, same size as the spectrogram |
| **The hand** | S6, the tracker (ordinary rules, no learning) | "Which bright pixels join up into one whistle, and which groups should I throw away?" | A list of whistle tracks |

**Real-life picture.** Think of tracing faint pencil lines on a smudged page. First you squint and judge where the pencil marks
are (S5). Then you put your pen down and join the marks into separate strokes, ignoring specks and smudges (S6).

**The unusual part is how it was taught.** Nobody has hand-labelled whistles in our recordings. So we teach the network with
fake whistles drawn onto real ocean noise. Because we drew them ourselves, we know exactly where each one is.

```
                    USING THE DETECTOR (inference)
 audio → S1 pick channel → S2 resample to 192 kHz → S3 high-pass → S4 spectrogram
       → S5 conditioning → S5 RidgeNet → confidence map
       → S6 peaks → S6 linking → S6 filtering → whistle tracks

                    TEACHING THE DETECTOR (training, done once)
 real quiet ocean audio ─┐
 fake whistles ──────────┼→ mixed audio → same S4 → same conditioning → RidgeNet → prediction
 fake clicks and sweeps ─┘                                                            │
 known whistle positions → target y and weight w ─────────────────────→ loss ← ───────┘
                                                                          │
                                                       update the 14,209 weights, repeat 6,000 times
```

Below is the whole chain on a real recording. The rest of this guide explains how each panel turns into the next.

![The detector's stages on a real 2017 recording](figures/detector_v2c_real_2017.png)

*Real recording: false killer whales, encounter 191, file `1705_20170930_015147_062`, 4.0–7.0 s, `ridgenet-v2c`. Panels A
to D are S4, the conditioned input, S5's confidence and S6's tracks. No one has labelled the whistles in these recordings,
so there is no answer key to draw against.*

---

## 2. How we built it, and why it looks like this

1. **The problem.** The base paper (Park et al.) gets its whistles from a detector (its reference [31]) and tracker (refs [32], [33]) that
   are not available. S5 and S6 are therefore **newly designed replacements**. They are not a reproduction and are not claimed to be equivalent.
2. **The design constraint.** There is no ground truth for our recordings, so we could not train on real labels. Hence synthetic training.
3. **`ridgenet-v1`.** The first working version. Checking real output by eye found a pulse-train artefact (17 near-identical short tracks in
   one burst), so we added the *synchronous comb* rule to S6. We also found that a GPU speed setting (TF32) changed confidence enough to change the tracks,
   so it was turned off.
4. **Experiments (v2a to v2e).** Each was compared whistle by whistle against the same synthetic set, with S6 frozen.

   | Version | Change | Outcome |
   |---|---|---|
   | v2a | Wider network view | Worse (+15 / −32 whistles against v1, p = 0.019) |
   | v2b | Training data only: more faint whistles, crossings, time reversal | No effect (+14 / −13) |
   | **v2c** | v2b + **background-label fix** (section 7.5) | **Best: adopted** (test recall 0.704 → 0.729, 5–10 dB recall 0.519 → 0.647) |
   | v2d | v2c + wider view | No better than v2c, slower |
   | v2e | Label fix with v1's SNR balance | No better than v2c |

   Depthwise-separable blocks were also tried. They do fewer multiplications but ran *slower* in practice (GPU 1.3–1.7×, CPU 4–6×), so
   the network stayed with ordinary "dense" blocks.
All examples below use `ridgenet-v2c`, the adopted version. Its band is 2–24 kHz, bins 22–256 (235 bins); its synthetic
whistles range over 2,300–23,700 Hz; and the tracker's threshold `peak_threshold` is 0.5.

---

## 3. Words you need first

**Spectrogram.** A picture of sound. Left to right is time, bottom to top is pitch, and darkness is loudness. It is like sheet music where
the ink gets darker as the note gets louder.

**Node.** One pixel of the spectrogram, identified as (frame *t*, bin *k*). "Node" and "pixel" mean the same thing in this guide.

**Bin.** One row of pitch. Here, 1 bin = **93.75 Hz**, and bin *k* means frequency *k* × 93.75 Hz. So bin 107 = 10,031.25 Hz.

**Frame.** One column of time. Here, 1 frame = **5.333 ms**. So 12 frames ≈ 64 ms, and 188 frames ≈ 1 s.

**dB (decibels).** A loudness scale where adding numbers means multiplying power. "+6 dB" is about twice the amplitude and "+20 dB" is ten times.
Only differences are meaningful in our recordings, because the levels are uncalibrated.

**SNR.** Signal-to-noise ratio: how many dB a whistle stands above the background. 0 dB is level with the noise, and 20 dB is obvious.

**What things look like.**

| Sound | Shape on the spectrogram | Panel A above |
|---|---|---|
| Whistle | Thin line, 1–3 bins tall, 20–100+ frames long | The curving dark lines between about 5 and 10 kHz |
| Harmonic | A copy of a whistle at 2×, 3× its pitch, usually fainter | The faint line near 14 kHz at 4.7–5.0 s, twice the pitch of the 7 kHz whistle below it |
| Click | Tall vertical streak, 1–3 frames wide | The vertical stripes near 4.15, 4.4 and 5.6 s |
| Background noise | Grainy texture | Everything else |

This table is the root of the whole design: **the network must prefer long thin horizontal things and reject tall thin vertical things.**

---

## 4. Preparing the sound (S1 to S4)

These stages come from the paper or are recorded implementation decisions. They are shared with training, which matters: the network must see
training and real data made in exactly the same way.

### S1: pick one channel (`audio.py`)
Our files have 6 hydrophones. We use channel 0 and scale the 16-bit integers to the range −1 to 1. Example: sample value 16384 → 16384 / 32768 = 0.5.
Channel 0 is an arbitrary choice.

### S2: resample to 192 kHz (`dsp.py`)
| Parameter | Value | Meaning |
|---|---|---|
| `fs_target_hz` | 192,000 | Paper value |
| `method` | `resample_poly` | Polyphase filter |
| Ratio | 48/125 | 500,000 × 48 / 125 = 192,000 |
| `kaiser_beta` | 5.0 | Filter shape (scipy default) |

One second of 500 kHz audio (500,000 samples) becomes 192,000 samples.

### S3: remove low rumble (`dsp.py`)
A 4th-order Butterworth high-pass at 2 kHz, run forward and backward (`zero_phase = true`), so whistle timing is not shifted. Running it twice gives −6 dB at 2 kHz.
*Real life:* like the rumble filter on a mixing desk. It removes ship and sea noise and leaves whistles.

### S4: make the spectrogram (`dsp.stft_db`)
| Parameter | Value | What it does |
|---|---|---|
| `win_len` | 2048 samples (10.67 ms) | Length of each slice of sound |
| `hop` | 1024 samples (5.33 ms) | Step between slices (50 % overlap) |
| `nfft` | 2048 | Gives 1025 bins, 93.75 Hz apart |
| window | Periodic Hamming | Softens slice edges to reduce spectral smearing |
| `eps` | 1e-12 | Avoids log(0) |

**Steps:**
1. Cut a 2048-sample slice at sample `t × 1024`.
2. Multiply it by the Hamming window.
3. Run an FFT, which measures how much of each pitch is present.
4. Convert to dB: `20 × log10(|X| + eps)`.

**Number of frames:** `T = (N − 2048) // 1024 + 1`. A 60 s file has N = 11,520,000, so T = **11,249**.

**Worked example (real run).** A pure 10,000 Hz tone with amplitude 1:

| Step | Result |
|---|---|
| 10,000 / 93.75 | 106.67, between bins 106 and 107 |
| Strongest bin | 107 (10,031.25 Hz) at 54.1 dB |
| Nearby bins 104–109 (dB) | −7.9, 29.7, 51.7, **54.1**, 40.7, 8.8 |

So one pure tone lights up about 3 bins strongly. That is why a whistle looks 1–3 bins tall, and why targets later use a soft ridge rather than a single pixel.
Tone energy also follows a formula: amplitude A gives peak magnitude `A × 552.96` (half the window's sum), so A = 1 at the exact centre of a bin gives 54.85 dB. The synthetic generator uses this
to set a whistle's loudness precisely.

**Output shape:** `(T, 1025)`. S5 only keeps its band, so `ridgenet-v2c` uses bins 22–256 = **235 bins** (2,062.5–24,000 Hz).

---

## 5. Stage S5, part 1: conditioning (`detector/conditioning.py`)

**The problem.** A recording made close to the animal may be 30 dB louder than another. The network should not care about absolute level. It should only ask: *does this stand out from what's around it?*

**Real life.** At a quiet library, a normal voice stands out. At a loud concert, the same voice vanishes. You judge a sound against its surroundings.
Conditioning subtracts "the room's noise" separately for each pitch.

### Parameters
| Parameter | Value | Meaning |
|---|---|---|
| `block_frames` | 64 (0.34 s) | Time blocks used for the first median |
| `median_blocks` | 7 (about 2.4 s) | Number of blocks smoothed over |
| `clip_lo_db` / `clip_hi_db` | −10 / +40 | Limits on dB above the floor |
| `scale_db` | 20 | Divide by this so values are around 1 |

### Steps
For each frequency bin separately:
1. Cut time into blocks of 64 frames and take the **median** of each block.
2. Take a running median over 7 neighbouring blocks.
3. Interpolate back to one floor value per frame.
4. Compute `x = clip(dB − floor, −10, +40) / 20`.

### Why median and not average?
A whistle is rare and loud, so it should not raise the estimate of the noise. Five dB values with one whistle: −80, −81, −79, **−50**, −80.

| Method | Result |
|---|---|
| Average | −74 (dragged up 6 dB by the whistle) |
| Median | −80 (ignores it) |

### Worked examples (real run)
Tiny case with a floor at −80 dB:

| Node | dB | dB − floor | After clip | x |
|---|---|---|---|---|
| Plain noise | −80 | 0 | 0 | **0.0** |
| Whistle | −50 | +30 | +30 | **1.5** |
| Very loud click | −30 | +50 | +40 | **2.0** |
| Dropout | −95 | −15 | −10 | **−0.5** |

Real node, recording above, frame 1242 (t ≈ 6.63 s), around 7.1 kHz:

| Bin | 74 | 75 | **76** | 77 | 78 |
|---|---|---|---|---|---|
| S4 dB | −19.1 | −9.8 | **−5.4** | −18.5 | −29.8 |
| Floor dB | −22.4 | −22.0 | **−23.7** | −24.4 | −24.9 |
| x | 0.17 | 0.61 | **0.92** | 0.29 | −0.24 |

Check bin 76: (−5.4 − (−23.7)) / 20 = 18.3 / 20 = **0.92**.

This is internal to S5. The S4 output itself is never changed, and training and inference call this same function.

---

## 6. Stage S5, part 2: RidgeNet (`detector/ridgenet.py`)

### 6.1 The structure

```
Input x         (1 × T × 235)      1 value per node
  │
  ├─ Stem:      3×3 conv → BatchNorm → ReLU                       (16 × T × 235)
  ├─ Block 1:   3×3 conv, dilation (time 1, freq 1) → BN → ReLU, + skip
  ├─ Block 2:   dilation (2, 1)
  ├─ Block 3:   dilation (4, 2)
  ├─ Block 4:   dilation (8, 2)
  ├─ Block 5:   dilation (1, 1)
  ├─ Block 6:   dilation (2, 1)                                   (16 × T × 235)
  ├─ Head:      1×1 conv                                          (1 × T × 235)
  └─ Sigmoid                                                       values 0 to 1
Output          (T × 235)          1 confidence per node
```

The width and height never change, since there is no pooling. That keeps the output aligned pixel for pixel with the spectrogram.

### 6.2 Every part

**Convolution: a small stencil slid over the image.** A 3×3 convolution looks at a pixel and its 8 neighbours, multiplies them by 9 learned numbers, and adds them up. Each of the 16 **channels** is its own
stencil, and each learns a different pattern, such as "a slightly rising line" or "a tall streak".

*Real life:* a set of 16 rubber stamps. Each lights up when the picture beneath it matches its shape.

**Dilation: spaced-out stencil.** Same 9 numbers, but the points are spread apart. With dilation (time 8, freq 2) the stencil at (t, k) looks at:

```
 time →      t−8      t      t+8
 k+2          ●       ●       ●
 k            ●       ●       ●
 k−2          ●       ●       ●
```
It sees far along time without needing more weights.

*Real life:* to check a road is straight, you look at spots far apart. You do not inspect every metre.

The dilations favour time (up to 8) over frequency (up to 2) on purpose. A whistle is long and thin, so the useful context runs along time.

**BatchNorm: keep the numbers in a healthy range.** It rescales each channel using a mean and spread, with 2 learned values per channel. During training this uses the batch; at inference, stored averages.

**ReLU: the on/off decision.** `ReLU(v) = max(0, v)`, so −3 → 0 and 2 → 2. Without it, stacked layers would collapse into one single linear operation.

**Skip connection.** `h = h + block(h)`. Each block only has to learn a *correction* to what already exists. This makes training much easier.
*Real life:* editing a draft instead of rewriting the essay from scratch at each pass.

**Head: combine 16 opinions into one.** A 1×1 convolution: a weighted sum of the 16 channels plus a bias. The result is a **logit**, any number.

**Sigmoid: logit → confidence.** `p = 1 / (1 + e^(−logit))`.

| Logit | −4 | −2 | 0 | 2 | 4 |
|---|---|---|---|---|---|
| Confidence | 0.018 | 0.119 | 0.5 | 0.881 | 0.982 |

### 6.3 Parameters: 14,209 weights, counted

| Layer | Calculation | Weights |
|---|---|---|
| Stem conv | 1 input × 16 outputs × 9 (no bias) | 144 |
| Stem BatchNorm | 16 × 2 | 32 |
| Each block conv | 16 × 16 × 9 | 2,304 |
| Each block BatchNorm | 16 × 2 | 32 |
| Six blocks | 6 × (2,304 + 32) | 14,016 |
| Head | 16 + 1 bias | 17 |
| **Total** | 144 + 32 + 14,016 + 17 | **14,209** |

This matches the saved `train_info.json`. It is tiny: VGG-16, a well-known image model, has about 138 million. Cost is **13,984 multiplications per node** (`macs_per_node`).

### 6.4 Receptive field: how much it can see

The output at one node depends only on inputs inside a window. Each layer adds `2 × dilation`:

| After | Time dilation | Frequency dilation | Window (frames × bins) |
|---|---|---|---|
| Stem | 1 | 1 | 3 × 3 |
| Block 1 | 1 | 1 | 5 × 5 |
| Block 2 | 2 | 1 | 9 × 7 |
| Block 3 | 4 | 2 | 17 × 11 |
| Block 4 | 8 | 2 | 33 × 15 |
| Block 5 | 1 | 1 | 35 × 17 |
| Block 6 | 2 | 1 | **39 × 19** |

So it sees **±19 frames (208 ms total) × ±9 bins (1.8 kHz total)**. I checked this by experiment: changing a single input pixel changed outputs exactly from −19 to +19 frames and −9 to +9 bins.

*Real life:* looking through a letterbox slot a fifth of a second wide and 1.8 kHz tall. That's long enough to see a line continuing, and a click looks like a short stub crossing it.

### 6.5 What the network adds beyond contrast

From the real node in section 5:

| Bin | 72 | 73 | 74 | 75 | **76** | 77 | 78 | 79 | 80 |
|---|---|---|---|---|---|---|---|---|---|
| x (input) | −0.03 | −0.12 | 0.17 | 0.61 | **0.92** | 0.29 | −0.24 | −0.37 | −0.50 |
| conf (output) | 0.000 | 0.000 | 0.000 | 0.990 | **0.999** | 0.424 | 0.000 | 0.000 | 0.000 |

Across these nine bins the input changes gradually. The output is nearly a switch: two bins are almost certain (0.990 and
0.999), the shoulder at bin 77 is unsure (0.42), and the rest round to 0, including bin 74, which stands 3 dB above its
floor. The network uses the 39 × 19 window around each node to decide which bins lie on the line. That is visible in the
figure too: panel B is grainy, while panel C is nearly clean.

### 6.6 Running it on long files

| Parameter | Value | Why |
|---|---|---|
| `tile_frames` | 2048 | Split long files into tiles to save memory |
| `halo_frames` | 32 | Extra context on each side; must be ≥ 19 (code checks) |

Example, a 60 s file of 11,249 frames: the first tile outputs frames 0–2047 from input 0–2079. The second outputs 2048–4095 from input 2016–4127. Because the halo exceeds the 19-frame radius, the output is identical with or without tiling (a test verifies this).

**S5's output** (`DetectionMap`) has shape `(T, F)`, with values in 0–1. S5 does **no thresholding**. Deciding what counts as a whistle is left to S6.

---

## 7. How RidgeNet was taught

Sections 7.1–7.6 happen only during training. None of it runs when the detector is used.

### 7.1 Real backgrounds (`synth/backgrounds.py`)

**Why real noise?** Real ocean noise is messy, with boats, snapping shrimp and hydrophone quirks, and no formula imitates it well.

**Why screen it?** Real whistles left in a background would be labelled "not a whistle" and teach the wrong thing.

| Parameter | Value | Meaning |
|---|---|---|
| `n_files` | train 24, val 16, test 16 | 56 files from encounter 191; no file shared between splits or with the validation sets |
| `windows_per_file` | train 20, val 12, test 12 | Kept per file, at most |
| `window_s` | 3.0 | Length of each window |
| `candidates_per_file` | 60 | **Not read by the code.** It actually tries one start per second, about 57 for a 60 s file |
| `screen_db` | 8.0 | "Tonal" means this far above the floor... |
| `screen_persist`, `screen_fraction` | 9, 0.7 | ...for ≥ 70 % of a 9-frame span... |
| `screen_guard_bins` | [3, 5] | ...with neighbours 3–5 bins away *not* tonal (so it's narrow) |
| `screen_max_score` | 0.02 | Keep only windows scoring at or below this |
| `p_time_reverse` | 0.5 | Half of training windows are played backward |

**Ridge score** = the fraction of frames holding a narrow, persistent ridge.

**Steps:** score a window every second → sort by score → take the lowest, keeping windows at most 50 % overlapping → stop at the cap or the limit.

**Worked example (real run).** Pure noise scores 0.0. A 0.3 s, 15 dB ridge in a 3 s window scores as follows:

| Sweep rate | 0 Hz/s (flat) | 879 | 1,758 | 2,637 | 3,516 and faster |
|---|---|---|---|---|---|
| Score | 0.093 | 0.078 | 0.050 | 0.032 | **0.000** |

The flat result matches the config comment ("a single 0.3 s whistle scores ~0.10"). The last column shows a real weakness: **the screen misses whistles sweeping faster than about 3.5 kHz/s**, because they don't stay in one bin long enough. This is one reason the label fix in 7.5 was needed.

### 7.2 Fake whistles (`synth/whistles.py`)

| Parameter | Value | Meaning |
|---|---|---|
| `p_n_whistles` | 0.10, 0.25, 0.25, 0.18, 0.12, 0.10 | Chance of 0, 1, 2, 3, 4, 5 whistles per window (average 2.27) |
| `p_scenario` | random 0.6, crossing 0.2, parallel 0.2 | How the second whistle relates to the first |
| `duration_s` | 0.10–1.00, log-uniform | Median about 0.32 s |
| `f_range_hz` | 2,300–23,700 | Allowed pitch range |
| `slope_max_hz_per_s` | 60,000 | Fastest allowed sweep |
| `n_knots` | 2–6 | Number of control points |
| `p_ripple`, `ripple_rate_hz`, `ripple_depth_hz` | 0.3, 5–20, 30–250 | Optional wobble |
| `snr_mix` | 25 %: −2 to 4 dB; 50 %: 4 to 12; 25 %: 12 to 24 | Mostly faint or moderate on purpose |
| `p_harmonic2`, `p_harmonic3` | 0.6, 0.3 | Chance of adding harmonics |
| `harmonic_rel_db` | −15 to −3 | Harmonic level (3rd is a further 5 dB lower) |
| `parallel_offset_bins` | 2–4 | Gap for parallel pairs |

Shape styles: up 25 %, wavy 25 %, down 20 %, arch 15 %, valley 10 %, flat 5 %.

**Step-by-step, one whistle** (*hand-picked illustration*; the formulas are the code's):
1. **Duration:** 0.5 s, so 96,000 samples.
2. **Style and knots:** "up" with 3 knots.
3. **Pitch points:** start 8,000 Hz; add positive jumps 700 and 300 → 8,000, 8,700, 9,000 Hz at times 0, 0.2, 0.5 s.
4. **Smooth curve:** PCHIP interpolation gives one frequency per sample without overshoot.
5. **Limits:** if too steep, compress about the mean. If outside the range, compress or shift it back in.
6. **Loudness:** draw SNR = 12 dB. If background magnitude at this pitch is `L = 0.002`, then `amp = 10^(12/20) × 0.002 / 552.96 = 1.44e-5`. Its peak spectrogram magnitude is then 1.44e-5 × 552.96 = 0.00796, exactly 12 dB above L.
7. **Fade in and out:** Tukey window plus slight amplitude wobble.
8. **Make the waveform:** `phase = 2π × cumsum(f) / fs`, then `sin(phase)`. At 10 kHz, phase advances 18.75° per sample. Using running phase keeps the wave smooth as pitch changes.
9. **Harmonics:** with 60 % chance add `sin(2 × phase)`; for example, at −8 dB relative.

**Scenarios:**
- *Crossing:* mirror the first whistle about its mean pitch, so they make an X. Teaches the network not to break at intersections.
- *Parallel:* the same shape 2–4 bins away. Teaches it to keep close neighbours apart.

### 7.3 Fake clicks and sweeps: the distractors

They are never labelled as positives, so the network learns to ignore them.

| Parameter | Value | Meaning |
|---|---|---|
| `p_click_train`, `n_trains`, `n_clicks` | 0.6, 1–3, 3–25 | How many |
| `ici_ms` | 10–80 | Time between clicks |
| `center_khz`, `decay_ms` | 8–70, 0.05–0.30 | Pitch and length of a pulse |
| `level_db` | 10–35 | Above the window's RMS |
| `p_sweep_train` | 0.2 | Repeating broadband sweeps, imitating echosounders |

They are loud but carry no target, so the network is punished for reacting to them.

### 7.4 Answer key: target y and weight w (`_labels`)

| Parameter | Value | Meaning |
|---|---|---|
| `sigma_bins` | 0.8 | Width of the soft ridge |
| `snr_pos_db` | 3.0 | Below this, a part of a whistle counts as invisible |
| `ignore_radius_bins` | 2 | Ignore this far around an invisible part |
| `min_envelope` | 0.05 | Skip the very quiet fade edges |

**Why a soft ridge?** True pitch usually falls between bins, and energy spreads over about 3 bins (section 4). A hard yes/no on a single pixel would be wrong.

**Worked example.** At some frame the whistle is at 10,000 Hz: 10,000 / 93.75 − 22 = **position 84.67** in the band. Then `y = exp(−0.5 × (distance / 0.8)²)`:

| Band position | 83 | 84 | 85 | 86 | 87 |
|---|---|---|---|---|---|
| Distance | 1.67 | 0.67 | 0.33 | 1.33 | 2.33 |
| y | 0.113 | 0.704 | **0.918** | 0.251 | 0.014 |

**Why a weight?** The rule is "**don't punish the network for what can't be seen**":
- Whistle part with SNR ≥ 3 dB → y is the ridge, weight 1. It must be found.
- Whistle part with SNR < 3 dB → weight 0 within ±2 bins. It is neither right nor wrong to detect.
- Everything else → y = 0, weight 1. It must stay dark.

*Real life:* a teacher doesn't mark a question that got smudged off the photocopy.

![One synthetic training sample](figures/detector_v2c_synthetic_sample.png)

*One sample from the real generator with v2c's settings, over an encounter-191 background from the training bank. Its 5
whistles have SNRs of 4.5, 19.8, 6.0, 13.1 and 16.6 dB; each is a target wherever it is loud enough to see (B). Panel C
shows the parts too faint to see and, from section 7.5, probable real whistles already in the background. The network is
marked neither way on those.*

### 7.5 The background-label fix: the v2c improvement

**The problem.** Screening is imperfect. Faint real whistles stay in the backgrounds, and without the fix they're labelled "not a whistle". The network is literally being taught to ignore faint whistles.

**The fix.** Find probable real ridges with a classical method using no labels, then give those nodes **weight 0**.

| Parameter | Value | Meaning |
|---|---|---|
| `ignore_background_ridges` | true | Turn on |
| `bg_ridge_len` | 25 | Line length in frames |
| `bg_ridge_slopes` | 13 slopes, −1 to +1 bins/frame | Line angles to try |
| `bg_ridge_db` | 4.0 | Median dB above floor needed |
| `bg_ridge_dilate` | [1, 3] | Widen the mask slightly in frequency |

**Steps, for each node:**
1. Lay a 25-frame "ruler" through it at each of the 13 slopes.
2. For each, take the **median** dB-above-floor along the ruler.
3. Take the largest median over all slopes.
4. If above 4 dB, mark it.

**Why it works.** A median along a line is high only if most of the line is bright. Clicks cover 1–3 of 25 frames and noise is random, so neither scores high.

**Worked example (real run).** Noise image plus a 10 dB ridge rising 0.3 bins/frame:

| Node | Statistic | Marked? |
|---|---|---|
| On the ridge | 6.07 dB | Yes |
| Away from it | 1.07 dB | No |

With no ridge, 0 % of nodes were marked.

*Real life:* to tell if a faint scratch on a photo is real, lay a ruler along it and check whether the darkness continues. Dust specks don't continue.

**Measured on real backgrounds:** it marks 2.19 % of nodes, against 0.65 % of phase-randomised noise, so about 70 % of what it marks is real structure. Isolated effect, v2c vs v2b: **+24 / −11 whistles, p = 0.041**.

### 7.6 The loss: how wrongness is measured (`train.py`)

`Loss = weighted BCE + dice_weight × Dice`

| Parameter | Value | Meaning |
|---|---|---|
| `pos_weight` | 6.0 | Whistle nodes (y > 0.1) count 6× |
| `dice_weight` | 1.0 | Equal share for Dice |

**Why two parts?**
- **BCE** judges each node separately. On its own there's a trap: in the sample above only about 0.78 % of nodes are whistle, so answering "no whistle anywhere" would look nearly perfect. Hence `pos_weight`.
- **Dice** measures overlap between predicted and true shapes. It ignores the sea of empty background.

**Worked example (real run)** with 4 nodes: y = [1, 0.46, 0, 0], w = [1, 1, 1, **0**].

| Prediction p | Situation | BCE | Dice | **Total** |
|---|---|---|---|---|
| [0.9, 0.5, 0.05, 0.9] | Good | 1.614 | 0.166 | **1.780** |
| [0.1, 0.1, 0.05, 0.9] | Missed the whistle | 6.854 | 0.523 | **7.378** |
| [0.9, 0.5, 0.9, 0.9] | False alarm at node 3 | 2.365 | 0.315 | **2.680** |
| [0.9, 0.5, 0.05, **0.01**] | Only the ignored node changed | 1.614 | 0.166 | **1.780** |

The hand calculation for the "good" row:

```
Node 1: −ln(0.9) = 0.105, × 6 (whistle)               = 0.632
Node 2: y=0.46, p=0.5: 0.693, × 6 (whistle)           = 4.159
Node 3: −ln(0.95) = 0.051, × 1                        = 0.051
Node 4: weight 0                                      = 0
BCE  = 4.842 / (sum of w = 3)                         = 1.614

overlap = 0.9×1 + 0.5×0.46                            = 1.13
Dice = 1 − (2×1.13 + 1) / (1.45 + 1.46 + 1)           = 0.166
```

What this shows:
- Missing a whistle costs far more than a false alarm, which favours recall by design.
- The last row equals the first: the ignored node really has no effect.
- The good row isn't 0, because a soft target such as 0.46 can't reach zero BCE.

### 7.7 The training loop

| Parameter | Value | Meaning |
|---|---|---|
| `steps`, `batch_size` | 6,000, 16 | 96,000 patches, each freshly generated |
| `crop_frames` | 256 (1.37 s) | Random crop from the 3 s sample |
| `lr` | 0.003 peak | Learning rate; OneCycle, rising for the first 10 %, then falling |
| `weight_decay` | 0.0001 | Keeps weights small (AdamW) |
| `val_every`, `val_samples` | 500, 600 | Check against a fixed validation set |
| `seed` | 20261008 | Makes the data stream reproducible |

**One step:**
1. Generate 16 patches: background + whistles + clicks → STFT → conditioning.
2. Run the network, compute loss.
3. Backpropagate: find how each of the 14,209 weights affects the loss.
4. Update the weights with AdamW.
5. Every 500 steps, score validation and **save only if node F1 is the best so far**.

**Actual run (`ridgenet-v2c`), RTX 5060 Laptop GPU, 3,878 s (about 65 min):**

| Step | 500 | 1000 | **1500** | 2000 | 2500 | 3000 | 4000 | 5000 | 6000 |
|---|---|---|---|---|---|---|---|---|---|
| Node precision | 0.616 | 0.723 | **0.675** | 0.652 | 0.658 | 0.658 | 0.620 | 0.632 | 0.618 |
| Node recall | 0.689 | 0.659 | **0.715** | 0.742 | 0.715 | 0.732 | 0.762 | 0.748 | 0.762 |
| Node F1 | 0.651 | 0.690 | **0.695** | 0.694 | 0.686 | 0.693 | 0.683 | 0.686 | 0.683 |

**The saved checkpoint comes from step 1500**, not 6000. F1 barely moves after step 1000 (0.681–0.695), so the choice
between these steps is close to noise.

---

## 8. Stage S6: the tracker (`tracking.py`)

Confidence maps are still only pixels. S6 turns them into separate whistles, in three steps. It uses rules, not learning.

### 8.1 Step 1: find peaks in each frame

| Parameter | Value | Meaning |
|---|---|---|
| `peak_threshold` (τ) | 0.5 | Minimum confidence |
| `broadband_frame_fraction` | 0.30 | Skip the frame if more than this share of nodes is above τ |
| `min_peak_separation_bins` | 2 | Closer peaks merge (187.5 Hz) |

**Steps, per frame:**
1. Mark local maxima along frequency that are ≥ τ.
2. If more than 30 % of the band is above τ (more than 70 of 235 nodes), treat the frame as a click and drop it.
3. Refine to a fraction of a bin: `k' = k + (right − left) / (left + centre + right)`.
4. If two peaks are under 2 bins apart, keep the stronger.

**Worked example (real run).** One frame, τ = 0.5:

```
bin:   0    1    2    3    4    5    6     7    8    9
conf: 0.1  0.2  0.7 [0.9] 0.6  0.1  0.05  0.3 [0.5] 0.2     (remaining bins 0)
```
- Peak at bin 3: 3 + (0.6 − 0.7) / (0.7 + 0.9 + 0.6) = **2.955**
- Peak at bin 8: 8 + (0.2 − 0.3) / (0.3 + 0.5 + 0.2) = **7.900**

**Too close:** conf = 0.1, **0.8**, 0.3, **0.6**, 0.1 gives peaks at 1.167 and 2.800, which are 1.63 bins apart. They merge and only the stronger, 1.167, survives.

**On the real node:** band index 54 is bin 76, with neighbours 0.990 and 0.424:
`76 + (0.424 − 0.990) / (0.990 + 0.999 + 0.424) = 75.765`, and × 93.75 = **7,103.0 Hz**. That's exactly the frequency on the real track.

### 8.2 Step 2: link peaks over time

*Real life:* air-traffic radar. Each sweep shows blips. The controller predicts where each plane should be, matches blips to planes, and keeps following a plane briefly if it disappears behind a cloud.

| Parameter | Value | Meaning |
|---|---|---|
| `predict_points` | 5 | Fit a line through the last 5 points |
| `gate_base_bins` | 3.0 | Search radius (±281 Hz) |
| `gate_growth_per_miss` | 0.5 | Widens per missed frame |
| `gate_max_bins` | 8.0 | Limit (±750 Hz) |
| `max_gap_frames` | 12 | Give up after this many misses (64 ms) |

**Steps, per frame:**
1. **Predict** each active track's next bin with a straight line.
2. **Gate:** `gate = min(8, 3 + 0.5 × misses)`. For 0, 1, 2, 4, 10 misses: 3, 3.5, 4, 5, 8.
3. **Cost** per track and peak: `distance / gate + 0.3 × (1 − confidence)`. Impossible if outside the gate.
4. **Assign** using the Hungarian algorithm, which finds the lowest *total* cost.
   *Real life:* giving taxis to passengers to minimise total distance. The closest pair isn't always matched, because that may leave someone else stranded.
5. **Unmatched track:** misses + 1. Over 12, it closes. This is "coasting".
6. **Unmatched peak:** starts a new track.

**Worked example (real run).** A whistle rising 2 bins per frame, missing for 2 frames, plus a separate tone at bin 150 appearing in frames 7–8.

| Frame | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Peaks | 100 | 102 | 104 | 106 | 108 | none | none | 114.2, 150 | 116.1, 150 | 118 |

At frame 7:
- The line through 100…108 predicts **114.0**.
- There have been 2 misses, so gate = 3 + 0.5 × 2 = **4 bins**.
- Peak 114.2: distance 0.2, inside the gate. With confidence 0.8, cost = 0.2/4 + 0.3 × 0.2 = **0.11**.
- Peak 150: distance 36, outside. So it starts a new track.

Result from the code:
```
Track 0: frames 0,1,2,3,4,7,8,9   bins 100,102,104,106,108,114.2,116.1,118
Track 1: frames 7,8               bins 150,150
```
Later, S6 fills frames 5 and 6 by interpolation and marks them as *not observed*.

**Crossing test (real run).** One whistle rising 100→130, another falling 130→100, crossing in the middle. Output: both stay correct:
```
Track 0: 100, 102, 104, ... 126, 128, 130
Track 1: 130, 128, 126, ... 104, 102, 100
```
The straight-line prediction carries each through the X.

Tracks with just one peak are dropped immediately.

### 8.3 Step 3: filter out bad tracks

| Rule | Parameters | Rejects | Why |
|---|---|---|---|
| `too_short` | `min_track_frames` = 12 (64 ms) | Span under 12 frames | Likely noise specks |
| `low_observed_fraction` | `min_observed_fraction` = 0.5 | Under 50 % real peaks | Mostly guessed |
| `low_confidence` | `min_mean_conf` = 0.55 | Mean confidence under 0.55 | Network wasn't sure |
| `too_steep` | `max_mean_slope_bins_per_frame` = 3 (52.7 kHz/s) | Too fast on average | Not a plausible whistle |
| `duplicate` | `duplicate_tol_bins` = 1.5, `duplicate_min_overlap` = 0.8 | Same path as a stronger track | Same whistle found twice |
| `synchronous_comb` | `comb_min_tracks` = 6, start and span tolerance 3 frames | 6+ tracks starting together with equal length | Pulse-train lattice |
| `harmonic` | `harmonic_orders` = 2, 3, 4; `harmonic_rel_tol` = 0.03; `harmonic_min_overlap` = 0.7 | Pitch is 2×, 3× or 4× a lower track | Keep fundamentals only |

**Worked example (real run).** Seven tracks into the real filter:

| Track | Description | Result |
|---|---|---|
| 0 | 40 frames, rising, confidence 0.8 | **Kept** |
| 1 | 8 frames | `too_short` |
| 2 | Only 1 in 3 frames observed | `low_observed_fraction` (0.33) |
| 3 | Confidence 0.50 | `low_confidence` |
| 4 | Rising 4 bins/frame | `too_steep` |
| 5 | Same as track 0 but 0.8 bins higher, confidence 0.6 | `duplicate` of 0 |
| 6 | Exactly 2× track 0's pitch | `harmonic` of 0 |

Also: seven tracks starting within a frame, with 14–15 frame lengths, were all rejected as `synchronous_comb`.

**Harmonic check:** track at 8,000 Hz and one at 16,000 Hz gives a ratio of 2.00. With 3 % tolerance, 1.94–2.06 counts. At least 70 % of the upper track must overlap the lower in time, and at least 80 % of overlapping frames must fit the ratio.

**The switch:** the VAE-GMM dataset wants fundamentals, so suppression is on (`decisions.s6.suppress_harmonics`).

### 8.4 Output

Each track has `frames`, `freq_hz` (one value per frame), `conf` and `observed`. Every rejection is kept with its reason.

---

## 9. Choosing τ and measuring performance

### 9.1 Calibration of τ (`eval-synth --calibrate`)
Rule: over τ = 0.30, 0.35, … 0.80, keep those with ≤ 2 false tracks/min on clean negatives, keep those within 0.01 of the
best recall, then choose the one nearest 0.5. It was applied once, to `ridgenet-v1` on synthetic validation
(`models/detector/ridgenet-v1/calibration.json`), and gave **0.5**. v2c was compared, and is used, at that same threshold;
it was not recalibrated.

Every candidate had 0 false tracks/min on clean negatives, and validation recall changed by only 0.015 across the grid, so
the data do not pick a precise value; 0.5 is the natural decision boundary of a confidence trained this way. Only
synthetic validation was used, never real recordings.

**Clean negatives** are backgrounds with phase randomised: same sound spectrum, but no whistle can survive. They give a false-alarm rate unaffected by leftover real whistles.

### 9.2 Synthetic test (`ridgenet-v2c`, τ = 0.5, run once)

A whistle counts as found if one track covers ≥ 60 % of its visible frames within 1.5 bins (140.6 Hz).

| Metric | Value |
|---|---|
| Node average precision | 0.584 |
| Track recall | 0.729 (399 of 547) |
| False tracks on clean negatives | **0.0/min** over 4.6 min |

| Whistle SNR | < 5 dB | 5–10 dB | 10–15 dB | ≥ 15 dB |
|---|---|---|---|---|
| Recall | 0.05 | 0.65 | 0.91 | 0.97 |

Against `ridgenet-v1` on the same whistles, paired: +28 / −14, p = 0.044
(`models/detector/compare_test_ridgenet-v1_vs_ridgenet-v2c.json`). So it is reliable above 10 dB, and nearly blind
under 5 dB. These numbers describe the synthetic task only: no one has labelled whistles in the 2017 recordings, so its
accuracy on real whistles is not known.

---

## 10. Full walkthrough on one real recording

File: `1705_20170930_015147_062.flac`, false killer whales (encounter 191, 30 Sep 2017), run on the laptop's CPU.

| # | Stage | Input → output | Real numbers |
|---|---|---|---|
| 1 | Read FLAC (S1) | File → samples | 6 channels × 30,000,000 samples at 500 kHz = 60.0 s; channel 0 kept |
| 2 | S2 | Resample | 11,520,000 samples at 192 kHz |
| 3 | S3 | High-pass 2 kHz | Same length |
| 4 | S4 | Samples → dB | (11,249 × 1025) |
| 5 | Band | Keep bins 22–256 | (11,249 × 235) = 2,643,515 nodes |
| 6 | Conditioning | dB → x | Same shape, values from −0.5 to 2.0 |
| 7 | RidgeNet | x → confidence | Same shape; 1.9 % of nodes ≥ 0.5 |
| 8 | Peaks | Confidence → peaks | 21,914 peaks; 7 frames skipped as broadband |
| 9 | Linking | Peaks → tracks | 678 tracks; 25 single-peak ones dropped → 653 |
| 10 | Filter | Tracks → kept | −159 too short, −18 low observed, −41 comb, −57 harmonic → **378** |

Whole run: about **3.5–5 s** on the laptop's CPU for 60 s of audio, over two runs (S1–S4 about 2 s, most of it reading
the 6-channel FLAC; S5 0.6–2.1 s; S6 0.8 s). `python tools/detector_figures.py walkthrough` prints every number in this
section and in sections 5, 6.5 and 8.1.

**Following one real whistle (track 35):**

| Property | Value |
|---|---|
| Frames | 1146–1337 (192 frames, 1,024 ms) |
| Pitch | Falls from about 9,360 Hz to 4,890 Hz |
| Observed | 180 of 192 frames (94 %) ≥ 50 % → pass |
| Mean confidence | 0.996 ≥ 0.55 → pass |
| At frame 1242 (t ≈ 6.63 s) | Sections 5, 6.5 and 8.1: 18.3 dB above floor → 0.999 → 7,103.0 Hz |

In panel D this is the long track falling from about 9.4 to 5 kHz, from 6.1 s to the end of the window.

Panel C also shows what S6 removed. Two short lines near 14 kHz, at 4.7 s and 6.5 s, sit at twice the pitch of the
whistles below them, so they are dropped as harmonics and do not appear in panel D.

---

## 11. Known limitations

**From the project's own records**
- No real-data accuracy exists for `ridgenet-v2c`: no one has labelled whistles in the 2017 recordings.
- Nearly blind below about 5 dB SNR.
- Backgrounds come only from encounter 191, which is whistle-dense, so clean windows are scarce.
- The comb rule can discard a real whistle that starts with a pulse train (seen once in 15 files).
- `min_track_frames = 12` admits many short fragments: 37 % of dataset images are shorter than 30 frames.
- In very dense crossings, S6 can fragment or swap identities.

**Noticed while writing this guide (please check them before relying on them)**
1. **Pile-up at the lower edge.** `whistles.py:50` draws most starting pitches from a hard-coded 3,000–17,000 Hz, which
   `f_range_hz` doesn't change, and whistles that wander too low are shifted up to the edge. Measured over 4,000 contours,
   6 % of v2c's synthetic whistles sit exactly at its 2,400 Hz limit. The effect on the scores is unknown.
2. **The screen misses sweeping whistles** above about 3.5 kHz/s (section 7.1). The label fix partly covers this.
3. **The checkpoint comes from step 1500 of 6000**, since it's chosen by node F1 at τ = 0.5, a nearly flat curve. Later
   steps have higher recall and lower precision.

---

## 12. Parts list and commands

| Component | File | Config |
|---|---|---|
| S1 | `src/whistlepipe/audio.py` | `[decisions.s1]` |
| S2, S3, S4 | `src/whistlepipe/dsp.py` | `[paper]`, `[decisions.s2-s4]` |
| Conditioning | `src/whistlepipe/detector/conditioning.py` | `[decisions.s5.conditioning]` |
| RidgeNet + tiling | `src/whistlepipe/detector/ridgenet.py` | `[model]`, `[decisions.s5]` |
| S5 contract | `src/whistlepipe/detector/interface.py` | |
| Tracker | `src/whistlepipe/tracking.py` | `[decisions.s6]` |
| Backgrounds, label fix | `src/whistlepipe/synth/backgrounds.py` | `[synth.backgrounds]`, `[synth.labels]` |
| Whistles, clicks, labels | `src/whistlepipe/synth/whistles.py` | `[synth.whistles]`, `[synth.clicks]`, `[synth.labels]` |
| Data loading | `src/whistlepipe/synth/dataset.py` | |
| Training, loss | `src/whistlepipe/train.py` | `[train]` |
| Synthetic evaluation | `src/whistlepipe/evaluate.py` | |
| This guide's figures | `tools/detector_figures.py` | |

Config files: `configs/pipeline.toml` (the pipeline; `[decisions.s5].checkpoint` names v2c) and v2c's own generator and
training settings, `models/detector/ridgenet-v2c/detector_config.json` (`configs/detector.toml` holds v1's).
Saved model: `models/detector/ridgenet-v2c/`.

**Train and test a new version** (needs `encounter_191_audio/`; checkpoints are never overwritten, so a new run gets a
new version name, and its full settings are saved beside it):
```bash
python whistle.py build-backgrounds
python whistle.py build-ridge-masks
python whistle.py train --version ridgenet-v3
python whistle.py eval-synth --version ridgenet-v3 --split val --calibrate
python whistle.py eval-synth --version ridgenet-v3 --split test
python whistle.py compare-synth --versions ridgenet-v2c ridgenet-v3 --split test
```

**Redraw this guide's figures:**
```bash
python tools/detector_figures.py real
python tools/detector_figures.py synthetic
```

### Must be stated whenever you document results
- S5 and S6 are **new replacements**, not the paper's detector and not claimed to be equivalent.
- Synthetic metrics describe the synthetic task only, and aren't real-world accuracy.
- No one has labelled whistles in the 2017 recordings, so the detector's real-data accuracy is not known.

---

## 13. Quick revision

1. **What does S5 output?** A confidence between 0 and 1 for each node. No thresholding.
2. **What does S6 output?** Separate tracks of (time, frequency), plus rejection reasons.
3. **Why subtract a noise floor?** So the network judges contrast, not absolute level.
4. **Why median?** A loud whistle doesn't drag it upward.
5. **Why dilated convolutions?** A wide view from few weights, stretched along time because whistles are long.
6. **Why no pooling?** The output must stay aligned with the spectrogram pixels.
7. **Receptive field?** 39 frames × 19 bins = 208 ms × 1.8 kHz.
8. **Why 14,209?** 176 (stem) + 6 × 2,336 (blocks) + 17 (head).
9. **Where do the labels come from?** The known contours of the whistles we injected, never from a detector.
10. **What does weight 0 mean?** That node can't affect the loss.
11. **What was the v2c fix?** Stop teaching faint real whistles in backgrounds as negatives.
12. **Why the Hungarian algorithm?** It gives the best *overall* assignment of peaks to tracks.
13. **What does coasting do?** It lets a track survive up to 12 missed frames (64 ms), including through crossings.
14. **How is a click rejected?** The network learns to ignore it, frames with over 30 % of nodes active are skipped, and short tracks are filtered.
15. **Main result?** Held-out synthetic track recall 0.729, 0.65 for whistles 5–10 dB above the noise, and no false tracks on clean negatives. Real-data accuracy is unknown.
