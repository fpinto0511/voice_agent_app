# Non-functional requirements: evals

How well, how repeatable, how honest. Functional behaviour is in `functional.md`. The accuracy, latency and cost targets themselves are NFR-BE-1..3 in `docs/backend/non-functional.md`.

Status: interviewed 10 Oct 2026. Waiting for Francisco's review.

| ID | Pri | Requirement | How verified |
|---|---|---|---|
| NFR-EV-1 | M | **Honest reporting:** targets missed are published with the number. The headline figure is the holdout figure, shown next to the tuning figure. Failures are listed by reason (FR-EV-24). | README review against the results file. |
| NFR-EV-2 | M | **Repeatable:** a results file records the commit SHA, snapshot date and checksum, model ID, prompt version, temperature (0) and run number. Re-running the same commit on the same snapshot gives results within the spread reported for the default model (FR-EV-22). | Test on the file content; three runs compared. |
| NFR-EV-3 | M | **No judge, no extra spend:** scoring uses only DuckDB results and string/number checks. The only spend is the model under test; with free models that is zero. | Review of the scorer. |
| NFR-EV-4 | M | **Cost figures:** equivalent paid price = tokens × a committed price table with its date. Prices are checked against the providers' current pages when the table is written. | Review of the table. |
| NFR-EV-5 | M | **Latency figures:** measured per question as agent time (LLM, SQL, total), excluding throttle waits (FR-EV-23). p50 and p95 per model. These are agent times, not the full request path through the network. | Test on the timing record. |
| NFR-EV-6 | M | **Run time:** a full run of one model finishes in 30 minutes or less on the free tier (first guess, tuned from the first run; published even if missed). | One measured run. |
| NFR-EV-7 | M | **Secrets:** the runner reads keys from the environment and never writes them, or request headers, into results or logs. | Extends the NFR-BE-4 test to the results files. |
| NFR-EV-8 | M | **Offline tests:** scorer, schema and reference-SQL tests need no network and no keys (NFR-BE-7). Only the runner itself calls providers. | CI with network disabled. |
| NFR-EV-9 | M | **Public data only:** questions, reference SQL and results contain only public football data (CLAUDE.md rules). | Review. |
| NFR-EV-10 | S | **Readability:** the runner and scorer are plain functions that can be read in an interview in one sitting (CLAUDE.md: simple, explainable code). | Review. |
