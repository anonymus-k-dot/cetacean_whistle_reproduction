# Documentation index

Every document in the repository, and what it is the authority on. When two documents disagree, the one listed as the authority wins, and the other is corrected.

## Start here

| Document | Authority on |
|---|---|
| [`README.md`](../README.md) | what the project is (and that it is unofficial), how it works, its results and limits, what runs from a clone, the repository layout |
| [`CHANGELOG.md`](../CHANGELOG.md) | what changed in each release |

## The whistle model and its detector

| Document | Authority on |
|---|---|
| [`docs/whistle_detector_guide.md`](whistle_detector_guide.md) | the whistle detector explained step by step, with worked examples on a real 2017 recording |
| [`docs/TECHNICAL_REFERENCE.md`](TECHNICAL_REFERENCE.md) | stages and their basis, dataset layout, lineage, detector experiments, training record, inference, every command |
| [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | how the components, modules, server and deployment fit together |
| [`resources/PREPROCESSING_SPECIFICATION.md`](../resources/PREPROCESSING_SPECIFICATION.md) | paper evidence for every preprocessing stage; parameter table |
| [`resources/TRAINING_SPECIFICATION.md`](../resources/TRAINING_SPECIFICATION.md) | training specification, discrepancies, deviations, gates |
| `resources/VAE-GMM Cetacean Whistles.pdf` | Park et al.'s paper, whose method the whistle model follows (CC BY-NC-ND 4.0) |
| `docs/figures/` | figures used in the README, the detector guide and the course documents; the two detector figures are drawn by `tools/detector_figures.py` |

## The message system (WhistleCode)

| Document | Authority on |
|---|---|
| [`whistlecode/THREAT_MODEL.md`](../whistlecode/THREAT_MODEL.md) | adversaries, security properties, the claims C1-C13 |
| [`whistlecode/RELATED_WORK.md`](../whistlecode/RELATED_WORK.md) | literature, comparison table, novelty statement |
| [`whistlecode/paper/RESULTS.md`](../whistlecode/paper/RESULTS.md) | test campaign v1: verdicts, tables and figures (a frozen record) |
| [`whistlecode/paper/TEST_PROTOCOL.md`](../whistlecode/paper/TEST_PROTOCOL.md) | how test campaign v1 was run |
| [`whistlecode/PLAN.md`](../whistlecode/PLAN.md) | the working notebook: design, experiments, pass marks (8.6, 8.7 frozen), parameters, revision history |

## The page, deployment and other machines

| Document | Authority on |
|---|---|
| [`web/README.md`](../web/README.md) | running the page (the film, then Encode, Decode and Record, then Try it); the film's data; video files |
| [`web/CREDITS.md`](../web/CREDITS.md) | footage and font sources and licences |
| [`deploy/README.md`](../deploy/README.md) | self-hosting with Docker and Tailscale Funnel |
| [`cluster/node/README_CLUSTER.md`](../cluster/node/README_CLUSTER.md) | course lab: running the demo on the college's teaching cluster |
| `colab/train_V1_colab.ipynb` | the VAE training run on Colab (its first cell explains each step) |

## Detector paper

| Document | Authority on |
|---|---|
| [RidgeTrace preprint](https://doi.org/10.64898/2026.11.22.768378) (bioRxiv, outside the repository) | *RidgeTrace: extracting toothed whale whistle contours without annotated training data*, doi:10.64898/2026.11.22.768378 |
| `docs/private/Mentor_Review_1.pdf` | the draft (local only, never in git) |

## Working on the project

| Document | Authority on |
|---|---|
| [`WORKLOG.md`](../WORKLOG.md) | what is planned, waiting and done; the current state ("At a glance") |
| [`project/HANDOVER.md`](../project/HANDOVER.md) | how to pick the work up cold |
| [`CLAUDE.md`](../CLAUDE.md) | the rules Claude follows in this repository |
| [`project/README.md`](../project/README.md) | how the project is run: who does what, each record and check, where it lives |
| [`project/WORKFLOW.md`](../project/WORKFLOW.md) | task tracker rules, Definition of Done, code review |
| [`project/ENGINEERING.md`](../project/ENGINEERING.md) | code quality, testing, CI, environment, configuration |
| [`project/RELEASES.md`](../project/RELEASES.md) | versions, release procedure, deployment checklist, monitoring |
| [`project/TRACEABILITY.md`](../project/TRACEABILITY.md) | requirements and claims to tests; reported numbers to records |
| [`project/EXPERIMENTS.md`](../project/EXPERIMENTS.md) | every run, fit, gate and campaign |
| [`project/MODELS.md`](../project/MODELS.md) | every model file, its status and checksum |
| [`project/DATA.md`](../project/DATA.md) | every dataset, its role and verification |
| [`project/DECISIONS.md`](../project/DECISIONS.md) | project-level decisions |
| [`project/STORAGE.md`](../project/STORAGE.md) | where files live, backups, restore |
| [`project/LICENSING.md`](../project/LICENSING.md) | licences of the project and of everything third-party |
| [`project/INCIDENTS.md`](../project/INCIDENTS.md) | failures and what now prevents them |
| [`project/plans/page-retelling.md`](../project/plans/page-retelling.md) | the plan that retold the page as Falsetto (WEB-5, D-025): story beats, the 3D scene, data export, changes by file, checks; carried out |
| [`project/plans/film-scene.md`](../project/plans/film-scene.md) | the plan that redrew the film's 3D scene (WEB-6, D-026, D-027): direction, how it is drawn, beat by beat, steps and checks; carried out |
| [`project/AUDIT_2026-11-23.md`](../project/AUDIT_2026-11-23.md) | the whole-project audit of 2026-11-23: findings, places and fixes (tracked as BUG-2 to BUG-12 and the items it names in `WORKLOG.md`) |
| [`project/AUDIT_2026-12-01.md`](../project/AUDIT_2026-12-01.md) | replay of the final WhistleCode failures, preprocessing and training resume checks, campaign integrity, web jobs and cluster packaging (BUG-14 to BUG-22) |
| [`.github/SECURITY.md`](../.github/SECURITY.md) | secrets, the public page's exposure, reporting a problem |

## Course (`docs/course/`)

The course deliverables, in git: the Review-I guidelines (PDF, and [`Review-I-Guidelines.md`](course/Review-I-Guidelines.md) with the plan and milestones M1-M8), the week 1, 2 and 4 notes ([`Notes-W-4.md`](course/Notes-W-4.md), [`Notes-W-4-filled.md`](course/Notes-W-4-filled.md) and their results table), the VAE-GMM training plan and the Review-I slides (`Review_ppt.pptx`). [`Falsetto_Slave7_Architecture.html`](course/Falsetto_Slave7_Architecture.html) draws the system as it runs on slave 7 of the college cluster: the deployment, the server process, Encode, Decode and Try it, in five drawings with notes.

## Local only (not in git)

| Folder | Holds |
|---|---|
| `docs/explainers/` | four standalone explainer pages (pipeline, training, end to end) |
| `docs/private/` | the detector paper draft and a copyrighted reference paper |
| `floorplan/` | an interactive map of the code |
