# Changelog

Notable changes to this project, release by release. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) as described in [`project/RELEASES.md`](project/RELEASES.md). Day-by-day detail is in [`WORKLOG.md`](WORKLOG.md).

## [Unreleased]

### Added

- **The detector paper is public as a preprint**: *RidgeTrace: extracting toothed whale whistle contours without annotated training data*, bioRxiv, [doi:10.64898/2026.11.22.768378](https://doi.org/10.64898/2026.11.22.768378). Cited in the README as the description of the whistle detector.
- **An in-air test kit with known keys** (EXP-039): `falsetto/experiments/inair_kit.py` builds 41 development messages as 48 kHz 16-bit WAVs to play through a speaker, with their texts and keys kept beside them and a run sheet, checks that every file decodes, and scores recordings of them afterwards: which file was played, exact or not, where it failed, loudness, start offset and clock drift. It collects the page's microphone recordings into the kit, so they can be decoded again later. A software dry run with a simulated speaker and room decoded 7 of 12. The receiver's result now says whether it needed its second, levelled reading (`levelled`).
- **Decode reads loud microphone recordings** (WC-R16, D-037): a message played from a speaker near the microphone in a quiet room can be 50-60 dB over the room's noise, far louder than the detector learned on, and failed to decode. Such a recording, if it does not decode as it is, is now read once more with faint noise added. Recordings that decode as they are are never changed. Two further receiver options (overtone and echo-tail tracks) are in the code, off.

- **Two sender options for how whistles are played** (WC-R15, D-035): `[realism] jitter_hz` (random pitch jitter per frame on every synthesized whistle) and `[realism] data_voices` (`"steady"` or `"all"` recorded voices for data whistles). Both are off, so the sender and the page play exactly as before. Jitter of 5 Hz made whistles harder for a strong detector to spot on the development test but failed the frozen adoption rule, so it is not switched on.

### Changed

- **WhistleCode is renamed Falsetto everywhere** ([D-042](project/DECISIONS.md#d-042)): the message system's folder is `falsetto/` and its command `python falsetto/falsetto.py` (for example `python falsetto/falsetto.py serve`); the code, tests, page, documents and records say Falsetto, and four result figures were redrawn with the new name. Messages made before still decode: the key domain string inside the format is unchanged.
- **Falsetto is the project's final name** ([D-041](project/DECISIONS.md#d-041)): it is no longer called temporary, and the repository's address becomes `https://github.com/anonymus-k-dot/falsetto` (the README's badge, clone commands and citation, `CITATION.cff` and the links below). The old address forwards to the new one.
- **The other public documents are written for visitors too** (D-039): status lines and tracker codes are out of the page, message-system, security and index documents; the two finished page plans moved from `web/` to `project/plans/`; screenshots of Encode and Decode are in the README and the page's README, and figures were added to the test protocol, the threat model and the self-hosting notes.
- **The README is written for visitors** (D-039): it says what the project is, how it works, what was measured and what is not done, without the project-status table, the roadmap, tracker codes or contributor setup. The stage table, how the paper's MSE is read and the scale of the reconstruction loss moved to `docs/TECHNICAL_REFERENCE.md` (new section "Stages and their basis"); the long command reference now lives only there. The whistle detector has its own section, with the RidgeTrace preprint. Seven figures are added, each with a caption: the whistle alphabet, the simulated sea, what the whistle model makes, training after epoch 1 and epoch 100, and the detector on a synthetic training sample and on a real recording.
- **Decode reads loud recordings made in an echoing room** (WC-R16, D-038): a loud recording that does not decode as it is is now read again with faint noise added so its whistles sit 30 dB above it, instead of 40. A room's echo made each whistle look longer than it is, and at 30 dB the echo is hidden under that noise. In simulation this took a speaker in a room from 28 of 41 messages to 41 of 41. Sea recordings decode exactly as before, and no false message appeared.
- **Self-hosting notes: bringing the page back after a restart** (OPS-14, INC-003, INC-004): `deploy/README.md` now says that the page comes back by itself only while its containers exist, which `down` or a prune ends, and a new section gives the check and the fix without a download (`ps -a`, `up -d --no-build --pull never`, `repo.py health`). It also says an image must be rebuilt after a change to the lock file.

### Fixed

- **The README no longer says that no message has been played through a speaker**: one informal try in air, on 3 December, did not decode. The technical reference no longer says that no licence has been chosen.

### Removed

- **A detector variant that is not part of this project**, with its benchmark records and every mention of it in the documents and records ([D-040](project/DECISIONS.md#d-040)). The project's detector is RidgeNet v2c alone; the detector guide and the README's detector figures now use it on 2017 recordings.

## [1.0.0] - 2026-11-27

### Added

- **Real frequency wobble in the sender** (WC-R3, D-032): each drawn data shape gets the fine frequency wander of a real encounter-191 whistle before the sender's self-check, because the whistle model's shapes were too smooth. On encounter 214 the shape discriminator's score fell from 0.914 to 0.872, with 49 of 50 messages still exact at 10 dB. The receiver and message format are unchanged; `[realism] wobble_scale = 0` gives campaign v1's sender. New command `python falsetto/falsetto.py build-wobble` (also run by `build-realism`).
- **The whistle model's epoch-150 checkpoint (Delphi) is checked against Park *et al.*** (REP-1): Tables 1, 3 and 6 and Figs. 7–10 and 12, in its own folder. Table 1: PSNR 34.8 dB, SSIM 0.993 (only SSIM matches the paper's); Table 3 F1 79–86 % (paper 90–94 %); Fig. 12's structure holds. `post_training/compare_paper.py` and `table6_warm.py` take `--run-id`; their outputs for another run are named after it, and `table6_warm.py` no longer overwrites an earlier result.
- **Fig. 11's clustering scores for Delphi at K = 3,000** (D-029): silhouette 0.091 (paper 0.401), Davies-Bouldin 1.48 (paper 0.77). `compare_paper.py` adds the paper's Fig. 11 values when a run has them.
- **Table 2 for Delphi at K = 3,000** (D-030): FID₁ 29.5 (paper 2.6–4.4), precision and recall 10 % and 3 % on raw images (paper about 90 % and 87 %). The Inception-V3 and VGG-16 weights were downloaded with the owner's approval; `fetch-eval-weights` now checks each file's SHA-256, and the features are computed 64 images at a time (`[decisions.eval] feature_batch`), as 256 do not fit the 8 GB GPU.
- **Figs. 13–14** (`python whistle.py vae-eval appendix`): the paper's Appendix C, conditional generation under six more conditions (length, end and start frequency, bandwidth, minimum and maximum frequency), 100 whistles each with a histogram of the conditioned feature. The conditions are paper values, locked in `[paper].fig13_14_conditions`. Drawn for Delphi at K = 3,000: every whistle meets its condition.
- **Table 4's prior-sampling row for Delphi** (D-031): the decoder fed z ~ N(0, I) instead of mixture samples scores FID₁ 443 and 0 % precision (the mixture: FID₁ 29.5). `compare_paper.py` adds the paper's Table 4 when a run has this row.
- **`export-film`** (`python falsetto/falsetto.py export-film`): the page film's data from real records only, written to `web/film/` and kept in git (WEB-5, `web/PLAN.md`). One real send of "MEET AT DAWN", decoded in encounter-214 sea noise at 10 dB with the first exact noise seed; all 63,490 latents on three principal axes with their mixture components; the codebook's shapes; one training image. A test fails if the model or codebook changes after the export.
- **Try it after Decode** (section 08): the whistle model on its own, with its model selector (Nyx, Delphi), follows Encode and Decode on the page, with a header link. It was on its own page, `web/model.html`, during the retelling; that address now leads to it.
- **The film's research section is drawn from real records** (WEB-5 P3): five beats, Listen → Learn → Speak → Hide → Hear, as one WebGL 2 scene with no library (`web/scene.js`, `web/gl.js`). A real encounter-191 whistle rises as a landscape; all 63,490 whistles appear as points, the codebook's 16 families light up and unfold into a lattice of 64 whistles; one real send of "MEET AT DAWN" runs as a river of time; the key's whistles rise, the one the receiver misread in the sea is repaired, and the message whistles become the letters. "Hear it" plays a data whistle cut from that send. Without WebGL 2, or after a lost context, the words stand over still water; with reduced motion, each beat shows its settled picture.
- **The sender records each cover whistle as played** (its pitch after any move) and the times of the recorded clicks (`Transmission.covers`, `clicks_s`). The audio is unchanged.

### Changed

- **The film's 3D scene, redrawn (WEB-6, `web/PLAN-SCENE.md`)**: fine lines over the page's own water, one amber accent, no glow. Listen is redrawn: the training image's pixel grid as a floor of fine dots, the contour traced on it, a hairline per frame rising to the image's level there, and the contour as one amber line along their tops; seen from above, that line is the whistle's shape. Smooth curves instead of 27 straight segments; labels in the page's own style with real spans (time 0.37 s, pitch 2.6–7.4 kHz) instead of arrows; the "loudness" label is gone (the image's height is not loudness). Learn and Speak keep their design and are bolder: the cloud's 63,490 points are crisp and stronger, and the lattice's 64 strokes are solid and thicker, with the followed shape in amber. The scene asks the browser for the faster graphics chip. Hide and Hear draw as before.
- **The film's words, final pass** (WEB-5 P4): each beat says only what its record holds. Speak no longer calls a whistle "a letter" (a whistle carries six bits, a letter five); Hide's "about a third" now counts whistles only, not clicks; Learn says the whistles come from one encounter; Listen says where its whistle was recorded (off Hawai‘i, 2017); the line before the beats asks whether a whistle that can carry a name can carry a message.
- **The page tells Falsetto's story first**: the header reads "Falsetto"; Encode and Decode follow the film directly, brought in by the tide; the film's last line leads to Encode; the footer states the limits (simulation only; the coded shapes can still be told from real ones). The tide and the sea moved from `lab.js` to `web/water.js`, unchanged.
- **Data-whistle share reconciled** (WC-R7): one in four rhythm-bank whistles can carry data, and about a third of a played message does. `TEST_PROTOCOL.md` is corrected, with a dated note, and so is its outdated line on epoch 150.

- **The project is presented as what it now is** (D-024): a biomimetic messaging system that hides short text messages in synthetic false killer whale whistles, under the temporary name Falsetto, and no longer as a reproduction of Park et al. The README leads with the message system and its results beside their pass marks; the VAE-GMM generator is "the whistle model", which follows Park et al.'s method and is checked against their paper. `CITATION.cff` cites the project and lists the paper under references. `pyproject.toml`, `NOTICE`, the page's title and footer and the CI step names follow. No numbers changed.
- **README files rewritten for credibility** (no numbers changed): the main README now says the work is an independent, unofficial course project, written with an AI assistant; states the gaps to the paper beside the matches; uses the paper's term "biomimetic" instead of "covert"; names checkpoints by epoch; gives full references; and has a "What runs from a clone" table with download sizes. `CITATION.cff` gains an abstract. `project/README.md`, `web/README.md`, `deploy/README.md` and `cluster/node/README_CLUSTER.md` are written for an outside reader.

### Fixed

- **Table 2's result is saved under its own name** (`eval/gen_gmm_K<K>.json`). A loop in `eval_generation` reused the variable holding the file name, so the result would have been written to `eval/FID2.json` and a rerun would not have noticed it. It had never run; a test now covers it.
- **Job folders are pruned in the order they were made** (BUG-13). Two jobs made in the same second were ordered by their random suffix, so a newer one could be deleted first, and Try it could delete the folder of an upload still being copied, failing its job. Both servers now prune through `JobFolders` in `src/whistlepipe/guard.py`.

### Security

Fixes for the public page, from the whole-project audit (`project/AUDIT_2026-11-23.md`, BUG-2 to BUG-7):

- **Uploads can no longer decode to gigabytes.** Try it and Decode read only the channel they use, in blocks and never past the length limit, and refuse sample rates above 768 kHz (Try it) or 192 kHz (Decode) and more than 8 channels. A 1.7 MB FLAC used to decode to 6.3 GB.
- **New whistles per whistle are capped** at twice the default on `/api/analyze-example` too, as they already were on `/api/analyze`; negative values count as none.
- **Request sizes, uploads and the queue are limited.** A body over its route's limit (the upload size for `/api/analyze` and `/api/wc/decode`, 64 kB for every other request) is refused with 413 while it arrives, before anything is stored; at most two uploads may arrive at once and six jobs wait, beyond which the server answers "busy" (503); an upload is deleted when its job ends. New module `src/whistlepipe/guard.py`.
- **`POST /api/reload-model` is off** unless `[server] allow_reload = true` in `configs/inference.toml` (403 otherwise): anyone who could open the page could make the server re-read every model file.
- **A decoded message is no longer written to disk** (BUG-6). Decode kept it in the job's `result.json`, readable by anyone with the job ID; it is now kept in memory with its job and added to `result.json` only as that is served. The page shows "No longer held by the server" if the server restarted in between.
- **The server image installs the locked versions** (BUG-9). It installed only its ten direct pins, so the rest floated at build time: 14 of 38 packages differed from `constraints.txt`, among them an older filelock from the PyTorch index and setuptools 79.0.1 from the base image, both below their advisory fixes. The image now installs PyTorch alone from its index and everything else with `-c constraints.txt`, runs `pip check`, and replaces the base image's pip 24.0 (12 advisories) with 26.2.2. The build context is the repository, of which `deploy/Dockerfile.dockerignore` lets in two files.
- **Tracebacks are no longer served** (BUG-7). A job that fails inside the code still saves `error.txt` in its folder for whoever runs the server, but no file route or results zip serves it, and the error message no longer names it.

## [0.10.0] - 2026-11-22

### Security

- Eight packages with published advisories upgraded to versions that fix them: anyio 4.16.0, certifi 2026.11.20, cryptography 50.0.2, filelock 4.2.12, fsspec 2026.9.0, pillow 13.0.0 (also in the server image), pytest 9.2.0, setuptools 84.2.1. All 57 pins now have no known advisories.

### Added

- **Licence**: Apache License 2.0 (`LICENSE`), with a `NOTICE` listing the third-party material it does not cover.
- **`tools/repo.py ci-report`**: the latest CI run's jobs, failed steps and annotations, read from GitHub without signing in; **`audit-report`** turns the dependency audit into warnings on the run.

### Changed

- CI posts failing tests and lint findings as annotations; the dependency audit reports vulnerable packages as warnings instead of failing; `actions/checkout` v5 and `actions/setup-python` v6 (the old ones ran on a deprecated Node.js).
- pytest no longer loads the `pytest-asyncio` plugin (`-p no:asyncio`): the project has no asyncio tests, and an old copy installed for another project broke collection under pytest 9.
- `audit-report` merges a package listed in both pinned files, and repeated advisory IDs.

### Fixed

- CI's Falsetto suite failed on GitHub because `cryptography` (used by `serve --lan` and its test) was in no requirements file. It is now in `falsetto/requirements.txt` and the lock file.

## [0.9.0] - 2026-11-21

The first versioned release. It covers everything up to this date.

### Added

- **Engineering systems** ([`project/README.md`](project/README.md)): task tracker with a bug list, Definition of Done and code review ([`project/WORKFLOW.md`](project/WORKFLOW.md)); lint settings, test tiers and markers, CI, the lock file `constraints.txt` and configuration rules ([`project/ENGINEERING.md`](project/ENGINEERING.md)); releases, deployment checklist and monitoring ([`project/RELEASES.md`](project/RELEASES.md)); requirement, result, experiment, model, data, decision, incident, storage and licensing registers; a documentation index and an architecture map ([`docs/INDEX.md`](docs/INDEX.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)); a security policy ([`.github/SECURITY.md`](.github/SECURITY.md)).
- **`tools/repo.py`**: one command for every check (lint, config, secrets, links, checksums, tests), plus `lock`, `health` and `release-check`.
- **`GET /healthz`** on the web server, and a Docker healthcheck that uses it.
- **Pre-commit hook**: secret scan and lint of staged files, next to the work-log check.
- **Falsetto R0-R2**: threat model and claims, frozen protocol and pass marks v2, literature review and novelty statement, and Doppler and clock-drift correction in the receiver (adopted on encounter 214).
- **Falsetto campaign v1**: 4,200 trials and 500 empty-recording tries ([`falsetto/paper/RESULTS.md`](falsetto/paper/RESULTS.md)).
- **Web page**: the scroll film, Try it with the model selector (Nyx, Delphi), Encode, Decode and Record; self-hosting with Docker and Tailscale Funnel.
- **Reproduction**: preprocessing S1-S9 over 1,415 files (180,154 images); the RidgeNet replacement detector (v2c adopted); VAE run V1 to epoch 150; GMMs at K = 3,000 for epochs 101 and 150; paper evaluation of epoch 101 (Tables 1, 3, 6; Figs. 7-10, 12).

### Changed

- `pytest.ini` replaced by `pyproject.toml`, which also holds the version and the lint settings.
- `docs/` sorted into `course/` (course notes and reviews), `explainers/` (local pages, not in git) and `private/` (never in git).
- Ten Falsetto tests that need the local dataset are marked `localdata`, so they skip cleanly where the data is absent.

### Fixed

- Unused imports and unused loop variables found by the new lint settings.

[Unreleased]: https://github.com/anonymus-k-dot/falsetto/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/anonymus-k-dot/falsetto/compare/v0.10.0...v1.0.0
[0.10.0]: https://github.com/anonymus-k-dot/falsetto/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/anonymus-k-dot/falsetto/releases/tag/v0.9.0
