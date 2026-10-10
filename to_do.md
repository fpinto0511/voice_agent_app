# To do

Updated 10 Oct 2026. Process: `/extensive-interview` per phase, answers land in `docs/` as numbered requirements, then a summary in `CLAUDE.md`.

## Interviews

| Phase | Status | Output |
|---|---|---|
| Backend (API, agent, schema, sandbox, data, limits) | Interviewed. Francisco has reviewed all backend docs | `docs/backend/` |
| Streaming | Interviewed 8 Oct 2026. Francisco has reviewed the docs | `docs/streaming/` (`FR-ST`, `NFR-ST`) and contract B in `docs/api-contract.md` |
| Frontend | Interviewed 10 Oct 2026. Docs settled 10 Oct 2026; scaffold merged, issues #29-#43 | `docs/frontend/` (`FR-FE`, `NFR-FE`); also changed `docs/api-contract.md` (`series`, `truncated`) and FR-BE-4, FR-BE-17, FR-BE-33 |
| Deployment (CI/CD, Cloud Run, Vercel, secrets, observability) | Interviewed 10 Oct 2026. Waiting for Francisco's review of the docs | `docs/deployment/` (`FR-DP`, `NFR-DP`, `deployment-diagram.png`); also changed `SETUP.md` and `docs/architecture.md` |
| Evals and README (eval set, number check, metrics table, trade-offs) | Interviewed 10 Oct 2026. Waiting for Francisco's review of the docs. Demo video on hold | `docs/evals/` (`FR-EV`, `NFR-EV`); also changed FR-DP-52, the plan (§4.1 video) and backend doc references |

### Topics to cover per phase

**Streaming**
- Speech-to-text: record then upload vs realtime WebSocket (live partial transcript).
- Text-to-speech: HTTP chunked stream vs WebSocket; audio format; browser playback method.
- ElevenLabs model and voice choice (latency vs quality).
- Contract B: which progress events `/api/ask` streams (SSE), and what happens on errors mid-stream.
- Latency budget across STT, LLM, SQL and TTS; per-stage timings in the response.
- Verify the ElevenLabs API details against current docs (STT, TTS, streaming, rate limits on the free tier, datacenter-IP blocking).

**Frontend**
- Screens and states: empty state with example questions, listening, thinking, answer, error states (mic blocked, not understood, query failed).
- Mic handling: push-to-talk, permissions, browsers supported.
- Chart rendering for `bar`, `line`, `value`, `table`; "show SQL" toggle.
- Whether the page calls `/health` on load to warm the backend.
- Accessibility, mobile layout, TypeScript/React structure, testing.

**Deployment**
- GitHub Actions workflow: tests, data download from the bucket, build, push, deploy; checking `/health` after deploy.
- Secret Manager wiring; CORS origin config; Vercel project settings.
- Tightening the `github-deployer` roles; spend-cap check before sharing the link.
- Logging and monitoring.

**Evals and README**
- The 50-60 question set, tagged by type (simple, join, aggregate, ambiguous, off-topic, unanswerable), with a per-type report; reference SQL; result comparison rules.
- The check that spoken numbers match `rows`.
- Models to compare; accuracy / latency / cost table; how failures are reported.
- README structure, architecture diagram (demo video on hold).

## Reviews pending from Francisco

- [x] Read `docs/api-contract.md` (HTTP statuses for error codes are still proposals; confirm during implementation).
- [x] Read `docs/architecture.md`.

## Before implementation

- [x] Rename `ELEVEN_LABS_API_KEY` to `ELEVENLABS_API_KEY` in `.env`.
- [ ] Verify the bucket copy: download it back and compare the SHA-256 (see `SETUP.md`, Data bucket).
- [ ] Grant `github-deployer` `roles/storage.objectViewer` on the data bucket (FR-DP-53 also removes `storage.admin`, `cloudbuild.builds.editor`).
- [x] Create the `dev` branch (done 10 Oct 2026).
- [ ] Turn on branch protection for `main` (PR + required checks `backend`, `frontend`) when the repo goes public (refused on a private free-plan repo, 10 Oct 2026). Add the `frontend` job to `ci.yml` when the frontend exists, then require both (FR-DP-1..3). Until then: work on `dev`, `main` only via PR.
- [ ] First deploy needs the steps below (bucket read access, `voice-agent-runtime`). Until they are done the `deploy` job fails on `dev`; the `backend` job is unaffected. `--set-secrets` is added to the deploy step when the app reads the keys (FR-DP-31).
- [ ] Accepted for now (review of 10 Oct 2026): GitHub Actions pinned by major tag, not commit SHA (pin the two Google actions and add Dependabot before the repo goes public); base image `python:3.12-slim` not pinned to a digest (NFR-BE-8).
- [ ] Docker image build is unverified: Docker is not installed locally, so the first CI run is its first real build.
- [ ] Create the service account `voice-agent-runtime` and the Secret Manager secrets by hand (FR-DP-30, FR-DP-31).
- [x] Create the Vercel project from the repo (done 10 Oct 2026, details in `SETUP.md` §4). Still to check: the Ignored Build Step skips a branch other than `main` and `dev` (not exercised yet) and the `dev` preview loads and calls `voice-agent-dev` once the frontend has a screen (FR-DP-41).
- [ ] Set up the uptime check on prod `/health` (FR-DP-50).
- [ ] Artifact Registry cleanup policy (FR-DP-54): policy file `infra/artifact-cleanup-policy.json` is in the repo (keep the last 3 versions per image name, delete the rest) and is set in dry-run mode. To finish: after both services have deployed under their new image names and some package has more than 3 versions, read the dry-run log entries to confirm the keep-3 rule works per image name (not verified yet), then apply it for real (command in SETUP.md). Rollback by SHA only reaches the last 3 images.
- [x] Old `voice-agent/backend` package deleted (10 Oct 2026); both services run their own image names.
- [ ] Write the release checklist (FR-DP-52) in the README or `SETUP.md`.
- [ ] Open the DuckDB file and check real tables and columns; write the schema catalog and the eval questions from it (FR-BE-46).
- [ ] Clean up leftover rent-a-car wording in the plan (§3 rationale, §6 build plan "dataset script").
- [ ] Check the ElevenLabs account: real monthly credits and the credit cost per character for Flash v2.5 (FR-ST-13 budget depends on it).
- [ ] Check the speech-to-text credit cost per second, and the keyterm surcharge and 20 s minimum above 100 terms (FR-ST-5; reported, not confirmed). Include it in the credit maths.
- [ ] List the voices a free-tier key can use and pick the British male voice by listening; set the voice ID in config (FR-ST-10).
- [ ] Test an ElevenLabs call from Cloud Run early for the free-tier IP block (`detected_unusual_activity`); decide on a paid plan if blocked.
- [ ] Test MP3 with `MediaSource` on Safari and iPhone; confirm the fallback works (NFR-ST-8).
- [ ] Tune the proposed limits from evals: 6 agent steps, 3 failed SQL, 5 s timeout, 1,000 rows, 3k-token inline budget, 400-char answer, chart thresholds.


## Build order (from the plan, to confirm after the interviews)

1. Backend skeleton with Dockerfile and `/health`; deploy once to prove CI/CD and WIF.
2. Data build, sandbox and tests.
3. Agent loop with `FakeLLM`, then Gemini; `/api/ask` working on text only.
4. Eval set and runner.
5. ElevenLabs STT and TTS; streaming.
6. React frontend.
7. README and diagram (demo video on hold); then apply.
