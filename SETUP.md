# Setup: accounts, keys and Google Cloud

Status as of 7 Oct 2026. Free-tier limits change, so check each provider's pricing page.

## 1. Accounts and keys

| Account | When | Needed from it | Status |
|---|---|---|---|
| GitHub | Now | Repo `https://github.com/fpinto0511/voice_agent_app` (branch `main`) | Done |
| Google AI Studio (Gemini) | Weekend 1 | `GEMINI_API_KEY` (free, no card) | Done |
| ElevenLabs | Weekend 2 | `ELEVENLABS_API_KEY` (free tier includes API access) | Done |
| Vercel | Weekend 2 | Sign in with GitHub, no key | Connected |
| Google Cloud | Weekend 2 | Project ID, region, billing enabled | Done (see section 4) |
| Groq (optional) | Later | `GROQ_API_KEY` | Not needed yet |
| Anthropic or OpenAI (optional) | Later | `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`, prepaid $5–10 with a spend cap | Not needed yet |

### Handling keys

- Keys live in a local `.env` file, never in chat and never in git.
- `.gitignore` excludes `.env`, `.env.*` (except `.env.example`) and `*.duckdb`.
- Production secrets go in Secret Manager only (FR-DP-31), created by hand once and injected into Cloud Run as environment variables. Never plain-text env vars.
- Keep the repo private until you apply, then make it public. Before that, check that no secret was ever committed (`git log -p -- .env` should show nothing).

## 2. Google Cloud setup

### 2.1 Project and billing

1. Go to console.cloud.google.com, sign in and create a project (for example `voice-agent-app`). Note the **project ID**, which can differ from the name.
2. Enable billing (a card is required). Claim the free trial credit if offered. Expected cost at demo volume is near zero.

### 2.2 Spend protection

- A budget with alerts only sends emails. It does not stop spending.
- When creating the budget, tick the **enforced spend cap** option. Its text says enforced caps pause usage, including commitments such as CUDs and provisioned throughput. The commitment wording doesn't apply to this project.
- Cap: about $10. Alerts at about 50% and 90% of the cap.
- If the cap triggers, the demo goes down. Before sending the link to anyone, check the project is active and the cap isn't close.
- Enforcement can lag, so a small overshoot is possible.
- Extra layers in the app: Cloud Run **max instances 2–3**, **min instances 0**, per-IP rate limit, and a cap on characters per request.

### 2.3 Install the CLI (Windows)

Either:

- `winget install Google.CloudSDK`
- or the installer from cloud.google.com/sdk/docs/install (defaults are fine)

Then **fully quit and reopen VS Code** (and this Claude Code session) so the terminal picks up the new PATH. Opening a new terminal tab in the old session is not enough. Check with `gcloud --version`.

If it is still not found: sign out of Windows or reboot. As a check, run `where gcloud` in a fresh PowerShell window outside VS Code. If that works but VS Code doesn't, it is a PATH inheritance problem.

### 2.4 Log in and enable the APIs

Billing must be linked to the project first, or enabling the APIs fails.

```
gcloud auth login
gcloud config set project <PROJECT_ID>
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com
```

To check: `gcloud services list --enabled`.

What each API is for. The deploy flow is source → Cloud Build → image in Artifact Registry → Cloud Run, with secrets injected from Secret Manager.

| API | Purpose |
|---|---|
| Cloud Run | Hosts the backend as a container. Scales to zero when idle, so cost at demo volume is near zero. |
| Artifact Registry | Stores the built Docker images. Cloud Run pulls the image from here on deploy. |
| Cloud Build | Builds the container image from source and pushes it to Artifact Registry, so Docker isn't needed locally. |
| Secret Manager | Stores production secrets (`GEMINI_API_KEY`, `ELEVENLABS_API_KEY`). Cloud Run reads them at runtime, so they stay out of git and out of the image. |

The gcloud defaults (`project`, `run/region`, `artifacts/location`) are set in `gcloud config`, so commands don't need `--project` or `--region` each time. Check with `gcloud config list`.

Without the CLI, use the console instead: **APIs & Services → Library**, then enable **Cloud Run Admin API**, **Artifact Registry API**, **Cloud Build API** and **Secret Manager API**. A button that says "Manage" means it is already enabled.

### 2.5 Region

Pick one region (for example `europe-west1`) and use it everywhere.

GCP has no global region setting. Each resource takes its own region, so using one region keeps latency low between Cloud Run and Artifact Registry and avoids cross-region image pulls. The gcloud defaults avoid repeating it:

```
gcloud config set run/region europe-west1
gcloud config set artifacts/location europe-west1
```

### 2.6 Artifact Registry repo

```
gcloud artifacts repositories create voice-agent --repository-format=docker --location=europe-west1
```

Purpose: the registry where CI pushes the app's Docker image, and where Cloud Run deploys it from. The repo is tied to its region at creation.

Note: `gcloud run deploy --source .` ignores this repo and uses its own `cloud-run-source-deploy` repo (created automatically on first use). Decided 10 Oct 2026 (FR-DP-11): the workflow builds and pushes images itself to `voice-agent`, so `--source` is not used.

Cleanup (FR-DP-54): each image carries the 201 MiB data file, so the repo keeps only the last 3 versions of each image. Each service pushes to its own image name (`voice-agent/voice-agent` and `voice-agent/voice-agent-dev`), so dev builds never count against prod's. The policy is `infra/artifact-cleanup-policy.json`:

```
gcloud artifacts repositories set-cleanup-policies voice-agent --location=europe-west1 --policy=infra/artifact-cleanup-policy.json
```

Add `--dry-run` first to log what would be deleted without deleting.

### 2.7 Cloud Run instance limits

Set at deploy time, because the services don't exist yet. Two services (FR-DP-10, FR-DP-14): `voice-agent` (prod, from `main`, max 3) and `voice-agent-dev` (from `dev`, max 1). The workflow deploys an image it built:

```
gcloud run deploy voice-agent --image <registry path>:<commit SHA> --region europe-west1 --min-instances 0 --max-instances 3 --service-account voice-agent-runtime@voiceagentapp-510914.iam.gserviceaccount.com
```

The `voice-agent-runtime` account and the secrets do not exist yet; they are created in the deployment build step (FR-DP-30, FR-DP-31).

- **min 0**: scales to zero when idle, so an idle demo costs nothing. The first request after idle is slower (cold start).
- **max 3**: caps how many containers run under load, which limits cost from traffic spikes or abuse. It works alongside the $10 spend cap in 2.2.

For an existing service, use `gcloud run services update voice-agent --min-instances 0 --max-instances 3`.

### 2.8 Deploy credentials for GitHub Actions (weekend 2)

**What WIF is needed for.** GitHub Actions runs on GitHub's machines, outside GCP, so it has no permission to deploy to Cloud Run, push images or read secrets. It needs some way to prove to GCP that it is allowed to. WIF is that way, and it is only needed for automated deploys from GitHub. Deploying by hand from your own machine uses `gcloud auth login` and doesn't need it.

- The usual alternative is a downloadable service account key stored as a GitHub secret. A key is a long-lived password: if it leaks (a log, a fork, a compromised action), anyone can use it until it is found and deleted.
- With **Workload Identity Federation** there is no key. At run time GitHub issues a short-lived OIDC token that states which repo the job runs in. GCP checks the token against the provider's condition, then exchanges it for temporary credentials of `github-deployer` that expire in about an hour. Nothing long-lived is stored anywhere.
- The repo restriction means only `fpinto0511/voice_agent_app` can get those credentials, so another repo can't deploy to this project.
- Result: a push to `main` can build and deploy automatically, with no secrets to rotate or leak.

What was created, and why:

| Resource | Purpose |
|---|---|
| Service account `github-deployer` | The identity GitHub Actions acts as when deploying. |
| Role `run.admin` | Create and update the Cloud Run service. |
| Role `artifactregistry.writer` | Push images to the `voice-agent` repo. |
| Role `cloudbuild.builds.editor` | Start and manage builds. |
| Role `iam.serviceAccountUser` | Deploy a service that runs as a service account (the Cloud Run runtime identity). |
| Role `secretmanager.secretAccessor` | Read secrets from Secret Manager. |
| Role `storage.admin` | Upload source for Cloud Build (it stages source in a Cloud Storage bucket). Broad, so tighten later. |
| Pool `github-pool` | The container for external identities trusted by this project. |
| Provider `github-provider` | Trusts GitHub's OIDC tokens. Its condition restricts it to `fpinto0511/voice_agent_app`, so no other repo can use it. |
| `workloadIdentityUser` binding | Lets identities from this repo (and only it) impersonate `github-deployer`. |
| GitHub variables `WIF_PROVIDER`, `WIF_SERVICE_ACCOUNT` | Tell the workflow which provider and service account to authenticate with. They are identifiers, not secrets, so they are variables, read as `vars.*`. |

The workflow needs `permissions: id-token: write` and the `google-github-actions/auth` step.

## 3. Google Cloud values (not secrets)

| Item | Value |
|---|---|
| Project ID | `voiceagentapp-510914` |
| Project number | `5321358321` |
| Region | `europe-west1` |
| Artifact Registry repo | `voice-agent` (Docker, `europe-west1`) |
| Deployer service account | `github-deployer@voiceagentapp-510914.iam.gserviceaccount.com` |
| WIF pool / provider | `github-pool` / `github-provider`, restricted to `fpinto0511/voice_agent_app` |

GitHub repo variables (Settings → Secrets and variables → Actions → Variables), read in workflows as `vars.*`:

- `WIF_PROVIDER` = `projects/5321358321/locations/global/workloadIdentityPools/github-pool/providers/github-provider`
- `WIF_SERVICE_ACCOUNT` = the deployer service account above

### Data bucket

The football dataset (one 201 MiB DuckDB file with all 12 tables) is kept in a private bucket. CI downloads it and the Dockerfile verifies its checksum (FR-BE-41). The running container never reads the bucket.

| Item | Value |
|---|---|
| Bucket | `gs://voiceagentapp-510914-data` (`europe-west1`, uniform access, public access prevented) |
| Object | `transfermarkt/2026-07-06/transfermarkt-datasets.duckdb` |
| SHA-256 | `ba1eff7337b8ca78cb533df0b6eba0d6fc58218e0767460f6770e0b37f5a2113` |
| Source | `https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb` (dcaribou/transfermarkt-datasets; upstream updates paused, data current to 6 July 2026) |

Created and uploaded on 7 Oct 2026:

```
gcloud storage buckets create gs://voiceagentapp-510914-data --location=europe-west1 --uniform-bucket-level-access --public-access-prevention
curl.exe -L -o $env:TEMP	m	ransfermarkt-datasets.duckdb <source URL>
Get-FileHash $env:TEMP	m	ransfermarkt-datasets.duckdb -Algorithm SHA256
gcloud storage cp $env:TEMP	m	ransfermarkt-datasets.duckdb gs://voiceagentapp-510914-data/transfermarkt/2026-07-06/transfermarkt-datasets.duckdb
```

To adopt a new snapshot: upload under a new dated path (never overwrite), record the new path and checksum in one commit, rerun the evals.

Still to do: grant `github-deployer` `roles/storage.objectViewer` on this bucket (it currently has the broader `storage.admin`), and verify the bucket copy by downloading it back and comparing the hash.

## 4. Vercel project and backend CORS

Set up on 10 Oct 2026 (FR-DP-40 to FR-DP-43). The frontend is static files; nothing runs in Vercel functions.

| Setting | Value |
|---|---|
| Project | `voice-agent-app` (team `me`, Hobby), imported from `fpinto0511/voice_agent_app` |
| Root Directory / preset | `frontend` / Vite (`npm run build`, output `dist`) |
| Node.js version | 22.x (matches `frontend/.nvmrc` and CI) |
| Production branch | `main`; production URL `https://voice-agent-app-psi.vercel.app` |
| `dev` preview | stable alias `https://voice-agent-app-git-dev-me-15cc.vercel.app` (Vercel's SSO login protects previews; only the owner can open it) |
| `VITE_API_URL` | Production: the `voice-agent` Cloud Run URL. Preview: the `voice-agent-dev` Cloud Run URL. No trailing slash, baked in at build time, so changing it needs a redeploy |
| Ignored Build Step | Custom, so only `main` and `dev` build (the Hobby plan cannot restrict Preview branch tracking): `[ "$VERCEL_GIT_COMMIT_REF" = "main" ] \|\| [ "$VERCEL_GIT_COMMIT_REF" = "dev" ] && exit 1 \|\| exit 0` (exit 1 builds, exit 0 skips; write the `\|\|` as `||` in the field) |

Backend CORS (`ALLOWED_ORIGINS`, FR-DP-32) is an environment variable on each Cloud Run service. The deploy step does not set it, so it should survive deploys (not yet confirmed: check after the next deploy of each service). Production never lists localhost.

```
gcloud run services update voice-agent --region europe-west1 --update-env-vars "ALLOWED_ORIGINS=https://voice-agent-app-psi.vercel.app"
gcloud run services update voice-agent-dev --region europe-west1 --update-env-vars "^@^ALLOWED_ORIGINS=https://voice-agent-app-git-dev-me-15cc.vercel.app,http://localhost:5173"
```

The `^@^` prefix changes the list separator, because the dev value contains a comma. Verified with a preflight request: an allowed origin gets `access-control-allow-origin`; any other origin gets a 400 with no such header.

## 4b. Run both locally

Two terminals, one browser. The browser calls the backend directly, so the backend must allow the page's origin.

1. `.env` (repo root, gitignored): `GEMINI_API_KEY`, `ELEVENLABS_API_KEY` and `ALLOWED_ORIGINS=http://localhost:5173`. An empty `ALLOWED_ORIGINS` allows no origin, and every call fails with a CORS error.
2. `frontend/.env.local`: copy `frontend/.env.example` (`VITE_API_URL=http://localhost:8000`).
3. Backend, from `backend/`: `uv run --env-file ../.env uvicorn app.main:app --port 8000`. It needs `backend/data/transfermarkt-datasets.duckdb` (section 3).
4. Frontend, from `frontend/`: `npm run dev`, then open http://localhost:5173.

Checked in the browser (11 Oct 2026): the page's `/health` warm-up gets 200, the preflight is allowed, a typed question streams over SSE, is answered with a chart, and the answer is spoken back (`/api/speak`). The microphone path (`/api/transcribe`) needs a real microphone and is not covered by this check.

`backend/tests/test_frontend_contract.py` reads the frontend's JSON fixtures and checks them against the backend's response keys, error codes and chart-spec rules, so the two sides cannot drift apart unnoticed.

## 5. Release checklist

Before the link is shared, run the deployment items in FR-DP-52 (`docs/deployment/functional.md`) and the frontend manual pass in [docs/frontend/release-checklist.md](docs/frontend/release-checklist.md): keyboard, NVDA and VoiceOver, 360 and 1280 px, reduced motion, real microphone and audio on each browser, colour-blind check, fonts. Write the date, browsers and devices in the release PR.

## 6. Status

- Done: APIs enabled, billing, spend cap, Artifact Registry repo, WIF and deployer roles, GitHub variables.
- Cloud Run min/max instances (0 / 3) are passed at deploy time, since the service doesn't exist yet.
- A first `gcloud run deploy --source .` failed because the repo has no app code or Dockerfile yet. `--source` deploys use their own `cloud-run-source-deploy` repo, not `voice-agent`.
- Not tested: the WIF login from GitHub Actions. It only gets exercised on the first workflow run.
- Deployment interviewed 10 Oct 2026 (`docs/deployment/`). To be changed from what is above: roles tightened per FR-DP-53 (`storage.admin` and `cloudbuild.builds.editor` removed), the `voice-agent-runtime` account, and Secret Manager secrets created by hand.
- Next: minimal backend with a Dockerfile and `/health`, secrets in Secret Manager, the deploy workflow.
