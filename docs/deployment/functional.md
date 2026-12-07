# Functional requirements: deployment

What the pipeline and the hosting do. Targets are in `non-functional.md`. Priority: **M** = must for v1, **S** = should, **C** = could (after applying).

Diagram: `deployment-diagram.png` (this folder). One-time account and GCP setup: `SETUP.md`.

Status: interviewed 10 Oct 2026.

Terms: **prod** = the Cloud Run service `voice-agent` and the Vercel production site, built from `main`. **dev** = the Cloud Run service `voice-agent-dev` and the Vercel preview of `dev`. **runner** = the GitHub Actions machine.

## Branches and checks

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-DP-1 | M | Two long-lived branches: `dev` (daily work; branch off it, merge back freely) and `main` (production). `main` changes only through a pull request from `dev`. | Settings review; a direct push to `main` is rejected. |
| FR-DP-2 | M | Branch protection on `main`: pull request required, required status checks `backend` and `frontend` must pass, no direct pushes. **On since 7 Dec 2026**, when the repo went public. History: **Deferred until the repo is public** (decided 10 Oct 2026): GitHub's API refused the rule on the private repo on the free plan ("Upgrade to GitHub Pro or make this repository public"), which contradicted an earlier note that the settings allowed it. Until then it is held by convention: work on `dev`, and `main` changes only through a pull request from `dev`. The backend `deploy` job still `needs` the checks (FR-DP-10), so a red build never deploys even from a direct push. | Once public: open a PR with a failing test and see the merge button blocked. Until then: review of `git log main`. |
| FR-DP-3 | M | The checks run on every push to `dev` and `main` and on every pull request. Backend: `ruff`, `pytest` (network off for unit and contract tests, NFR-BE-7). Frontend: `tsc`, Vitest with `jest-axe`, the no-hard-coded-colours check (NFR-FE), `vite build`. | CI config; a deliberate failure in each step turns the run red. |

## Backend pipeline

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-DP-10 | M | After the checks pass, a push to `dev` deploys `voice-agent-dev` and a push to `main` deploys `voice-agent`. The deploy job `needs` the checks job, so a red build never deploys (NFR-BE-13). | A push with a failing test produces no new Cloud Run revision. |
| FR-DP-11 | M | The runner builds the image, not Cloud Build: it downloads the DuckDB file from the private bucket as `github-deployer`, runs `docker build` (the Dockerfile verifies the SHA-256, FR-BE-41), pushes to the Artifact Registry repo `voice-agent`, then runs `gcloud run deploy --image`. `gcloud run deploy --source` is not used. | Workflow review; a wrong checksum fails the build before any push. |
| FR-DP-12 | M | Images are tagged with the git commit SHA, never only `latest`, so any revision can be traced to a commit and redeployed. | Image tag in Artifact Registry equals the commit SHA. |
| FR-DP-13 | M | The runner authenticates to GCP with Workload Identity Federation (`google-github-actions/auth`, `id-token: write`). No service account key exists anywhere. | The workflow runs; `gh secret list` shows no GCP key. |
| FR-DP-14 | M | Service settings at deploy: region `europe-west1`, min instances 0. Max instances 3 for prod and 1 for dev. Each service runs as the service account `voice-agent-runtime` (FR-DP-30). | `gcloud run services describe`. |
| FR-DP-15 | M | The service has a startup probe on `GET /health`. A revision that fails it never receives traffic, so the previous revision keeps serving. | Manual drill: deploy a build whose `/health` fails; traffic stays on the old revision. |
| FR-DP-16 | M | After deploying, the workflow calls `/health` on the service URL and fails the run if it does not return 200 within 60 s. | Workflow review; the drill in FR-DP-15. |
| FR-DP-17 | S | Rollback: a manually started workflow (`workflow_dispatch`) takes a commit SHA and redeploys that image. | Run it once against dev. |
| FR-DP-18 | M | Dev and prod use the same image build process. They differ only in config values (FR-DP-31..33). | Review. |

## Secrets, identity and config

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-DP-30 | M | The runtime service account `voice-agent-runtime` has only `secretmanager.secretAccessor` on the named secrets. It has no access to the data bucket (the container never reads it). Both services run as it. | IAM policy review. |
| FR-DP-31 | M | Keys live in Secret Manager only: `GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, and `ANSWER_SIGNING_KEY` if FR-ST-16 is built. Francisco creates them by hand once; CI never sees the values. They are injected as environment variables with `--set-secrets` using the `latest` version, so rotating a key is a new secret version plus a new revision. The same secrets serve dev and prod. | Test that no log line or response contains a key (NFR-BE-4); no key in workflow files. |
| FR-DP-32 | M | CORS origins come from one config value, `ALLOWED_ORIGINS` (FR-BE-6). Prod lists the production site only. Dev lists the dev preview URL and `http://localhost:5173`. Prod never lists localhost. | Test per service config: allowed origin passes, others do not. |
| FR-DP-33 | M | Dev is cheaper to abuse than to protect, so its limits are lower: smaller daily caps and TTS character budget than prod. The numbers are config values set at implementation. Dev shares the ElevenLabs credits and the $10 spend cap with prod. | Config review. |
| FR-DP-34 | M | Local development needs no cloud services except the data file: frontend on `localhost:5173`, backend on `localhost:8000`, keys from `.env`. | Documented in the README; runs from a clean clone. |

## Frontend hosting

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-DP-40 | M | Vercel's own GitHub integration builds the frontend (root directory `frontend/`). The production branch is `main`; `dev` gets a stable preview URL. Preview builds of every other branch are turned off. | Vercel project settings review. |
| FR-DP-41 | M | `VITE_API_URL` is set per environment: Production points to the prod service, Preview points to the dev service (FR-FE-60). | Open each site; its network calls go to the matching service. |
| FR-DP-42 | M | Production reaches Vercel only after a pull request passed the checks (FR-DP-2; by convention until the repo is public, because Vercel builds any push to `main`); Vercel's own build is not gated separately. The `dev` preview is not gated by the checks. It is the dev environment. | Review. |
| FR-DP-43 | M | Audio and long streams never pass through Vercel functions (CLAUDE.md rule); the frontend is static files. | The Vercel project has no `api/` directory or functions. |
| FR-DP-44 | M | No custom domain in v1: the production site uses its `*.vercel.app` URL. A custom domain comes later; adding it means one more entry in prod `ALLOWED_ORIGINS`. | Decision recorded; revisit before applying. |

## Operations

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-DP-50 | M | Monitoring is Cloud Run's built-in logs and metrics, plus one uptime check on the prod `/health` that emails Francisco on failure. No external monitoring service. | Stop the service; the email arrives. |
| FR-DP-51 | M | Budget alerts at 50% and 90% of the $10 enforced cap (SETUP.md §2.2). | Budget settings review. |
| FR-DP-52 | M | A written release checklist runs before the link is shared: spend cap not close and project active; ElevenLabs credits left; prod `/health` returns 200; one spoken question works from the prod site; ElevenLabs call from Cloud Run not blocked (to-do item); `git log -p -- .env` empty; repo secret scan clean; the latest holdout eval result is at or above target, or the shortfall is stated in the README (FR-EV-34). | Checklist lives in the README or `SETUP.md`; ticked before sharing. |
| FR-DP-53 | M | Roles for `github-deployer` are tightened: remove `storage.admin` and `cloudbuild.builds.editor`; `storage.objectViewer` on the data bucket only; `iam.serviceAccountUser` on `voice-agent-runtime` only; keep `run.admin` and `artifactregistry.writer`; remove `secretmanager.secretAccessor` unless the first deploy shows it is needed. | `gcloud projects get-iam-policy`; the first workflow run still succeeds. |
| FR-DP-54 | M | Artifact Registry keeps the last 3 images per service (cleanup policy), because each image carries the 201 MiB data file. | Policy visible in the repo settings. |

## Not in v1

A staging environment beyond dev, blue-green or canary releases, infrastructure as code (Terraform), a load balancer, a custom domain for the backend, external monitoring or error tracking.
