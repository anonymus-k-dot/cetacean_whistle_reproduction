# Incident post-mortems

Every failure that cost work, lost a result or took the page down: what happened, why, how it was fixed, and what now stops it happening again. Blameless: the aim is the prevention, not the person. Index of all systems: [README.md](README.md).

**When to write one:** a run had to be discarded, a result was wrong or lost, the page was down for more than one health check while the laptop was on, or a secret or private file reached git. Write it within a day, while the details are fresh, and link it from the work log line.

## Index

| ID | Date | What | Impact | Status |
|---|---|---|---|---|
| [INC-004](#inc-004) | 2026-12-05 | The public page was down again with no containers, as in INC-003 | page off for an unknown part of 5 Dec (the last page job ran at 01:03 IST; found down at 19:15) | closed (prevention: OPS-14, done the same day) |
| [INC-003](#inc-003) | 2026-11-29 | The public page was down after the laptop restarted, then came back on the stale GPU image | page unreachable from about 09:47 to 12:25 IST on review day; 3 minutes on unpatched packages | closed (prevention: OPS-14, OPS-15) |
| [INC-001](#inc-001) | 2026-11-18 | Resuming VAE training on a Colab G4 GPU diverged twice | two Colab sessions lost; two days' delay to epoch 150 | closed |
| [INC-002](#inc-002) | 2026-10-21 | Detector v2b training ran out of memory at step 1,100 | one training run repeated | closed |

## INC-004

**The public page was down again with no containers, as in INC-003.** 2026-12-05.

- **What happened.** Asked to restart the page for D-038, Claude found nothing listening on port 8000 and no `whistle` container at all, running or stopped. Docker Desktop was running, and both images (`whistle-app:gpu`, `tailscale/tailscale:v1.104.4`) and the Tailscale sign-in volume were still there. The laptop had booted at 19:08 IST.
- **Impact.** The public page was off for an unknown part of 5 Dec. The last page job on record, an Encode, ran at 01:03 IST (the Docker page or a local `serve`; both write to `whistlecode/outputs/web/`); Docker keeps no events from before its last start, so when the containers went is not known. No data or result was lost.
- **Cause (most likely).** As in INC-003: the containers were removed (`docker compose down` or a prune) before the laptop restarted, so Docker Desktop had nothing to start again.
- **Fix.** 19:17 IST: `docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml up -d --no-build --pull never`, the containers created again from the local images (no download). Checked: healthy after 10 s; `python tools/repo.py health` UP v1.0.0 locally and through the public Funnel address; the page with no console errors; Encode "HI" and Decode read it exactly; Try it analysed the encounter-191 example; two loud dry-run recordings that need D-038's level decoded exactly through the page's Decode, and a wrong key read nothing.
- **Prevention.** Still OPS-14, open since INC-003: `deploy/README.md` should say that `down` keeps the page off across restarts, and how to bring it back and check it after a reboot. A second occurrence makes it the next deployment task.
- **Follow-up, 2026-12-05.** OPS-14 done: `deploy/README.md` now says that `down` or a prune keeps the page off across restarts, and its new section "After a restart, or when the address does not open" gives the check and the fix used here (`ps -a`, then `up -d --no-build --pull never`, then `repo.py health`). Deployment checklist step 3 in [RELEASES.md](RELEASES.md#deployment) starts with `ps -a`. Nothing yet notices by itself that the page is down: the 5-minute health task in [RELEASES.md](RELEASES.md#monitoring) only writes to a log.

## INC-003

**The public page was down after the laptop restarted, then came back on the stale GPU image.** 2026-11-29.

- **What happened.** The owner reported that the Tailscale address did not open. The laptop booted at 09:45 IST and Docker Desktop started at 09:47, but no `whistle` container existed: Docker's event log from 09:47 shows no container event until both containers were *created* (not restarted) at 12:25, so there was nothing for `restart: unless-stopped` to bring back. At 12:25 the stack was created with the GPU override file (`docker-compose.gpu.yml`); its first requests, 12:25:06-12:25:11, got "connection refused" from the Tailscale proxy while the models loaded (healthy at 12:25:23). From then on the page worked, from the tailnet and through all three public Funnel relays. Tailscale itself was fine throughout: signed in, HTTPS and Funnel permitted, public DNS pointing at the relays (176.58.90.x).
- **Impact.** The public page was unreachable for about 2 h 40 min while the laptop was on, on the day of the final review. From 12:25 to 12:30 it ran the GPU image built on 2026-11-20, before OPS-7 and BUG-9: pillow 12.3.0 (advisories), pip 24.0, and starlette, python-dateutil, setuptools and filelock off their locked versions. No result or file was affected.
- **Cause (most likely).** The containers had been removed (`docker compose down`, or a prune) before the restart. `deploy/README.md` lists `down` as the way to stop and says the site "comes back by itself when Docker Desktop starts again", which is true only while the containers exist. Not proven which command removed them: Docker keeps events only since its own start. The GPU image was never rebuilt after the security fixes (WORKLOG 2026-11-24: "its build is unverified").
- **Fix.** `docker compose -f deploy/docker-compose.yml up -d` at 12:30: the app container recreated on `whistle-app:cpu` (built 2026-11-26, every package at its locked version), the Tailscale container kept. Checked: healthy, `python tools/repo.py health` UP v1.0.0, the page from all three public relays (HTTP 200), the page in a browser with no console errors, and Encode "HI" through encounter-276 noise at 15 dB, decoded exactly through a public relay (18 of 20 whistles right, repaired); a wrong key reads nothing. `checksums verify` and `check --quick` pass.
- **Prevention.** Both are records, left for after the v1.0.0 freeze: OPS-14 (`deploy/README.md`: `down` keeps the page off across restarts; say how to bring it back and how to check it after a reboot) and OPS-15 (rebuild the GPU image with the lock file before it is used again; until then deploy with the CPU command only).
- **Follow-up, 2026-11-29 12:50.** At the owner's request the GPU image was rebuilt from the current `Dockerfile` (download OK'd by the owner): `pip check` clean, all 39 locked packages match `constraints.txt`, and the 22 packages outside the lock (torch's CUDA wheels, triton, pip, wheel) had no OSV advisory. The page now runs on it, on the RTX 5060; the live checks above passed again, and Try it analysed an example with both models on `cuda`. Left of OPS-15: the `deploy/README.md` sentence.
- **Follow-up, 2026-12-05.** Both preventions are done: OPS-14 (see INC-004's follow-up) and the rest of OPS-15, a sentence in `deploy/README.md` that an image must be rebuilt after a lock change.

## INC-001

**Resuming VAE training on a Colab G4 GPU diverged twice.** 2026-11-18.

- **What happened.** V1 was resumed from its epoch-101 checkpoint on a Colab G4 GPU to reach epoch 150. Both attempts produced diverging losses; both were discarded and nothing was committed.
- **Impact.** Two Colab sessions and their compute units; epoch 150 was reached two days later (2026-11-20). No earlier result was affected: epoch 101 was untouched in its own folder.
- **Cause (most likely).** The whole batch of 5,772 images in one pass on the G4 GPU gave wrong results: its first step scored a reconstruction loss of 212 instead of 172, and training blew up three epochs later. At that size some tensors exceed 2^31 elements. PyTorch 2.14.1 on that runtime may also have contributed. Not proven further, because the runtime could not be reproduced.
- **Fix.** Resumed on a Colab A100 with micro-batches of 2,886 images (same maths, every tensor under 2^31 elements), which completed epoch 150 (EXP-010).
- **Prevention** (`65ab4c9`, `colab/train_V1_colab.ipynb`):
  - Cell 8b, a pre-flight check before every session: computes the next epoch's first step from `last.pt` with updates switched off, checks the checkpoint's SHA-256, and records the PyTorch version and micro-batch.
  - An epoch rollback guard: after each epoch, its losses are compared with the median of the 10 before it (reconstruction at most 5 % higher, KL at most 2×). A broken epoch is rolled back to `last_good.pt` and the run stops, so a blow-up can no longer overwrite the last good checkpoint.
  - The run refuses to continue with a different batch configuration.

## INC-002

**Detector v2b training ran out of memory at step 1,100.** 2026-10-21.

- **What happened.** Training ridgenet-v2b on the laptop stopped with a NumPy memory error while building spectrograms (`models/detector/_failed/ridgenet-v2b_oom_at_step1100/train.log`).
- **Impact.** One training run repeated; v2b was then trained to completion and compared (EXP-001).
- **Cause.** Too little free memory on the laptop during data generation alongside other work.
- **Fix.** Rerun with the laptop otherwise idle.
- **Prevention.** Failed runs are kept in `models/detector/_failed/` with their log instead of being deleted, so a repeat failure is recognisable. Long runs start with the laptop otherwise idle.

## Template

```
## INC-0NN

**<One-line title.>** YYYY-MM-DD.

- **What happened.** <what was seen, when, by whom>
- **Impact.** <work lost, results affected, time down>
- **Cause.** <the root cause; say "most likely" when it is not proven>
- **Fix.** <what restored things>
- **Prevention.** <what now stops it happening again: a check, a test, a guard, a rule; with the commit>
```
