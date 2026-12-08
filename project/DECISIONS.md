# Decision records

Project-level choices: what was decided, why, what else was considered, and what follows from it. Index of all systems: [README.md](README.md).

**Two levels of decision**

- **Here:** choices that later work depends on (scope, models, data splits, protocols, tools, layout). One entry each, numbered D-001 upwards, never renumbered.
- **Inline `[DECISION]` tags:** the many parameter-level choices where the paper is silent. They stay next to the value they decide, in the TOML files and specifications ([tag index](#inline-decision-tags)).

**Rules:** a decision is never edited away. A changed mind gets a new entry that says "Supersedes D-0NN", and the old entry gets "Superseded by D-0NN". Dropped work is also listed in `WORKLOG.md` "Decided not to do".

## Index

| ID | Date | Decision | Status |
|---|---|---|---|
| [D-001](#d-001) | 2026-10-08 | Reproduce stage by stage, with evidence tags and locked paper values | in force |
| [D-002](#d-002) | 2026-10-21 | RidgeNet v2c replaces the paper's unavailable detector | in force |
| [D-003](#d-003) | 2026-10-08 | Use hydrophone channel 0 only | in force |
| [D-004](#d-004) | 2026-11-03 | Batch 5,772 on one GPU, learning rates scaled linearly | in force |
| [D-005](#d-005) | 2026-11-02 | Train on encounter 191 only, 150 epochs, K = 3,000 | in force |
| [D-006](#d-006) | 2026-11-09 | Fig. 11 and Tables 2, 4, 5 are not computed | in force for Tables 4, 5; superseded for Delphi at K = 3,000 by D-029 (Fig. 11) and D-030 (Table 2), and for Table 4's supplementary row by D-031 |
| [D-007](#d-007) | 2026-11-20 | Epoch 101 (Nyx) stays the final model; epoch 150 (Delphi) is a second model | in force |
| [D-008](#d-008) | 2026-10-28 | Gate G4 accepted without a longer run | in force |
| [D-009](#d-009) | 2026-11-21 | Data splits: 191 trains, 214 develops, 276 tests | in force |
| [D-010](#d-010) | 2026-11-20 | Pass marks are frozen before the runs; failures are reported as measured | in force |
| [D-011](#d-011) | 2026-11-19 | VAE shapes are Falsetto's final voice | in force |
| [D-012](#d-012) | 2026-11-21 | Doppler and clock-drift correction adopted | in force |
| [D-013](#d-013) | 2026-11-21 | Present the project as covert biomimetic communication | in force (owner, 2026-11-23); mentor still to be told (YOU-1) |
| [D-014](#d-014) | 2026-11-20 | Self-host the page with Docker and Tailscale Funnel | in force |
| [D-015](#d-015) | 2026-10-23 | The page is desktop-only | in force |
| [D-016](#d-016) | 2026-11-21 | Lint with ruff; no auto-formatter | in force |
| [D-017](#d-017) | 2026-11-21 | Engineering systems as plain files in the repository | in force |
| [D-018](#d-018) | 2026-11-21 | Top-level folders stay where they are; only `docs/` is reorganised | in force |
| [D-019](#d-019) | 2026-11-21 | One release version for the repository: 0.9.0 now, 1.0.0 at the freeze | in force |
| [D-020](#d-020) | 2026-11-21 | What from `docs/` goes into git | in force |
| [D-021](#d-021) | 2026-11-21 | The cluster kit goes into git | in force |
| [D-022](#d-022) | 2026-11-22 | The code is licensed under Apache 2.0 | in force |
| [D-023](#d-023) | 2026-11-23 | How the public README presents the project: unofficial, a course project, written with an AI assistant | in force; the reproduction framing replaced by D-024 |
| [D-024](#d-024) | 2026-11-23 | The project is the message system, under the temporary name Falsetto | in force; the name made final by D-041, and the code and documents renamed by D-042 |
| [D-025](#d-025) | 2026-11-26 | The page is retold as Falsetto: a real-data 3D film in WebGL, then Encode and Decode; Try it gets its own page | in force; done and merged into `main` 2026-11-26 (`f5b794e`), in v1.0.0 |
| [D-026](#d-026) | 2026-11-26 | The film's 3D scene is redrawn: deep-water light, glow, lit surfaces and ribbons; still hand-written WebGL 2, full quality on the RTX 5060 | look superseded by D-027 the same day; the redraw itself (WEB-6) stays |
| [D-027](#d-027) | 2026-11-26 | The redrawn scene keeps the page's own blue water and is drawn in fine lines: minimal, no glow | in force; merged into `main` 2026-11-27 (`9f91c3b`), in v1.0.0 |
| [D-028](#d-028) | 2026-11-26 | Try it, with its model selector (Nyx, Delphi), is back on the page as section 08, after Decode; `model.html` leads there | in force; merged into `main` 2026-11-27 (`9f91c3b`), in v1.0.0 |
| [D-029](#d-029) | 2026-11-27 | Fig. 11's clustering scores are computed for Delphi (epoch 150) at K = 3,000 only; no fits at other K | in force |
| [D-030](#d-030) | 2026-11-27 | Table 2 is computed for Delphi (epoch 150) at K = 3,000 only; the Inception-V3 and VGG-16 weights are downloaded | in force |
| [D-042](#d-042) | 2026-12-08 | WhistleCode is renamed Falsetto everywhere: folder, command, code, page, documents and history; the key domain string stays | in force |
| [D-041](#d-041) | 2026-12-08 | Falsetto is the project's final name; the GitHub repository becomes `falsetto`, the local folder keeps its name | in force; its "not renamed" list narrowed by D-042 |
| [D-040](#d-040) | 2026-12-07 | A detector variant that is not part of this project is removed with every mention of it, history included; RidgeNet v2c is the project's only detector | in force |
| [D-039](#d-039) | 2026-12-07 | The README is written for visitors: no status table, roadmap, tracker codes or contributor setup | in force |
| [D-038](#d-038) | 2026-12-05 | Loud recordings are levelled to 30 dB instead of 40, so a room's echo sinks under the added noise | in force |
| [D-037](#d-037) | 2026-12-03 | The receiver reads a recording far louder than the sea once more with faint noise added (`[receiver] level_loud`); the overtone and echo-tail options are not adopted | in force; its level changed to 30 dB by D-038 |
| [D-036](#d-036) | 2026-12-03 | Delivery over a real acoustic link comes first: play, record, decode, without sharing the file; covertness work waits | in force |
| [D-035](#d-035) | 2026-12-03 | Pitch jitter (5 Hz) is not adopted: it fails the frozen sender rule, although it helps on the fair development test | in force |
| [D-034](#d-034) | 2026-12-02 | After WC-R9, the way whistles are played (WC-R15) is improved before the codebook (WC-R10) | in force |
| [D-033](#d-033) | 2026-12-02 | The code freeze ends; best results and proof against rebuilt rivals come before any paper; a stronger detector is added to development | in force |
| [D-032](#d-032) | 2026-11-27 | Real frequency wobble is adopted in the sender (WC-R3); the epoch-150 voice is not | in force |
| [D-031](#d-031) | 2026-11-27 | Table 4's supplementary row (the β = 1e-4 VAE sampled from N(0, I)) is computed for Delphi (epoch 150) | in force |

## Whistle model

### D-001

**Reproduce stage by stage, with evidence tags and locked paper values.** Every value is tagged as paper evidence (`[EXPLICIT]`, `[IMPLIED]`, `[UNSPECIFIED]`) or a choice made here (`[DECISION]`, `[REPLACEMENT]`). The paper's values sit in locked `[paper]` sections that the code refuses to change. *Why:* a reproduction is only useful if every difference from the paper can be seen. *Alternatives:* adapt an existing implementation (none was available). *Consequence:* every deviation is listed in the specifications and in each run's `train_info.json`.

### D-002

**RidgeNet v2c replaces the paper's S5 detector.** The paper's detector (its reference [31]) and tracker are unavailable. RidgeNet, a new 14,209-weight network trained only on synthetic whistles, meets the functional requirements of spec §11. Versions v1 and v2a-v2e were compared on synthetic data (EXP-001), and v2c was adopted. *Consequence:* it is a replacement, not claimed to be equivalent; its accuracy on real data is unknown (DET-3).

### D-003

**Use hydrophone channel 0 only.** The recordings have six channels and the paper does not say which it used. Channel 0 was chosen arbitrarily. *Consequence:* listed as a limitation in the README.

### D-004

**Batch 5,772 on one GPU, with learning rates scaled linearly** (lr × B / 896), instead of the paper's 7 × 128 = 896. *Why:* one Colab A100 80 GB, and a time budget. *Alternative:* the paper's batch of 896, kept as the fallback run. *Consequence:* the main run has no gate of its own at this batch size; it was watched through its loss curves and sample grids.

### D-005

**Train on encounter 191 only, for 150 epochs, with K = 3,000** (the paper: more data, K = 10,000). *Why:* the course timeline and Colab budget; the first all-data run was stopped at epoch 7 (EXP-004). *Consequence:* reduced scope, listed in the README limitations. Falsetto also keeps K = 3,000 (`falsetto/PLAN.md` 3.1).

### D-006

**Fig. 11 and Tables 2, 4 and 5 are not computed.** They need GMM fits at other K and the Inception-V3 and VGG-16 weights, whose download the owner declined. *Decided by:* the owner, 2026-11-09.

*Superseded in part by [D-029](#d-029)* (Fig. 11's scores at K = 3,000, for Delphi only) *and [D-030](#d-030)* (Table 2 at K = 3,000, for Delphi only).

### D-007

**Epoch 101 (Nyx) stays the final model** for the paper results and Falsetto campaign v1. The resumed run's epoch 150 (Delphi) lives in its own folder with its own GMM and is Try it's model 2. *Why:* every result so far was made with epoch 101; replacing it would invalidate them. *Consequence:* the main run folder must not be refreshed to epoch 150 without repointing model 1. Delphi's paper evaluation is optional (REP-1), and its use as Falsetto's voice is tested in WC-R3.

### D-008

**Gate G4 accepted without a longer run.** The overfit test reached 0.416 against a mark of ≤ 0.3 in 3,000 steps, with a steady fall that extrapolated to the mark at about 3,300-3,500 steps (not measured). *Decided by:* the owner, 2026-10-28. Records: `models/vaegmm/_gates/G4_*`.

### D-029

**Fig. 11's clustering scores are computed for Delphi (epoch 150) at K = 3,000 only.** Supersedes D-006 for that one point; Fig. 11's other K values and Tables 2, 4 and 5 stay not computed, no mixtures are fitted at other K, and Nyx gets no Fig. 11. *Decided by:* the owner, 2026-11-27: they want the epoch-150 tests only, and at K = 3,000 only. Fits at the paper's other six K were started and stopped at the owner's request (EXP-026). *Why:* the silhouette, Davies-Bouldin and Calinski-Harabasz scores at K = 3,000 need only Delphi's existing mixture. *Consequence:* Fig. 11 is one point, not a curve, so no figure is drawn; the scores are in `eval/fig11_clustering.json` and the comparison CSV.

### D-030

**Table 2 is computed for Delphi (epoch 150) at K = 3,000 only, and the feature-network weights are downloaded.** Supersedes D-006 for that one row; Table 2's other K and β rows and Tables 4 and 5 stay not computed (they need more fits or trainings), and Nyx gets no Table 2. *Decided by:* the owner, 2026-11-27: they asked for Table 2 at K = 3,000 on epoch 150 and approved the download of `inception_v3_google-0cc3c7bd.pth` (108.9 MB) and `vgg16-397923af.pth` (553.4 MB) from download.pytorch.org. *Why:* this row needs only Delphi's existing mixture and the two weight files. *Consequence:* the weights live in `models/eval_weights/` (gitignored, in the checksum registry); `fetch-eval-weights` now checks each file's SHA-256 against the prefix in its name. The paper's Table 2 has no K = 3,000 row (it has K = 1k, 5k, 10k, 15k), so the result is set beside those rows; K = 3,000 on our 63,490 images is closest to the paper's K = 10,000 in images per component (21.2 against 22.9).

### D-031

**Table 4's supplementary row, the β = 1e-4 VAE sampled from N(0, I), is computed for Delphi (epoch 150).** Supersedes D-006 for that one row. Table 4's rows 1-3 and Table 5 stay not computed (they need trainings); row 4 is the main model at K = 10,000, and at K = 3,000 it is Table 2's result (EXP-027). *Decided by:* the owner, 2026-11-27: they chose this row as the next test. *Why:* it needs no training and no fit, only Delphi's decoder, so it shows on our own model what the mixture adds over plain prior sampling. The paper's row 1 is a different model (a standard VAE, β = 1, no critic; training spec §1 item 4), so the result is set beside it, not matched to it. The spec planned this supplement on the row-3 VAE (no critic), which was never trained; Delphi has the critic, so the row is the main VAE without its mixture. *Consequence:* `.../E191_epoch150/eval/gen_prior.json`, with Table 2's generation seed, so the two rows differ only in where the latents come from.

## Falsetto

### D-009

**Data splits are fixed:** encounter 191 trains the model and supplies the rhythm bank; encounter 214 is for Falsetto development; encounter 276 is the test set, used only by the frozen campaigns. Encounter 308 is an optional fresh test (YOU-4). Campaign v2's message seed (20261205) is used by no development run. Source: `falsetto/PLAN.md` 8.7. *Why:* nothing may be tuned on the data that judges it.

### D-010

**Pass marks are frozen before the runs, and a failure is reported as measured.** Campaign v1's marks were fixed in PLAN.md 8.6, campaign v2's in 8.7 (2026-11-21), before any work they judge. A failed mark is never rewritten as a pass. *Consequence:* campaign v1's two failures (final run 84.5 %, shape AUC 0.944) stand in every document.

### D-011

**The VAE's own shapes are Falsetto's final voice.** Real recorded shapes were tried as the sender's voice (EXP-016) and rejected. The sender keeps real recorded voices, rhythm and clicks around the VAE shapes.

### D-012

**Doppler and clock-drift correction is adopted in the receiver** (WC-R2). On encounter 214 only, it raised Doppler results from 0-50 to 49-50 of 50 at every speed from -3 to +3 m/s, and met the receiver adoption rule of PLAN.md 8.7 (EXP-020). It can be switched off (`drift_correction = false`), which gives exactly campaign v1's receiver.

### D-013

**Present the project as covert biomimetic communication**, with the reproduction as its foundation. *Why:* Falsetto is the project's own contribution. *Status:* needs the mentor's and team's agreement (YOU-1); the documents are reframed in WC-R7. *Update 2026-11-23:* decided by the owner ([D-024](#d-024)); the documents are reframed, the page's story is still to do (WC-R7).

### D-032

**Real frequency wobble is adopted in the sender; the epoch-150 voice is not** (WC-R3). Each drawn data shape gets the contour-minus-cubic-fit of a real encounter-191 whistle of similar length, stretched to its length, before the sender's self-check (`[realism] wobble_scale = 1.0`; `build-wobble`). On encounter 214 only, it lowered the shape AUC from 0.914 to 0.872 and kept 49 of 50 messages at 10 dB (50 before; no wrong text), which meets the sender adoption rule of PLAN.md 8.7 (EXP-021). *Alternatives:* scales 0.6 (0.888, short of the rule) and 1.4 (0.880); the epoch-150 voice (0.920, and its codebook failed verification); tau 0 (0.979). *Why encounter 191:* it trained the VAE and is never noise or the real side of a covertness test, so no encounter-214 or 276 material reaches the coded side. *Consequence:* the receiver and the message format are unchanged; `wobble_scale = 0` gives exactly campaign v1's sender. The epoch-150 codebook is kept in its own folder and not used. *Update 2026-12-02 (WC-R9):* that sentence holds for the wobble; the realism library's recorded voices come from encounters 191 and 214 (3,001 of 3,383 voices are from 191) and the bank's cover contours include 214, so 214 material reaches the coded side that way. Rebuilding with voices from 191 only gives the same score (0.890 against 0.892, encounter 214, E7's conditions; EXP-030).

### D-033

**The code freeze ends, and the aim is the best the system can reach, proved against rebuilt rivals, before any paper** (WC-R9 to WC-R14). *Decided by:* the owner, 2026-12-02: "i want the good, best results possible. i dont want to write the paper just yet, i want to prove that this messaging system could be the best", and "Yes, start" to ending the freeze and starting with the stronger covertness test. *The claim aimed at* (proposed by Claude, not yet confirmed): among the published systems we rebuild and test side by side, Falsetto is the hardest to detect at the same message reliability. Speed is not the claim: about 1.2 bit/s against 20-300. *The stronger detector* `[DECISION]`: a neural network on the spectrogram, added to development beside E7's classifier and reported only; E7's definition, mark (0.75) and the adoption rules of PLAN.md 8.7 are unchanged, because they were frozen before this work. *Why first:* a sender tuned against a weak detector looks better than it is. *Consequence:* the later steps (many-shape codebook, soft receiver, echoes and rhythm, rivals, water test, campaign v2) follow in that order; encounter 276 and seed 20261205 stay untouched until campaign v2. *Alternative:* write the paper now on campaign v1's and R2's results.

### D-034

**After WC-R9, the way whistles are played is improved before the codebook** (EXP-030). *Why:* perfect 214 shapes played by the sender score 0.883 with the whistle-only network, against 0.707 for real whistles of another encounter, and the current sender 0.905: most of the detectable difference is in the playing (too smooth in amplitude and frequency), at most 0.04 in the codebook. *Alternative:* the many-shape codebook first, whose shape-feature gain is larger (0.862 to 0.777-0.739) but which cannot lower a detector that reads the playing. *Consequence:* new to-do WC-R15 before WC-R10; its target and test are stated in `falsetto/PLAN.md` ("Limits of the covertness score"). The E7 mark (0.75) and its definition stay as frozen. *Update, same day:* EXP-030 does not separate our synthesis from the missing sea channel (echoes) or from contours tracked twice, so WC-R15 starts by separating these.

### D-035

**Pitch jitter is not adopted in the sender** (WC-R15, EXP-034, EXP-035). Jitter of 5 Hz per frame, chosen by the rule set beforehand, lowered the fair development test (through the sea, against quiet real whistles, whistle-only network) from 0.754 to 0.716, but on the deployed sender E7's AUC moved only from 0.872 to 0.870, where the sender rule of PLAN.md 8.7 needs 0.842 or less (49 of 50 messages kept). *Why the rule decides:* it was frozen before the second round, and changing it after a failure would move a goalpost (D-010). *Consequence:* `[realism] jitter_hz` stays 0 and `data_voices` "steady"; the options stay in the code, off, to be tried again with the many-shape codebook (WC-R10), which aims at the clues the rule's test reads first (duration, span).

### D-036

**Delivery over a real acoustic link comes before covertness** (WC-R16, WC-R5). *Decided by:* the owner, 2026-12-03: "before we make the whistles look real, first we have to make the recording and then decoding work flawlessly ... i wont be sharing the audio file, i will only play the audio and the reciever will record and then decode". *What:* the proof that the system works is a message played through a speaker, recorded by a microphone and decoded exactly; the file itself is never shared. Next are the receiver and sender work that makes this reliable (WC-R16), then the in-air test with its frozen mark A (at least 18 of 20 messages exact at 2 m, no wrong text; WC-R5). Covertness work (WC-R15's remaining steps, WC-R10) waits. *Why:* a message system that only works on a file proves nothing about sending messages, and a loudspeaker in air is not covert anyway. *Consequence:* D-034's order applies once delivery is shown; the frozen pass marks are unchanged.

### D-037

**A recording far louder than the sea is read once more with faint noise added** (WC-R16; EXP-036 to EXP-038). The owner's in-air recording (phone speaker to laptop microphone) failed because its whistles sat about 56 dB over the room's noise; the detector, trained on whistles up to about 25 dB, misses some of them and starts others about 85 ms late, which moved the frame start 86 ms. White noise added so they sit 40 dB over it brings every test message back (0 of 10 to 10 of 10 at 60 and 70 dB). *What:* `Receiver.listen` reads a recording as it is; only if that fails and the recording is louder than `[receiver] level_snr_db` (40 dB, as `silence_floor_snr_db`) does it read it once more with the noise added (`channel.level_loud`, fixed seed). The page's Decode and the `receive` command use it. *Why a second reading:* adding noise to every loud recording would also reach sea recordings with a loud sound of their own (three in the 214 sweep), where it could cost a message that decodes. *Rule:* the receiver rule of PLAN.md 8.7 is met (EXP-038). *Not adopted:* `drop_overtones` and `drop_echo_tails`, which a simulated speaker and room calibrated to the recording showed no need for (EXP-036: 50 of 50 without them); they stay in the code, off. *Consequence:* the live page reads in-air recordings only after its server is restarted (YOU-18).

### D-038

**Loud recordings are levelled to 30 dB instead of 40** (WC-R16; EXP-039 to EXP-041). *What:* `[receiver] level_snr_db = 30`. A recording that does not decode as it is, and is louder than 30 dB, is read once more with white noise added so its loud whistles sit 30 dB over it. Everything else in D-037 stands. *Why:* the in-air test kit's dry run decoded 7 of 12 recordings through a simulated speaker and room matched to the 3 Dec recording (EXP-039). The room's echo, not the speaker, was the cause (EXP-040): it makes each whistle's track run on past its end, so whistles read as doubtful even at the right frame start. Levelled to 40 dB the echo still sits over the noise; at 30 dB it does not. *Evidence:* the room at 40-62 dB went from 28-29 to 41 of 41 messages, and the dry run from 7 to 12 of 12 (EXP-040). The receiver rule of PLAN.md 8.7 is met (EXP-041): on the remade encounter-214 sweep at 5-20 dB, the same messages decode as before (5, 48, 49 and 49 of 50), with no wrong text, no wrong-key message, and no message found in the same noise without one. *Alternatives:* 25 dB, which also decoded 41 of 41 but adds more noise than needed; the overtone and echo-tail options, which did not help (EXP-040). *Consequence:* the page reads the change only after a restart (YOU-18). A room more echoing than the simulated one (reverberation time 0.4 s) may still need a lower level; the real rehearsal (YOU-19) will show.

## Page and deployment

### D-014

**Self-host the page with Docker and Tailscale Funnel.** Free, a fixed https address (which the microphone needs), and the laptop's GPU. *Alternative:* a paid cloud host. *Consequence:* the page is up only while the laptop is on (see `project/RELEASES.md`).

### D-015

**The page is designed for desktop browsers only.** Phone layouts are not built or audited.

### D-025

**The page is retold as Falsetto, following [`project/plans/page-retelling.md`](plans/page-retelling.md)** (WEB-5). *Decided by:* the owner, who approved the plan on 2026-11-26. *What:*
- The film's research beats become Listen → Learn → Speak → Hide → Hear (WC-R7). They are one 3D scene drawn with WebGL 2 and no library, built only from real records that a new `export-film` command writes to `web/film/`, which is tracked in git. Learn shows all 63,490 whistles.
- Encode and Decode follow the film directly. Try it moves to its own page, `web/model.html`, which keeps the model selector.
- The header reads "Falsetto", and the footer states the limits (simulation only; the coded shapes can still be told from real ones).
- The demonstration decode uses encounter-214 noise, with a seed chosen by a rule fixed in advance. The film claims no success rate.
- The current footage stays as atmosphere; no computer-made whales and no pre-rendered video.

*Why:* the page told the whistle model's story, with the message system at the bottom (D-024). *Alternatives:*
- Only rename and reorder (the small version): the identity is fixed, but the story is not.
- Keep the 2D canvas: the cloud would be capped at about 1,500 points.
- Three.js: a dependency the scene does not need.

*Consequence:*
- WEB-2 is covered by WEB-5.
- Work starts after the v1.0.0 freeze and ships as v1.1.0.
- The data-whistle share (WC-R7) must be settled first.
- The plan's other `[DECISION]` tags stay inline in `project/plans/page-retelling.md`.

*Update 2026-11-26:* at the owner's request, the work started before the freeze, on the branch `web-retelling`. `main` stays ready to freeze as v1.0.0, and the branch merges after it. The prerequisite is met: the data-whistle share is reconciled (WC-R7).

*Update 2026-11-26 (P6):* the owner approved deploying the retold page before its release. It is live from the branch `web-retelling` (`e983ad4`), untagged and still numbered 0.10.0, because v1.1.0 can only follow the v1.0.0 freeze release. This is an exception to "deploy tagged releases" (`project/RELEASES.md`, What is live). After the freeze, the branch merges into `main` and is released as v1.1.0, and that tag is deployed.

*Superseded in part by [D-028](#d-028) (2026-11-26):* Try it is back on the film's page, after Decode, instead of on `model.html`.

*Update 2026-11-26 (merge):* the owner merged `web-retelling` into `main` before the freeze (`f5b794e`; the branch is deleted). So the retold page is part of the v1.0.0 freeze release instead of a later v1.1.0, and the live page, which serves the checked-out tree, now runs from `main`. The untagged exception above ends with the v1.0.0 tag.

### D-026

**The film's 3D scene is redrawn, following [`project/plans/film-scene.md`](plans/film-scene.md)** (WEB-6). *Decided by:* the owner, who judged the WEB-5 scene odd and unprofessional and approved the plan on 2026-11-26. *What:*
- The research beats go dark, as in deep water, and only the data glows: a high-range picture with glow, tone mapping, depth of field and fog; solid lit surfaces instead of wireframes; smoothed ribbons instead of one-pixel lines; one spline camera path.
- Still hand-written WebGL 2 with no library.
- Full quality is designed for the owner's NVIDIA RTX 5060; the scene steps down by itself on weaker chips.
- Every shape, time and point still comes from `web/film/`.

*Why:* the owner wanted the 3D to look professional. *Alternatives:*
- Three.js: its stock glow is heavier than the scene can afford on a built-in chip, and the scene's camera, labels and fallbacks would be rewritten.
- Polish the WEB-5 drawing (thicker lines, darker ground): it keeps the wireframes and flat strokes that make it look odd.

*Consequence:*
- A page cannot choose the graphics chip: Chrome on Windows gives WebGL the Radeon 610M whatever the page asks (measured 2026-11-26). The RTX 5060 is set per browser in Windows.
- The work is on the branch `web-scene-v2`; it merges before the v1.0.0 freeze only if its checks pass by 28 Nov, otherwise it ships as v1.1.0.
- The plan's other `[DECISION]` tags stay inline in `project/plans/film-scene.md`.

*Superseded in part by [D-027](#d-027) (2026-11-26):* the look (deep water, glow, tone mapping, lit surfaces, quality steps). The redraw itself, hand-written WebGL 2, the graphics-chip finding and the timing rule stay.

### D-027

**The redrawn scene keeps the page's own blue water and is drawn in fine lines** (WEB-6, [`project/plans/film-scene.md`](plans/film-scene.md)). Supersedes D-026's look. *Decided by:* the owner, who on 2026-11-26 judged the first style frame (dark water, glow, a translucent sheet of light) childish and unprofessional, and asked for the old theme, kept minimal, sophisticated and well planned. *What:*
- The canvas stays transparent over the page's water, as in WEB-5.
- The scene is fine white lines and small dots, with one amber accent (the whistle the film follows; the key in Hear) and coral only for the misread whistle. No glow, bloom, fills, particles or post-processing. Depth is shown by fading into the water.
- Labels in the page's mono with a soft shadow, numbers with units, never over the words.
- Listen is redrawn first as the style frame: a dotted floor of the image's pixel grid, the contour's trace, a hairline per frame and the contour as an amber line along their tops.

*Why:* the owner's judgement of the first style frame. *Alternatives:* keep the dark theme but tone down its glow (rejected with it). *Consequence:*
- `Frame`, the bloom, the drawn water and the quality steps are removed from `web/gl.js`; without post-processing, Listen costs about 0.1 ms per frame even on the Radeon 610M.
- The "loudness" label goes: the training image is the contour resynthesised at constant strength and drawn as an image, so its height is not loudness.

*Update 2026-11-26:* the owner approved the second Listen style frame.

*Update 2026-11-26 (Learn and Speak):* the owner asked that Learn and Speak keep their WEB-5 design and only gain boldness (crisper, stronger points; thicker strokes), not the full redesign planned for them. The canvas also drops multisampling: every line and point smooths its own edge.

*Update 2026-11-27:* the owner chose to leave Hide and Hear as in WEB-5; the camera keeps its WEB-5 moves apart from Listen's opening. WEB-6 is Listen redrawn, Learn and Speak made bolder, and Try it back on the page (D-028).

*Update 2026-11-27 (merge):* the owner committed WEB-6 (`0abb2b3`) and merged it into `main` (`9f91c3b`), so it ships in the v1.0.0 freeze release, and the live page, which serves the checked-out tree, runs it.

### D-028

**Try it is back on the page, as section 08 after Decode** (WEB-6 follow-up). Supersedes D-025's "Try it moves to its own page". *Decided by:* the owner, 2026-11-26: the old whistle models (Nyx and Delphi) belong in the current page too, and of the old page only Try it, with nothing before it changed. *What:*
- The Try it markup of `model.html` (the pre-WEB-5 section, unchanged but for its number) sits in the lab after Decode, with a header link "Try it" after Decode; `lab.js` is loaded by `index.html`.
- After Decode, not between the film and Encode where it was before WEB-5: so nothing before it on the page changes, Encode and Decode keep their numbers (06, 07), and the message system still comes straight after the film (D-024, D-025).
- `model.html` becomes a redirect to `./#try`, so old links and bookmarks still land on Try it, and the Try it markup exists once.
- The footer's link to `model.html` gives way to Try it's image note (0.68 s, ±6 kHz, a pure tone), which was on `model.html`.

*Consequence:* the docs that said Try it is on `model.html` say it is on the page (README, `web/README.md`, `deploy/README.md`, `docs/ARCHITECTURE.md`, `docs/INDEX.md`, `docs/TECHNICAL_REFERENCE.md`, `falsetto.py`'s help).

## Engineering

### D-016

**Lint with ruff; no auto-formatter.** Rules: pyflakes, import and statement checks, and bugbear, with the house style allowed (settings in `pyproject.toml`). *Why:* the code is consistent in its own compact style, and `ruff format` would rewrite 121 files the week before the code freeze. *Alternative:* adopt `ruff format` after the freeze, in one commit of its own.

### D-017

**The engineering systems are plain files in the repository**, checked by `tools/repo.py`, a git hook and GitHub Actions. *Why:* one owner and one engineer need no ticket tracker or dashboards; files are versioned with the code and readable offline. *Alternative:* GitHub Issues and Projects (possible later; the IDs would carry over).

### D-018

**The top-level folders stay where they are; only `docs/` is reorganised.** *Why:* the paths of `encounter_*_audio/`, `preprocessed/`, `models/` and `post_training/` are written into lineage records (`train_info.json`, manifests), the Colab notebooks and the Google Drive copy. Moving them would break records that must not be rewritten. `docs/` had no such references and is now sorted into `course/`, `explainers/` and `private/`. Each folder's purpose is in the README's layout section and in `docs/INDEX.md`.

### D-019

**One release version for the whole repository**, in `pyproject.toml`: 0.9.0 for today's state, 1.0.0 at the code freeze (29 Nov). `whistlepipe.__version__` stays the preprocessing pipeline's own version, because dataset records store it.

### D-020

**What from `docs/` goes into git** (OPS-1, OPS-2). In git: the week 1 and 2 notes, the training-plan PDF and the review slides, in `docs/course/`. Never in git, kept in `docs/private/`: the unpublished detector paper draft (the repository is public, and publishing a draft could hurt its review) and the Elsevier paper (copyright).

### D-021

**The cluster kit (`cluster/`) goes into git** (WEB-3): two bundle scripts and the node scripts for running the demo on the college cluster. It holds no secrets (checked by the secret scan); its build outputs stay ignored.

### D-022

**The code and documents written here are licensed under the Apache License 2.0** (YOU-6). *Decided by:* the owner, 2026-11-22. *Why:* permissive like MIT, plus an explicit patent grant from every contributor, which suits a new communication scheme (Falsetto). *Alternative:* MIT (shorter, no patent clause). *Consequence:* `LICENSE` holds the unmodified Apache text; `NOTICE` names the copyright holders and lists the third-party material the licence does not cover (the base paper, NOAA files, page footage and fonts). See `project/LICENSING.md`.

### D-023

**How the public README presents the project** (OPS-8). *Decided by:* the owner, 2026-11-23 ("fix all" after the README audit). *What:* the README says near the top that the work is an independent, unofficial reproduction, not affiliated with or endorsed by the paper's authors; an "About this project" section says it is a student course project with one maintainer and that much of the code and documentation was written with Claude Code at the maintainer's direction; the author stays the GitHub handle until the owner chooses to add a name (YOU-13); the headline states the gaps to the paper beside the matches; checkpoints are named by epoch, not by the page's names; only badges that update themselves (CI) or state a fact (licence) are shown. *Why:* the audit found every number correct, but an anonymous, unofficial-looking repository that leads with its best number reads as untrustworthy. *Alternative:* keep the launch-style README and rely on the detail further down. *Consequence:* the tagline uses the paper's own term, biomimetic underwater communication. This does not decide D-013: if the covert framing is agreed, WC-R7 should attribute the covert aim to the paper and put the measured covertness results (E7, E9) beside it.

### D-024

**The project is the message system, under the temporary name Falsetto** (WC-R7, first part). *Decided by:* the owner, 2026-11-23 ("this is a whole new project"; "give it a better temporary name"). *What:* the public documents present the project as a biomimetic underwater messaging system that hides short text messages in synthetic false killer whale whistles. The VAE-GMM generator, with its preprocessing and detector, is "the whistle model": one part of the project, which follows Park et al.'s method and is checked against their paper. The repository no longer calls itself a reproduction. The name Falsetto (false killer whale; a voice that imitates another) is temporary and was chosen by Claude Code. *Where the name appears*, for the final rename: `README.md`, `CITATION.cff` (title), `pyproject.toml` (`name`), `NOTICE`, `project/LICENSING.md`, `web/index.html` (`<title>`). *Not renamed:* the code and its comments (code files are hashed into run records), `whistlecode/` and its documents, which keep the working name WhistleCode and the term "the reproduction" (the README says so once), the frozen campaign records, old log entries, and the GitHub repository and local folder names (YOU-14). *Why:* the message system is the project's own contribution, and the reimplementation of the paper is now one part of it. *Alternative:* keep "reproduction" in the title, with WhistleCode as an extension. *Consequence:* D-013 is decided. D-023 still holds for the unofficial line, the author handle and the AI-assistant note; as it asked, the README puts the covert aim beside the measured covertness results (E7, E9). *Superseded in part by D-041 (2026-12-08):* the name Falsetto is final; the rest stands. *Superseded in part by D-042 (2026-12-08):* the code, `whistlecode/` and the name WhistleCode are renamed Falsetto too.

### D-039

**The README is written for visitors** (OPS-18). *Decided by:* the owner, 2026-12-07 ("Yes, README first", after a review that found the README's project-status parts useless to anyone who is not a developer). *What:* `README.md` says what the project is, how it works, what was measured against which pass marks, what is not done, how to run it, where it comes from, and how to cite it. It carries no project-status table, roadmap, tracker or test codes (WC-R…, E1…), dates of internal steps, or contributor setup. Developer detail goes to `docs/TECHNICAL_REFERENCE.md`; the current state lives only in `WORKLOG.md`; contributor setup in `project/ENGINEERING.md` and `project/HANDOVER.md`. D-023 stands: unofficial, a course project, written with an AI assistant, gaps beside matches, checkpoints named by epoch. *Why:* the status table was dated 23 Nov and already wrong by 7 Dec, and a visitor cannot use it. *Alternative:* keep the table and update it with every change. *Consequence:* the README changes only when a result, a limitation or how to run the project changes; the other public documents follow under OPS-19. *Added 2026-12-07 (owner, "do not remove image examples. images make it easier to understand"):* no figure is removed from the README or the other documents, and figures are added, each with a short caption, wherever they make a point easier to understand.

### D-040

**RidgeNet v2c is the project's only detector** (removal of another variant). *Decided by:* the owner, 2026-12-07 ("not used in this project ... should never be used anywhere in the project or mentioned in the project anywhere"; then, asked: rewrite history too; keep the RidgeTrace preprint citation; rewrite the detector guide for v2c). *What:* a detector variant that was never part of this project, with its code, model, benchmark records and every mention of it, is removed from the repository, including dated history: work-log entries, released changelog sections, the two audits and the course notes and slides already submitted. This is a one-time exception to "old entries are never rewritten" (`CLAUDE.md`), approved by the owner; the old text stays in git's history. The RidgeTrace preprint is still cited, as the description of RidgeNet's design, without its results. The detector guide and the README's detector figures now use v2c on 2017 recordings (`tools/detector_figures.py`). The experiment row that covered the variant is kept as "withdrawn", so experiment IDs are not reused. *Why:* the variant is not part of this project. *Consequence:* the detector has no real-data score in this repository; its accuracy on real whistles is stated as unknown. The local, untracked code map in `floorplan/` still shows the removed folder until it is redrawn (OPS-19).

### D-041

**Falsetto is the project's final name** (YOU-14). Supersedes the part of D-024 that called the name temporary. *Decided by:* the owner, 2026-12-08 ("falsetto is the final name"). *What:* the project is Falsetto. The places D-024 lists already carry the name; only the word "temporary" goes (`pyproject.toml`). The GitHub repository is renamed `falsetto` [DECISION: Claude Code's default, as the owner named the project, not the repository; GitHub keeps forwarding the old address], and the links to it point to the new address: the README's CI badge, clone commands and citation, `CITATION.cff`, the compare links in `CHANGELOG.md` and the clone commands in `project/HANDOVER.md`. *Not renamed:* everything D-024 keeps (the code, `whistlecode/` and the working name WhistleCode, frozen records, old log entries and released changelog sections, the 1 December audit's links), and the local folder `D:\ALL\cetacean_whistle_reproduction` [DECISION: the live Docker page mounts it by its full path (`deploy/docker-compose.yml`, `..:/app`), and the scheduled health task (`project/RELEASES.md`), the storage table (`project/STORAGE.md`) and Claude Code's project memory use it too; a fresh clone is named `falsetto`]. *Why:* the owner chose the name. *Alternative:* another name (YOU-14 as it stood). *Consequence:* renaming the repository on GitHub and pointing `origin` at the new address are the owner's steps (YOU-14); the repository should be renamed before these links are pushed, or they lead nowhere until it is. *Superseded in part by D-042 (2026-12-08):* the code, `whistlecode/` and the name WhistleCode are renamed after all; the local folder still keeps its name.

### D-042

**WhistleCode is renamed Falsetto everywhere** (after D-041). *Decided by:* the owner, 2026-12-08 ("change everywhere it says whistlecode to falsetto"). *What:* the folder `whistlecode/` is now `falsetto/` (moved with git; its untracked outputs moved with it), the command is `python falsetto/falsetto.py`, and every mention of WhistleCode in the code, configs, comments, tests, page, documents and registers says Falsetto, dated history included (work log, changelog, decisions, audits, experiment rows). This is a second one-time exception to "old entries are never rewritten" (`CLAUDE.md`), after D-040, asked for by the owner; the old text stays in git's history. The result figures that printed the name (the alphabets, covertness and the two SNR plots) were redrawn from the saved campaign records; the tables came out identical, and `RESULTS.md` too apart from its generation date, which was left as it was. *Kept* [DECISION: Claude Code, as each would break something that works]: (1) the key domain string `whistlecode/v1` (`falsetto/config.toml` `[keys] domain`), which is hashed into every seed and mask: changing it would make every message made so far unreadable, the in-air kit `dev1` (YOU-19) and the copy on slave 7 included; (2) the name `whistlecode` inside campaign records written before today (`outputs/paper/covert_shapes.json`), which the analysis still reads; (3) the other untracked records and logs under `falsetto/outputs/` (only the in-air kit's run sheet, an instruction, was updated); (4) D-024, D-041 and the first 2026-12-08 work-log entry, which are about the naming itself; (5) the short forms that do not spell the name: the package `wcode`, the tests `test_wc_*`, the IDs WC-…, the routes `/api/wc/` and the job folders `wc_…`; (6) the archives already unpacked on slave 7, which run the old layout until the node is repacked (`cluster/dist/make_trusted_cert.py` now finds either folder). *Why:* one name for the project and its message system. *Alternative:* keep WhistleCode in the code and older records (D-024, D-041). *Consequence:* every command that began `python whistlecode/` now begins `python falsetto/`. The Docker page needs its containers created again; `deploy/docker-compose.yml` now gives the command itself, so the image built before the rename still starts the right file (`up -d --no-build`). Records made before the rename hash the code files under their old content: commit `39a6518` holds the files they were made from.

## Inline decision tags

Where the parameter-level `[DECISION]` tags are (counted 2026-11-21; `git grep -c "\[DECISION"` gives the current numbers):

| File | Tags |
|---|---|
| `falsetto/config.toml` | 109 |
| `falsetto/PLAN.md` | 42 |
| `configs/vaegmm.toml` | 38 |
| `resources/TRAINING_SPECIFICATION.md` | 33 |
| `configs/pipeline.toml` | 26 |
| `configs/inference.toml` | 15 |
| `project/plans/page-retelling.md` (added 2026-11-26) | 14 |
| `project/plans/film-scene.md` (added 2026-11-26) | 5 |
| Code docstrings and comments (`src/`, `falsetto/`, `post_training/`) | about 35 |
