<div align="center">

# Falsetto

**Short text messages hidden in synthetic false killer whale whistles**

A sender turns a line of text into a stretch of whistling meant to pass for a group of false killer whales. A receiver that holds the shared key turns the recording back into the exact text. So far, messages have been decoded in simulation only.

[![CI](https://github.com/anonymus-k-dot/cetacean_whistle_reproduction/actions/workflows/ci.yml/badge.svg)](https://github.com/anonymus-k-dot/cetacean_whistle_reproduction/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)](LICENSE)

<img src="whistlecode/paper/figures/fig_example_message.png" width="760" alt="Spectrogram of a sent message (whistles and clicks only) and of the same message at the hydrophone in encounter-276 sea noise at 10 dB SNR">

<sub>A sent message (whistles and clicks only), then the same message at the hydrophone in real sea noise at 10 dB SNR.</sub>

</div>

---

Falsetto is a biomimetic underwater messaging system. Its signals imitate an animal, so that a listener who picks them up should take them for wildlife and ignore them. Each data whistle carries 6 bits and is a new sample from a generative model of false killer whale (*Pseudorca crassidens*) whistles, trained on public NOAA recordings. It was built as an independent student course project in 2026 ([about this project](#about-this-project)).

The generative model follows the VAE-GMM method of Park *et al.*, *"A Generative Model for Cetacean Whistles Using Variational Autoencoder and Mixture of Gaussians"*, *IEEE Access* 14 (2026), 27877–27894, [doi:10.1109/ACCESS.2026.3664765](https://doi.org/10.1109/ACCESS.2026.3664765). It was reimplemented here from the paper and checked against the paper's reported results. That paper names biomimetic communication as the use for its model; the message system built on it here is this project's own work. **The project is not affiliated with or endorsed by the paper's authors or their institution.**

The code and older documents call the message system WhistleCode, its first working name.

### At a glance

- **What it does.** Text is packed into 5-bit characters and protected by error-correcting codes. Each code symbol is one whistle: one of 16 learned whistle shapes at one of 4 key-chosen pitches. The data whistles are placed at the times real false killer whales whistled, among cover whistles and clicks. A median 41-character message takes 142 s, about 1.2 bit/s.
- **Does it deliver?** In simulation, yes in a clean channel (200 of 200 messages) and mostly in real sea noise: 84.5 % exact at 10 dB in sea recordings kept back for the final test, against a pass mark of 95 % set before the test. No false message was accepted in 7,900 tries.
- **Does it pass for whales?** Not yet. A trained classifier cannot tell the whistle timing from real whistling on its own (AUC 0.440; the mark was ≤ 0.60), but it can inside sea noise (0.684). A classifier that looks at whistle shapes tells coded whistles from real ones (AUC 0.944; the mark was ≤ 0.75). An AUC of 0.5 means a classifier cannot tell the two apart; 1.0 means it always can.
- **What it stands on.** A generative model of false killer whale whistles, rebuilt from Park *et al.*'s method and trained on 63,490 whistles from one NOAA recording session, and a new compact whistle detector, RidgeNet. The rebuilt network has exactly the paper's size and cost. Its images match the paper's on SSIM (0.990 against 0.986) but not on PSNR (32.8 dB against 44.5 dB) or conditional-generation precision (65–77 % against 83–91 %).
- **Not done.** No message has yet been decoded after playing through a real speaker, in air or in water.

## Contents

[How it works](#how-it-works) · [Results in simulation](#results-in-simulation) · [What is new](#what-is-new) · [The whistle model](#the-whistle-model) · [The whistle detector](#the-whistle-detector) · [Getting started](#getting-started) · [Repository layout](#repository-layout) · [Research integrity](#research-integrity) · [Limitations](#known-limitations) · [Documentation](#documentation) · [About this project](#about-this-project) · [Citation](#citation)

## How it works

```mermaid
flowchart LR
    subgraph SEND["Sender"]
        direction TB
        T1["Text"] --> B["5-bit characters + CRC-16<br/>scrambled with the key"]
        B --> R["Reed–Solomon over GF(64)<br/>6 bits per whistle"]
        R --> W["Whistles: 16 shapes × 4 pitches<br/>at real whistle times, among cover whistles"]
    end
    subgraph SEA["Sea (simulated)"]
        direction TB
        N["Real ocean noise<br/>at a set SNR · Doppler"]
    end
    subgraph RECV["Receiver (holds the key)"]
        direction TB
        D["Whistle detector + tracker"] --> S["Start signal, header,<br/>each slot's shape and pitch"]
        S --> X["Reed–Solomon repair<br/>CRC check"]
        X --> T2["Text"]
    end
    M["Whistle model<br/>VAE + Gaussian mixture"] -.-> W
    W --> N --> D
```

1. **Sender.** A text message is packed into a 5-bit alphabet (raw UTF-8 for anything outside it), checked by CRC-16, scrambled with the key and protected by Reed–Solomon over GF(64). Each 6-bit symbol becomes one whistle: one of 16 mixture components of the whistle model gives the shape (4 bits), and one of 4 key-chosen pitches gives the rest (2 bits). Every data whistle is a fresh sample from its component, so no shape repeats exactly.
2. **Timing.** Whistle times are borrowed from real false killer whale recordings. Data whistles sit among cover whistles, recorded voices and clicks, at slots that only the key reveals.
3. **Receiver.** It runs the whistle model's own detector and tracker, finds the three-whistle start signal, reads each whistle at its key-derived slot, and repairs the message using erasures. Text is released only if the CRC check passes.

<div align="center">

<img src="whistlecode/paper/figures/fig_alphabets.png" width="720" alt="Left: the 16 whistle shapes of the message system's alphabet, curved contours drawn from the whistle model's mixture components. Right: the 16 straight chirps of the baseline modem. Scale bars: 1 kHz and 200 ms">

<sub>**The alphabet.** Left: the 16 whistle shapes the message system writes with, each one a component of the whistle model. Every data whistle is a fresh sample of its shape, at one of four key-chosen pitches. Right: the 16 straight chirps of the baseline it is compared with.</sub>

</div>

The sent file contains whistles and clicks only. In the tests the sea is simulated by adding real ocean noise at the receiver, taken from NOAA recordings of encounters (recording sessions with a group of animals) that the model never saw: one for development (encounter 214) and one kept back for the final test (encounter 276).

## Results in simulation

<table>
<tr>
<td width="50%"><img src="whistlecode/paper/figures/fig_success_vs_snr.png" alt="Share of messages decoded exactly against narrowband SNR for the message system in two noise encounters and for a chirp baseline"></td>
<td width="50%"><img src="whistlecode/paper/figures/fig_covert_shapes.png" alt="Bar chart of discriminator AUC against real encounter-276 whistles: real encounter-214 whistles 0.696, coded whistles 0.932 to 0.944, chirp baseline 0.992, pass mark 0.75"></td>
</tr>
<tr>
<td><sub>Messages decoded exactly against SNR, in two noise encounters and for a 16-chirp baseline. The baseline needs about 10 dB more SNR for the same success.</sub></td>
<td><sub>The whistle-shape test, the result that most needs work. A trained classifier scores how well it tells each set from real whistles (0.5 means it cannot). Real whistles from another encounter score 0.696; the coded whistles score 0.93–0.94, over the 0.75 pass mark.</sub></td>
</tr>
</table>

The pass marks were set in the plan before any test ran, and the results are reported as measured, failures included. All tests use the epoch-101 model and a frozen configuration.

| Test | Pass mark | Measured | Verdict |
|---|---|---|---|
| Clean channel | 100 % exact | 200 / 200 | Pass |
| Held-out sea noise, 10 dB | ≥ 95 % exact | 84.5 % (97 % for messages under 60 data whistles) | Fail |
| False messages: wrong text, wrong key, or no message present | 0 | 0 in 7,900 tries (3,700 + 3,700 + 500) | Pass |
| Timing classifier, message stream on its own | AUC ≤ 0.60 | 0.440 | Pass |
| Timing classifier, inside held-out sea noise | AUC ≤ 0.60 | 0.684 | Fail |
| Whistle-shape classifier | AUC ≤ 0.75 | 0.944 (real whistles from two encounters: 0.696) | Fail |

A median compact-text message (41 characters) takes 142 s of airtime, about 1.2 bit/s. In these tests, a sender closing on or moving away from the receiver at 2 m/s cut success to 14–22 %. A Doppler and clock-drift correction added to the receiver afterwards decodes 49–50 of 50 messages at every speed from −3 to +3 m/s, measured in development noise only. Echoes still cost messages.

<div align="center">

<img src="whistlecode/paper/figures/fig_sea.png" width="640" alt="Left: share of messages decoded exactly at 15 dB against closing speed from −3 to +3 m/s, 100 % at rest falling to 2–4 % at 3 m/s. Right: share decoded with simulated echoes and absorption at ranges 0.2 to 2 km, for 5, 10 and 20 dB SNR">

<sub>**The simulated sea, before the drift correction.** Left: messages decoded exactly at 15 dB as the sender moves towards (positive) or away from (negative) the receiver. Right: with echoes and absorption at ranges up to 2 km, at three noise levels.</sub>

</div>

Full tables are in [`RESULTS.md`](whistlecode/paper/RESULTS.md), the method in [`TEST_PROTOCOL.md`](whistlecode/paper/TEST_PROTOCOL.md), and whom the system is meant to fool, and what may be claimed, in [`THREAT_MODEL.md`](whistlecode/THREAT_MODEL.md).

> **Responsible use.** The system has been tested in simulation only. Playing synthetic whistles near wild animals requires the appropriate permits.

## What is new

Published biomimetic schemes modify a whistle-like carrier, replay or rearrange recorded calls, synthesise calls from hand-made signal models, or train a network to hide bits inside a carrier. Here the symbols are the mixture components of an explicit density model of one species' whistles, and every data whistle is a fresh sample from its component. None of the published systems read so far works this way. The search covered one literature index, and some papers were read at abstract level only ([`RELATED_WORK.md`](whistlecode/RELATED_WORK.md), sections 4, 5 and 7).

What is not new: imitating false killer whales, a deep-learning receiver, cover calls, and the steganography framing all have published precedents. The design trades rate for naturalness: about 1.2 bit/s, against 20–300 bit/s for schemes that put bits inside each call, and several published schemes have lake or sea trials where this one has none.

## The whistle model

The message system's whistles come from a generative model of false killer whale whistles, built with the method of Park *et al.* (2026). It is trained on the paper's source collection: recordings from the 2017 HICEAS survey, released by NOAA as part of DCLDE 2022. All eight false killer whale encounters of ship 1705 (1,415 one-minute files) were processed into 180,154 whistle images, and the model is trained on one of them, encounter 191 (63,490 images). The selection of files differs from the paper's.

```mermaid
flowchart LR
    subgraph PRE["Preprocessing"]
        direction TB
        A["Raw hydrophone audio<br/>500 kHz · 6 channels"] --> B["Spectrogram<br/>192 kHz · 93.75 Hz × 5.33 ms"]
        B --> C["RidgeNet detector + tracker<br/>(new)"]
        C --> D["Whistle images<br/>128 × 128"]
    end
    subgraph MOD["Generative model"]
        direction TB
        E["VAE encoder"] --> F["Latent space<br/>L = 64"]
        F --> G["Gaussian mixture prior<br/>K = 3,000 · full covariance"]
        G --> H["VAE decoder"]
    end
    subgraph APP["Uses"]
        direction TB
        J["Message system<br/>text ⇄ whistles"]
        I["Web demo<br/>recreate · classify · generate"]
    end
    PRE --> MOD --> APP
```

Whistle contours are extracted from spectrograms and rendered as 128 × 128 images. A variational autoencoder (latent dimension L = 64, with an adversarial critic) learns a latent space, and a full-covariance Gaussian mixture models that space as an explicit prior that can be sampled. To generate, the model picks a mixture component, draws a latent vector from it and decodes it into a whistle image; the image is turned back into sound as a tone that follows the whistle's contour, as in the paper's Fig. 2.

<div align="center">

<img src="post_training/out/gmm_check_K3000_samples.png" width="760" alt="Five rows of twelve whistle images: real whistles; a new sample from each real whistle's mixture component; two rows of new whistles drawn from the mixture; and a row of shapeless blobs from the same decoder fed plain random numbers">

<sub>**What the model makes** (epoch 101). Top row: real whistles. Second row: a new whistle from the mixture component each real one belongs to. Middle rows: new whistles drawn from the mixture. Bottom row: the same decoder fed plain random numbers instead of mixture samples, which gives blobs, not whistles; the mixture is what makes generation work.</sub>

<img src="models/vaegmm/V1_L64_b1e-4_critic_E191/samples_epoch_001.png" width="760" alt="Training after epoch 1: twelve real whistles above blank reconstructions and noise patterns"><br>
<img src="models/vaegmm/V1_L64_b1e-4_critic_E191/samples_epoch_100.png" width="760" alt="Training after epoch 100: twelve real whistles above reconstructions that follow them closely, and blobs from plain random numbers">

<sub>**Learning.** The same twelve real whistles (top of each strip) and the model's reconstruction of each (middle), after the first epoch of training and after epoch 100. The bottom row of each strip is the decoder fed plain random numbers.</sub>

</div>

Most preprocessing steps follow the paper. The paper's detector and tracker were not available, so both are new designs here ([research integrity](#research-integrity)). The stage-by-stage table, with the basis for each choice, is in the [technical reference](docs/TECHNICAL_REFERENCE.md#stages-and-their-basis).

### Checked against Park *et al.*

Because the model follows a published method, its numbers can be set beside the paper's to check the implementation. All results in this section are for the epoch-101 checkpoint, trained on 63,490 images from encounter 191. The full side-by-side record is in [`post_training/out/paper_comparison.csv`](post_training/out/paper_comparison.csv).

<table>
<tr>
<td valign="top" width="52%">

**Table 1: reconstruction (L = 64)**

| Metric | This work | Paper |
|---|---:|---:|
| MSE ↓ (per-image sum) | 8.52 | 0.578 |
| PSNR (dB) ↑ | 32.84 | 44.53 |
| SSIM ↑ | 0.9898 | 0.9861 |
| KL (latent) | 860.6 | 43.19 |

**Table 3: conditional generation, 13 conditions**

| Metric | This work | Paper |
|---|---:|---:|
| Recall | 88.7–95.9 % | 98.2–99.3 % |
| Precision | 64.9–77.1 % | 82.7–90.8 % |
| F1 | 75.0–83.2 % | 90.1–94.4 % |

**Table 6: decoder cost (RTX 5060 Laptop GPU)**

| Measure | This work | Paper |
|---|---:|---:|
| Parameters | 368,097 | 368 k |
| FLOPs | 557.3 M | 557 M |
| Latency, B = 1 | 1.78 ms | 1.7 ms |
| Per image, B = 16 (warm GPU) | 0.120 ms | 0.11 ms |

</td>
<td valign="top" width="48%">

<img src="models/vaegmm/V1_L64_b1e-4_critic_E191/figures/fig12_lnFFD.png" alt="Fig. 12 heat map of ln FFD between real and generated whistles for 13 conditions, with the minimum of every row on the diagonal">

<sub>**The paper's Fig. 12, recomputed.** ln FFD between real (rows) and generated (columns) whistles. Every diagonal entry is its row's minimum, and the paper's near pairs 4/5 and 7/8 reappear.</sub>

<img src="models/vaegmm/V1_L64_b1e-4_critic_E191/figures/fig7_unconditional.png" alt="A 5 × 5 grid of synthetic whistle contours, each sampled from a different mixture component and decoded by the VAE">

<sub>Whistles sampled from 25 components of the fitted mixture and decoded by the VAE (the paper's Fig. 7 protocol).</sub>

</td>
</tr>
</table>

**Reading the numbers.** Only one of the four Table 1 metrics matches the paper: SSIM. MSE is about 15 times the paper's, PSNR is 11.7 dB lower, and the latent KL is about 20 times higher. The parameter and FLOP counts in Table 6 match because the architecture is the same, so they show that the network was built correctly, not that it was trained as well as the paper's. The likely causes of the gap are recorded but untested ([training spec](resources/TRAINING_SPECIFICATION.md) §3.10):

- Far fewer optimiser updates. Epoch 101 had 1,111 updates and epoch 150 has 1,650, against the paper's ≈ 76,800. The large single-GPU batch causes this.
- The BCE reconstruction loss.
- Different images, from the new detector and a single encounter.

Table 3 trails the paper in value but matches it in structure.

**Two checkpoints.** Training ran on one A100 GPU to 150 epochs, and two checkpoints are kept, each with its own fitted mixture; the web demo can use either. Epoch 101 (shown on the page as Nyx) is the one the message system and the comparison above use. Epoch 150 (Delphi), the end of the run, was checked the same way and does a little better (PSNR 34.8 dB, SSIM 0.993, Table 3 F1 79–86 %), but again only SSIM matches the paper. Both pass a check that generated whistles do not copy the training whistles. The full records of both, including the paper's Fig. 11, Table 2 and Figs. 13–14 for epoch 150, are in the [technical reference](docs/TECHNICAL_REFERENCE.md#vae-gmm).

## The whistle detector

The paper's detector is not available, so the detector here is a new, compact network, **RidgeNet** (about 14,000 parameters, fully convolutional). It is trained only on synthetic whistles laid over real ocean backgrounds, because no labelled whistles exist for these recordings, and the same detector reads the whistles in the message receiver. It is described in a preprint, *RidgeTrace: extracting toothed whale whistle contours without annotated training data*, bioRxiv (2026), [doi:10.64898/2026.11.22.768378](https://doi.org/10.64898/2026.11.22.768378), which has not been peer reviewed.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/figures/detector_synthetic_sample.png" alt="Three panels over 3 s: a training input with synthetic whistles and clicks over a noisy background; the target, the ridge of the loud whistle; and the ignored parts, whistles too faint to see"></td>
<td width="50%" valign="top"><img src="docs/figures/detector_stages_real_clip.png" alt="Four panels over 2.5 s of a real melon-headed whale recording: the spectrogram, the input relative to the local noise floor, the network's confidence per point, and the tracked whistles in orange over the experts' labels in blue"></td>
</tr>
<tr>
<td valign="top"><sub><b>How it learns.</b> One synthetic training sample: whistles of known shape and clicks laid over a background recording (A). The network is taught the ridge of the loud whistle (B) and is not marked down on whistles too faint to see (C). Illustrative only: this background is a scrambled DCLDE recording, not one of the encounter-191 recordings used in training.</sub></td>
<td valign="top"><sub><b>On a real recording.</b> 2.5 s of a melon-headed whale recording from DCLDE 2011, 5–24 kHz variant: the spectrogram (A), the input relative to the local noise floor (B), the network's confidence that each point lies on a whistle (C), and the tracked whistles (orange) over the experts' labels (blue) (D).</sub></td>
</tr>
</table>

A 5–24 kHz variant was scored on real recordings labelled by experts: the 12 DCLDE 2011 test recordings of Li *et al.* (2023), from four other toothed whale species, with their scoring protocol ([`mod_detector_5_24/`](mod_detector_5_24/README.md)). Silbido, an established whistle extractor, was run on the same recordings and scored the same way:

| DCLDE 2011, species average | Precision | Recall | F1 |
|---|---:|---:|---:|
| RidgeNet 5–24 kHz (this work; never trained on these data) | 56.3 % | 86.9 % | 67.1 % |
| Silbido (graph search, same recordings and scoring) | 76.4 % | 72.9 % | 74.6 % |
| Li *et al.* 2023, best system (5–50 kHz, their setup) | 88.8 % | 85.8 % | 87.2 % |

RidgeNet finds more of the whistles than Silbido but makes many more false detections. The last row uses another band and setup, so it is context, not a head-to-head comparison. The full benchmark, and how the six detector versions were compared on synthetic whistles, are in the [detector study guide](docs/whistle_detector_guide.md) (section 9) and the [technical reference](docs/TECHNICAL_REFERENCE.md#s5-detector-experiments).

## Getting started

**Requirements.** You need Python 3.11 or newer. A GPU is optional for the message system and the web demo. For a GPU, install `torch` and `torchvision` from the PyTorch index for your CUDA version first.

```bash
git clone https://github.com/anonymus-k-dot/cetacean_whistle_reproduction.git
cd cetacean_whistle_reproduction
pip install -r requirements.txt -r whistlecode/requirements.txt -c constraints.txt

python -m pytest whistlecode/tests   # message-system tests (no dataset needed)
python -m pytest                     # whistle-model tests
```

**What runs from a clone.** The code, configurations, detector checkpoints, both VAE checkpoints (`final.pt`) and all evaluation records and figures are in git. The large files are not:

| What | From a clone? | What else it needs |
|---|---|---|
| Both test suites | Yes | Nothing (the tests use small synthetic fixtures) |
| Evaluation records and figures | Yes | Nothing (they are in git) |
| Sending and receiving messages (`send`, `receive`, the page's Encode and Decode) | No | The model's `gmm.npz` and the codebook built from it; the simulated sea also needs the encounter 214 and 276 audio (about 45 GB) |
| Recreating the whistles of a recording (`infer`, the web demo's Try it) | Yes | Nothing |
| Generating new whistles of a type, whistle families | No | The model's `gmm.npz`: about 100 MB per model, not in git |
| Rebuilding the dataset, retraining, refitting the mixture | No | Raw audio: about 68 GB for encounter 191, about 270 GB for all eight |

**Run the web page** (the illustrated introduction, then Encode, Decode and Try it):

```bash
python whistlecode/whistlecode.py serve       # http://127.0.0.1:8000
```

To put it on the internet from your own computer, follow [`deploy/README.md`](deploy/README.md) (Docker + Tailscale Funnel).

**From the command line** (`--help` lists every option):

```bash
python whistlecode/whistlecode.py send --help      # text -> WAV of whistles
python whistlecode/whistlecode.py channel --help   # play a WAV into real ocean noise
python whistlecode/whistlecode.py receive --help   # recording -> text
python whistle.py infer recording.wav              # a recording's whistles, the model's recreations, their sound
python whistle.py generate --n 8                   # new whistles from the model (needs gmm.npz)
```

Every other command (preprocessing, detector training, VAE training and evaluation) is in the [technical reference](docs/TECHNICAL_REFERENCE.md#commands).

**Raw audio** (about 190 MB per 60 s file) comes from NOAA's DCLDE 2022 release, ship 1705, at `gs://noaa-passive-bioacoustic/dclde/2022/dclde_2022_1705/audio/`. [`metadata/whale_encounters_1705.csv`](metadata/whale_encounters_1705.csv) gives each encounter's first and last file. Place each encounter in `encounter_<id>_audio/` at the project root. Every file is checked against the SHA-256 manifest in [`metadata/manifest_all.csv`](metadata/manifest_all.csv), and files that are not in it are refused.

## Repository layout

```
├── whistlecode/            the message system: sender, channel, receiver, tests, experiments, results
├── whistle.py              command line of the whistle model
├── src/whistlepipe/        the whistle model: preprocessing, detector, VAE-GMM, inference, web API
├── configs/                settings of the whistle model (TOML)
├── models/                 the trained detector and whistle model, with evaluation records and figures
├── post_training/          checks after training; comparison records against the paper
├── web/                    the project web page: illustrated introduction, Encode, Decode, Try it
├── deploy/                 self-hosting with Docker + Tailscale Funnel
├── mod_detector_5_24/      the 5–24 kHz detector variant for the DCLDE 2011 benchmark
├── results/                the detector's benchmark records (DCLDE 2011, recordings without whistles)
├── resources/              Park et al.'s paper and the preprocessing / training specifications
├── metadata/               encounter tables and the SHA-256 manifest of every raw file
├── colab/                  notebook for the training run on Google Colab
├── cluster/                course lab: running the demo on the college's teaching cluster
├── tests/                  whistle-model tests
├── docs/                   technical reference, architecture, detector study guide, course material
├── project/                how the project is run (for contributors)
└── tools/repo.py           one command for every check
```

## Research integrity

**Pass marks before results.** The message system's pass marks and test protocol were frozen in [`PLAN.md`](whistlecode/PLAN.md) before the runs they govern, and every verdict is reported as measured. The claims that may be made today, and the evidence for each, are listed in [`THREAT_MODEL.md`](whistlecode/THREAT_MODEL.md).

**What comes from Park *et al.* and what does not.** Preprocessing stages S1–S4 and S7–S9, the VAE-GMM architecture and its evaluation protocol follow the paper. The paper's S5 detector (its ref. [31]) and S6 tracker (refs. [32], [33]) are described only in the authors' own two-page Korean conference papers (KICS Winter Conference 2024; KIMST Annual Conference 2024), which were not obtained. S5 and S6 here are new designs that meet the functional requirements in [spec](resources/PREPROCESSING_SPECIFICATION.md) §11, and they are not claimed to be equivalent to the originals. The message system, its threat model and its tests are this project's own.

**Related work used.** P. Li *et al.*, "Learning deep models from synthetic data for extracting dolphin whistle contours", arXiv:2005.08894 (2020), is the paper's ref. [30], not its detector. It was used only as methodological inspiration (injecting known shapes into whistle-free backgrounds; per-node confidence maps), and none of its numbers were adopted. The DCLDE 2011 benchmark above follows Li *et al.*, *J. Acoust. Soc. Am.* (2023), [doi:10.1121/10.0020274](https://doi.org/10.1121/10.0020274). The biomimetic-communication work the message system is compared with is reviewed in [`RELATED_WORK.md`](whistlecode/RELATED_WORK.md).

**Where the whistle model departs from the paper:**

| Topic | Paper | Here |
|---|---|---|
| Data | 2,486 files from DCLDE 2022 (selection not stated) | 1,415 files from the same collection (ship 1705, 8 encounters); model trained on encounter 191 (363 files, 63,490 images) |
| Detector and tracker | Refs. [31]–[33] | RidgeNet + tracker (new designs, see above) |
| Batch and learning rate | 7 × 128 = 896 | 5,772 on one GPU, with learning rates scaled linearly (lr × B / 896) |
| Mixture size | K = 10,000 | K = 3,000 |

**Every number has a record.** Each run records the hashes of its inputs, its configuration and its git commit, and the code refuses to overwrite an earlier run, dataset or mixture fit. Every value in the configuration files is tagged either as paper evidence or as a decision made here ([evidence tags](docs/TECHNICAL_REFERENCE.md#evidence-tags)), and the paper's own values are locked. [`project/TRACEABILITY.md`](project/TRACEABILITY.md) maps each reported number to the record that holds it.

## Known limitations

- **Simulation only.** No message has yet been decoded after playing through a real speaker. One informal try in air, from a phone speaker to a laptop microphone, failed: the sound was far louder than anything the detector learned on, and a room's echo draws each whistle out. The receiver now handles both in simulation. Echoes at sea still cost messages, and a projector's own distortion has never been tested.
- **The whistle shapes do not yet pass as real.** A trained classifier tells coded whistles from real ones (AUC 0.944, against 0.696 between real whistles from two encounters), and the timing gives the stream away inside sea noise (0.684).
- **Held-out delivery misses its mark.** 84.5 % exact at 10 dB in the held-out sea noise, against 95 %. The drift correction added afterwards has been measured on development noise only.
- **Slow, and not secret.** About 1.2 bit/s. The key scrambles the message but is not encryption, and there is no protection against replayed or forged messages ([`THREAT_MODEL.md`](whistlecode/THREAT_MODEL.md)).
- **The whistle model is below the paper's reconstruction quality.** Only SSIM matches in Table 1, and Table 3 values trail the paper's even though its structure matches. Epoch 150 does better on Table 1 but still matches only SSIM, and it has not been used for messages.
- **No real-data detector accuracy is known for the 2017 recordings.** No labelled 2017 data exists. The detector is nearly blind below about 5 dB local SNR and can swap identities in very dense crossings. On the labelled DCLDE 2011 recordings, the 5–24 kHz variant's precision is 56.3 %, against Silbido's 76.4 %.
- **Reduced scope.** The whistle model is trained on one encounter, with a smaller mixture than the paper's and one hydrophone channel (channel 0, chosen arbitrarily). Fig. 11, Table 2 and one row of Table 4 were computed for epoch 150 only, at K = 3,000; Table 5 was not computed.
- **Not peer reviewed.** This is a course project, and nothing in it has been published after peer review.

The full, observed list for the whistle model is in the [technical reference](docs/TECHNICAL_REFERENCE.md#known-limitations).

## Documentation

| Document | Contents |
|---|---|
| [`whistlecode/THREAT_MODEL.md`](whistlecode/THREAT_MODEL.md) | Whom the system is meant to fool, what it protects, and what may be claimed |
| [`whistlecode/RELATED_WORK.md`](whistlecode/RELATED_WORK.md) | Published biomimetic communication schemes, and what appears new here |
| [`whistlecode/paper/RESULTS.md`](whistlecode/paper/RESULTS.md) | The message system's test results: verdicts, tables, figures |
| [`whistlecode/paper/TEST_PROTOCOL.md`](whistlecode/paper/TEST_PROTOCOL.md) | How those tests were run |
| [`whistlecode/PLAN.md`](whistlecode/PLAN.md) | The message system's working notebook: design, every experiment, the frozen pass marks |
| [`docs/whistle_detector_guide.md`](docs/whistle_detector_guide.md) | The whistle detector explained step by step, with worked examples |
| [`docs/TECHNICAL_REFERENCE.md`](docs/TECHNICAL_REFERENCE.md) | Whistle model: every command, the dataset, detector experiments, training and evaluation records |
| [`resources/PREPROCESSING_SPECIFICATION.md`](resources/PREPROCESSING_SPECIFICATION.md) | Whistle model: paper evidence for every preprocessing stage, with a parameter table |
| [`resources/TRAINING_SPECIFICATION.md`](resources/TRAINING_SPECIFICATION.md) | Whistle model: discrepancy report, corrected training specification, decisions, deviations, gates |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | How the components, modules, web server and deployment fit together |
| [`web/README.md`](web/README.md) | Running the project page; Encode, Decode and Record; serving two computers |
| [`deploy/README.md`](deploy/README.md) | Self-hosting with Docker and Tailscale Funnel |
| [`mod_detector_5_24/README.md`](mod_detector_5_24/README.md) | The 5–24 kHz detector variant and the DCLDE 2011 benchmark |
| [`CHANGELOG.md`](CHANGELOG.md) | Changes per release |

Working on the code: [`project/README.md`](project/README.md) explains how the project is run, and [`docs/INDEX.md`](docs/INDEX.md) lists every document.

## About this project

This is a student project, built in 2026 for an eight-week acoustics project course, and it has one maintainer ([`anonymus-k-dot`](https://github.com/anonymus-k-dot)). It won the course's project expo on 28 November 2026. Much of the code and documentation was written with Claude Code, an AI coding assistant, at the maintainer's direction; the decisions, approvals and commits are the maintainer's. Every number reported for this project comes from a recorded run, and [`project/TRACEABILITY.md`](project/TRACEABILITY.md) says which.

## Citation

To cite this project, use GitHub's "Cite this repository" button, which reads [`CITATION.cff`](CITATION.cff), or this entry:

```bibtex
@software{falsetto2026,
  author  = {{Shaik Mohammed Navab Alisha}},
  title   = {Falsetto: short text messages hidden in synthetic false killer whale whistles},
  year    = {2026},
  version = {1.0.0},
  url     = {https://github.com/anonymus-k-dot/cetacean_whistle_reproduction}
}
```

## Licence and acknowledgements

- **Code.** [Apache License 2.0](LICENSE), with a [`NOTICE`](NOTICE) that lists what it does not cover. Licences of everything third-party: [`project/LICENSING.md`](project/LICENSING.md). Security policy: [`.github/SECURITY.md`](.github/SECURITY.md).
- **Paper.** The copy of Park *et al.* in `resources/` is licensed CC BY-NC-ND 4.0, as stated on its first page.
- **Data.** The recordings are NOAA's DCLDE 2022 release (HICEAS 2017, R/V *Lasker*). They are public, are not redistributed here, and should be credited to NOAA when used.
- **Web assets.** Fonts and media are credited in [`web/CREDITS.md`](web/CREDITS.md).
