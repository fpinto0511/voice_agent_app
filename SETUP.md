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
- Production secrets go in Cloud Run env vars or Secret Manager.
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

Without the CLI, use the console instead: **APIs & Services → Library**, then enable **Cloud Run Admin API**, **Artifact Registry API**, **Cloud Build API** and **Secret Manager API**. A button that says "Manage" means it is already enabled.

### 2.5 Region

Pick one region (for example `europe-west1`) and use it everywhere.

### 2.6 Deploy credentials for GitHub Actions (weekend 2)

- Do not create a downloadable service account key.
- Use **Workload Identity Federation** between GitHub and GCP, which needs no long-lived key.
- Add any values GitHub Actions needs as repo secrets yourself, in the repo settings.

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

## 4. Status

- Done: APIs enabled, billing, spend cap, Artifact Registry repo, WIF and deployer roles, GitHub variables.
- Cloud Run min/max instances (0 / 3) are passed at deploy time, since the service doesn't exist yet.
- A first `gcloud run deploy --source .` failed because the repo has no app code or Dockerfile yet. `--source` deploys use their own `cloud-run-source-deploy` repo, not `voice-agent`.
- Not tested: the WIF login from GitHub Actions. It only gets exercised on the first workflow run.
- Next: minimal backend with a Dockerfile and `/health`, secrets in Secret Manager, the deploy workflow.
