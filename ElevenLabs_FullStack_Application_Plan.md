# ElevenLabs — Full-Stack Engineer: Application Plan

*Prepared 7 Oct 2026 · Francisco Pinto*

**Summary:** The role doesn't ask for years of experience. It asks for proof that you can build: Python, TypeScript/React, system design, and a portfolio. You have the analytical and system-building background but nothing public to show yet. The plan is to build one deployed voice app on ElevenLabs' own API in about two weekends, then apply with it as the centrepiece.

---

## 1. The role

[Job posting](https://elevenlabs.io/careers/6a530871-b6c6-4783-ac6b-69cc3b084192/full-stack-engineer)

| | |
|---|---|
| Team | Engineering & Product |
| Location | Remote (global); optional offices in London, New York, San Francisco, Warsaw |
| Backend | Python |
| Frontend | TypeScript, React |
| Infrastructure | Cloud |

**What you'd do**

- Build and maintain products on top of their voice models, used by millions of people.
- Own features end to end, front end and back end.
- Work with Growth and Sales teams on customer and internal workflows.
- Possibly: build proofs of concept with partner customers, add product features and third-party integrations, scale infrastructure, and process large datasets for training voice models.

**Must-haves**

1. Proficiency in Python
2. Web development with TypeScript and React
3. Understanding of system design, APIs, cloud infrastructure, storage and data structures
4. **A portfolio showing problem-solving ability (projects, designs or GitHub)**

**Nice-to-haves:** test design, security awareness.

> Nothing in the posting mentions years of experience or a degree. Requirement 4 is the gate: they want to see things you've built.

---

## 2. What they're likely looking for (reading between the lines)

This is my interpretation of the posting and of how fast-growing AI product companies tend to hire, not something ElevenLabs states.

| Signal | Why it matters here | How to show it |
|---|---|---|
| **You ship end to end** | "Own features end to end" means no hand-offs. One person takes a feature from idea to production. | A deployed app with a live link, not a notebook or a half-finished repo. |
| **Product sense** | Features are judged by users, not by elegant code. | Clear UX decisions, explained in the README ("I streamed audio because waiting 3 s felt broken"). |
| **Curiosity about their product** | Engineers who use the product build better features and ramp up faster. | Build *with* their API. Have opinions on latency, voices, how Scribe handles accents. |
| **Engineering judgement** | System design is a must-have. | An architecture diagram, written trade-offs, error handling, tests. |
| **Speed with quality** | A small company that moves fast. | A tight scope done well beats a big scope done badly. Measure latency and cost. |
| **Comfort with data** | "Processing large-scale datasets" is in scope. | This is your edge: SQL, PySpark, pipelines. Use it. |
| **Working with non-engineers** | Growth and Sales collaboration, partner proofs of concept. | Consulting is exactly this. Turning vague client asks into shipped tools is a direct match. |

### Where you stand

| Requirement | Today | After the project |
|---|---|---|
| Python | ✅ Daily use (pandas, PySpark, Gurobi) | ✅ Plus a production-style FastAPI service |
| TypeScript / React | ❌ Nothing to show | ✅ A deployed front end |
| System design, APIs, cloud | 🟡 Real experience (optimiser on a compute cluster, Redshift) but described as analytics | ✅ An architecture you can draw and defend |
| Portfolio | ❌ None | ✅ Public repo, live demo, video |
| Tests / security | 🟡 | ✅ Test suite, read-only SQL sandbox, keys kept on the server |
| Working with clients and stakeholders | ✅ Strong (consulting) | ✅ |

Your story for this role: **"I've spent three years turning ambiguous business problems into working decision tools for clients. Now I build the full product myself, and here's one built on your API."**

---

## 3. Why this app makes sense

**The idea: "Talk to your data," a voice analytics agent.** You ask a question out loud, an LLM agent writes and runs SQL on a dataset, and the app answers out loud with a chart on screen.

1. **It uses ElevenLabs' own product.** Speech-to-text going in and text-to-speech coming out, so you can talk about their API from experience in the interview.
2. **It covers every must-have in one project:**
   - Python backend
   - TypeScript/React front end
   - APIs and system design
   - cloud deployment
   - tests and security
3. **It builds on what you already know.** Data, SQL, pricing, decision tools. You can defend every design choice in depth. A generic to-do app or chatbot copy would make you look like everyone else.
4. **It matches what they build:** voice in, intelligence in the middle, voice out. That's the shape of ElevenLabs' agent products and of the partner proofs of concept the posting mentions.
5. **It also serves your other two applications:**
   - **ElevenLabs Data Scientist:** SQL, metric definitions, and your own usage analytics inside the app.
   - **Renesas Applied AI Engineer:** tool-calling, an agent loop, an evaluation pipeline, and cost and speed benchmarks.
6. **It fits your time.** Two weekends plus evenings, because the scope is deliberately small.

**Risk to manage:** "chat with your data" is a common demo. You stand out through finish quality (streaming voice, clear UX), measurement (an evaluation set with real numbers), and a written explanation of the trade-offs. A wider feature list won't do it.

---

## 4. What the app should include

### 4.1 Must-have (version 1, what you apply with)

**User experience**

- [ ] A **push-to-talk mic button**, plus a text box as a fallback
- [ ] A **live transcript** of the question, shown as soon as it's transcribed
- [ ] The **spoken answer streamed** back, so audio starts within about 1–2 s of the answer being ready
- [ ] The **answer on screen**: one-sentence answer, a chart (bar or line) or a small table, and a "show SQL" toggle
- [ ] **Example questions** on the empty screen, so a reviewer can try it in 5 seconds
- [ ] **Clear error states:** mic blocked, question not understood, query failed

**Backend (Python, FastAPI)**

- [ ] `POST /api/transcribe`: audio in, sent to ElevenLabs speech-to-text, text out
- [ ] `POST /api/ask`: question in, through the agent loop, out comes `{answer, sql, rows, chart_spec}`
- [ ] `POST /api/speak`: text in, sent to ElevenLabs text-to-speech, streamed audio out
- [ ] **An agent with tools:**
  - `describe_schema`
  - `run_sql`
  - `final_answer`, including what kind of chart to draw
  - a maximum number of steps, with a retry when the SQL fails
- [ ] **A safe SQL sandbox:**
  - read-only database connection (a cursor per request)
  - SELECT/WITH queries only
  - `enable_external_access=false` and a locked configuration, so `read_csv('/etc/...')` and similar are blocked
  - row limit and timeout
- [ ] **API keys kept on the server only.** The browser never sees ElevenLabs or LLM keys.

**Data**

- [ ] A **public football dataset** (Transfermarkt datasets, all 12 tables), with:
  - clubs, players, games, appearances, player valuations and transfers (proposed v1 tables)
  - a schema catalog describing every table and column for the agent
- Why this dataset: current, public, several joinable tables, natural to speak about, and it contains **no client data** (keep it that way). Replaced the synthetic rent-a-car idea on 7 Oct 2026; see `docs/backend/functional.md` FR-BE-40..46.

**Quality**

- [ ] **An evaluation set:** 50-60 questions (raised from about 30 on 10 Oct 2026, so the accuracy figure means something), tagged by type, each with a *reference SQL query*. The runner compares the agent's result with the reference result and reports **accuracy, median/95th-percentile speed and cost per question**. Put the table in the README.
- [ ] **Tests (pytest):**
  - the SQL sandbox rejects writes
  - the agent loop runs against a fake LLM
  - every reference query in the evaluation set runs
  - API contract tests
- [ ] **Deployment:** front end on Vercel (Hobby tier, non-commercial), backend as a single Docker container on Google Cloud Run (scale-to-zero, free tier), with a public URL
  - The browser calls the backend directly, with a CORS allowlist for the Vercel domain. Don't route audio or long streams through Vercel functions (body-size and timeout limits).
  - Add a Dockerfile and a GitHub Actions pipeline that runs the tests and deploys.
  - Test ElevenLabs from the deployed environment early: free accounts have been flagged when calls come from datacenter IPs.
- [ ] **Abuse protection for the public demo:** per-IP rate limit, a cap on characters per request, and cached TTS for the example questions

**Presentation**

- [ ] **README:**
  - ~~60–90 s demo video at the top~~ (on hold, 10 Oct 2026; see `docs/evals/functional.md`)
  - live link
  - architecture diagram
  - evaluation results
  - design trade-offs
  - what you'd do next
- [ ] **A clean commit history.** Reviewers do look at it.

### 4.2 Nice-to-have (version 2, only after you've applied)

- **Conversation memory** for follow-ups ("and for SUVs only?")
- **Speed breakdown per stage**: speech-to-text, LLM, SQL, text-to-speech. Show it in the UI and discuss it in interviews. (Moved to version 1 on 10 Oct 2026: FR-FE-27.)
- **Usage analytics**: log questions, success rate and retries, plus a small funnel or retention page. Good material for the Data Science role.
- **Comparing models or prompts** on the evaluation set, as a table of accuracy against cost. Good for Renesas.
- **Upload your own CSV** and ask questions about it
- **ElevenLabs Agents platform version**: rebuild the voice loop on their agent product and compare it with your custom pipeline. A strong interview topic.

### 4.3 Explicitly out of scope

User accounts, payments, multi-tenancy, mobile apps, fine-tuning. They add time and say nothing new.

---

## 5. Architecture

```
 Browser (React + TypeScript, Vite)
   │  mic audio / text            ▲ streamed audio, answer, chart
   ▼                              │
 FastAPI backend (Python) ────────┘
   ├── /transcribe ──► ElevenLabs speech-to-text
   ├── /ask ───────► Agent loop (LLM with tool-calling)
   │                    ├── describe_schema
   │                    ├── run_sql ──► DuckDB (read-only, Transfermarkt football data)
   │                    └── final_answer {text, sql, chart_spec}
   └── /speak ─────► ElevenLabs text-to-speech (streaming)

 evals/ ── 50-60 questions + reference SQL ──► accuracy · speed · cost table
 tests/ ── sandbox safety · agent loop (fake LLM) · API contracts
```

**Suggested stack:** FastAPI, DuckDB, a hand-written agent loop on the Gemini SDK (behind a provider interface), httpx for ElevenLabs calls, pytest. React + TypeScript (Vite) with Recharts on the front end.

---

## 6. Build plan

| When | Deliverable |
|---|---|
| **Weekend 1** | Dataset script, DuckDB, FastAPI `/ask` with the agent working through **text only**, evaluation set and runner, first tests |
| **Weeknights** | Fix the failures the evaluation set shows, SQL sandbox hardening, README draft |
| **Weekend 2** | React/TS front end, mic, ElevenLabs speech-to-text and text-to-speech streaming, deployment |
| **Final evenings** | Architecture diagram (demo video on hold), evaluation table in the README, final pass on the repo |
| **Then** | **Apply.** Don't hold it back to polish. |

**Rule:** understand every line. Using AI coding tools to move fast is fine and expected, but the interview will dig into your design choices.

---

## 7. The application itself

1. **CV (Full-Stack version):**
   - put the project and its links at the top
   - rewrite the LTP bullets as things you *built and ran* ("Built and deployed a 3-stage MILP pricing engine (Python, Gurobi) on a multi-node compute cluster…")
   - list Python and TypeScript/React first among your skills
2. **Short letter or application note (~150 words):**
   - what you built on their API
   - one thing you learned about it (for example, where the latency goes)
   - why consulting experience helps with partner proofs of concept and Growth/Sales work
3. **Links:** live demo · GitHub repo · LinkedIn (demo video on hold).
4. **Interview prep:**
   - walk through the architecture in 3 minutes
   - explain two trade-offs you made and one you'd change
   - present your evaluation results and what failed
   - answer "how would this scale to 1M users?"

---

## 8. Open decisions

- **LLM provider for the agent (decided):** Gemini Flash on Google's free tier (AI Studio key, no card) for development and eval runs, behind a thin provider interface. Groq's free tier is the fallback. Anthropic and OpenAI have no free API tier; a $5–10 prepaid balance with a spend cap (for example Haiku 4.5) is the option for a reliable live demo. Run the eval on 2–3 models and publish the accuracy/cost table.
- **Data store (decided):** a DuckDB file, read-only, built in the Docker build from a pinned, checksummed snapshot of the Transfermarkt datasets (upstream file is 210 MB; copy kept in a private bucket, see FR-BE-41 in `docs/backend/functional.md`). Each replica is stateless with its own copy. For mutable or large data the next step is Parquet on object storage, MotherDuck, Postgres or ClickHouse. For the "1M users" question, the bottlenecks are LLM throughput and TTS cost and concurrency, not DuckDB.
- **ElevenLabs key (decided):** the free tier includes API access (about 10k credits/month, low concurrency, no commercial license, no card), which is fine for a portfolio. Risks: free accounts can be blocked from datacenter IPs (the Starter plan at about $5/month fixes that), and a public demo can burn the quota (rate limit and cache).
- **Hosting (decided):** Google Cloud Run for the backend, Vercel for the frontend. Render's free tier sleeps after 15 minutes (30–60 s cold starts) and Fly.io no longer has a real free tier; both are fallbacks. No Kubernetes or other orchestrator is needed for one stateless container.
- **Dataset (decided 7 Oct 2026):** Transfermarkt football data (dcaribou/transfermarkt-datasets, CC0 on the repo, snapshot to 6 July 2026). Rejected: synthetic rent-a-car, NYC taxi (2 tables), hotel bookings (2015–17 data).
- **Whether to apply to both ElevenLabs roles:** reasonable. Apply to Data Scientist now and Full-Stack once the app is live.
