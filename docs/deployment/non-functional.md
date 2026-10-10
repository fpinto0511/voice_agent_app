# Non-functional requirements: deployment

How well, how fast, how safely. Functional behaviour is in `functional.md`.

Status: interviewed 10 Oct 2026.

| ID | Pri | Requirement | How verified |
|---|---|---|---|
| NFR-DP-1 | M | **No long-lived credentials:** GitHub holds no GCP key. Workload Identity Federation only, restricted to `fpinto0511/voice_agent_app`. | `gh secret list`; provider condition review. |
| NFR-DP-2 | M | **Least privilege:** the deployer and runtime accounts have only the roles listed in FR-DP-30 and FR-DP-53. | IAM policy review after the first successful deploy. |
| NFR-DP-3 | M | **Secrets stay out of logs and images:** workflow logs, container logs and the image contain no key values. | Search workflow logs and `docker history`; extends the NFR-BE-4 test. |
| NFR-DP-4 | M | **Traceability:** every running revision maps to one git commit through its image tag. | `gcloud run revisions list` against `git log`. |
| NFR-DP-5 | M | **Reproducibility:** pinned base image version, pinned dependencies (NFR-BE-8), pinned data snapshot by checksum. | Build twice, compare. |
| NFR-DP-6 | M | **Deploy time:** merge to live in ≤ 10 min (first guess, tuned from the first runs; published even if missed). | Time of a workflow run. |
| NFR-DP-7 | M | **Cold start:** the first request to prod after idle completes within 10 s (NFR-BE-10). The image holds a 201 MiB file, so this is measured on the deployed service, not assumed. | One measured run, recorded in the README. |
| NFR-DP-8 | M | **Cost:** min instances 0 everywhere, max 3 (prod) and 1 (dev), $10 enforced cap, image cleanup (FR-DP-54). Idle cost is about zero. | Billing report after the first week. |
| NFR-DP-9 | M | **CI budget:** the checks finish in ≤ 5 min with dependency caching, within the GitHub Actions free minutes (2,000 a month while the repo is private; unlimited once public). | Workflow run time. |
| NFR-DP-10 | M | **Region:** Cloud Run, Artifact Registry and the bucket are all in `europe-west1`. | Resource review. |
| NFR-DP-11 | M | **Repeatable setup:** every one-time GCP and GitHub step is written in `SETUP.md` as a command or a named console path, so the project can be rebuilt in a fresh GCP project. | Review. |

## Open risks and unknowns

1. **WIF is untested.** The login from GitHub Actions only runs for the first time at the first workflow. Deploy the skeleton with `/health` early (build step 1).
2. **ElevenLabs free-tier IP block.** Cloud Run IPs may be flagged (see `docs/streaming/non-functional.md`). Test from the dev service as soon as `/speak` exists.
3. **Dev shares credits and the spend cap with prod.** A busy dev session can use up credits meant for the demo; the lower dev limits (FR-DP-33) reduce but do not remove this.
4. **Image size and cold start.** A 201 MiB data file in the image may push cold starts near the 10 s target. Fallback: reading the file from a mounted bucket volume, or a minimum of 1 instance (small cost).
5. **Vercel Hobby is non-commercial.** Fine for a portfolio piece; revisit if the app is ever used commercially.
6. **Dev preview is not gated by the checks (FR-DP-42).** Acceptable because it is the dev environment.
7. **Private repo until applying.** Scan the history for secrets before making it public (`SETUP.md` §1).
