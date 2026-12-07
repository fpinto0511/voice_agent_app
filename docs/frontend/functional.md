# Functional requirements: frontend

What the user sees and does. How it looks and is built: `non-functional.md` (tokens, base classes, tests). Shapes it consumes: `docs/api-contract.md`. Voice pipeline behaviour it relies on: `docs/streaming/functional.md` (FR-ST), which is not repeated here.

Status: interviewed in three rounds and settled 10 Oct 2026. Priority: **M** = must for v1, **S** = should, **C** = could.

Terms: **entry** = one question and its answer, shown as one item in the accordion. **status line** = the single line of text that says what the app is doing. **text path** = asking by typing or by clicking an example, which skips speech-to-text.

## Decisions behind these requirements

| Decision | Why | Alternative not taken |
|---|---|---|
| Mic plus a text box | Mic may be blocked or missing; `/ask` already takes text, so no backend work | Voice only: the only fallback would be example chips |
| Auto-ask after transcription, showing "You asked: ..." | Keeps the latency target (NFR-ST-1); a wrong transcript is visible, so the user can see why and ask again | Confirm and edit before asking: fixes mishearings but adds a tap and 1-3 s to every question |
| Stacked accordion: newest entry open, older ones collapsed and reopenable | Looks like a history without implying memory; the backend is single-turn | Replace the answer (loses history); chat-style list (invites follow-ups v1 cannot answer) |
| No memory between questions in v1 | Follow-ups ("and in 2024?") need history in the request, a prompt change and multi-turn evals; revisit after applying | Send the last 2-3 turns, or only the previous turn rewritten into a standalone question |
| A failed question becomes an entry with a Retry button | The message sits next to the question it belongs to | Banner or toast (detached from the question) |
| Refusals (`no_answer`, `off_topic`) are spoken like answers | A refusal that only appears as text feels broken to someone who asked out loud; the answers are short and the daily budget (FR-ST-13) bounds the cost | Text only for refusals (saves credits, goes quiet when the user is most confused) |
| Chat-style layout: entries run oldest to newest, the input bar is pinned at the bottom | The mic is always under the thumb on a phone, and it reads like asking and getting answers in turn | Input on top with the newest entry below it (no scrolling to the answer, but the mic can be a scroll away) |
| "Show data" on every chart entry | Gives screen-reader users the numbers, and lets a reviewer check the spoken figures against `rows`; the table component already exists | Answer sentence only (exact values by hover only) |
| `truncated: boolean` in the response | FR-BE-33 already said "flagged" but the contract had no field; the UI must not present 1,000 rows as the whole result | Say nothing and drop "flagged" from FR-BE-33 |

## Input

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-1 | M | The empty screen (the landing page) shows the app title and one line of what it does, the mic button, the text box, 4-6 example question chips, and a line of dataset stats that counts up on load (players, games, goals, transfers, from `datasetStats.json`, checked against the data file by a backend test). | Render test; data test for the stats. |
| FR-FE-2 | M | Clicking an example chip asks that question on the text path. The chips come from one config file and are copied from the eval set, so each is known to work. | Test: click calls `/ask` with the chip text and never `/transcribe`. |
| FR-FE-3 | M | The mic button is a toggle: click to start recording, click to stop. States: idle, asking for permission, recording (with the 15 s countdown, FR-ST-1), transcribing. | Test per state. |
| FR-FE-4 | M | The text box submits on Enter or the Ask button, accepts at most 300 characters (a counter appears near the limit), and cannot submit empty text. | Test. |
| FR-FE-5 | M | While a question is in progress (recording, transcribing or waiting for `/ask`), the mic, text box and chips are disabled. One question at a time. The text box, the mic and the Ask button are made read-only / `aria-disabled` rather than `disabled`, so keyboard focus stays where it was (the chips are removed from the screen once the first question starts, so they stay `disabled`). | Test. |
| FR-FE-6 | M | If the mic is blocked, missing, or `MediaRecorder` is unsupported, the mic button is disabled with a short reason ("Microphone blocked: type your question instead") and the text box takes focus. Only `NotAllowedError`, `SecurityError` and `NotFoundError` block; other start failures show "Couldn't start the microphone, try again" and the next click retries. | Test with the permission denied. |
| FR-FE-7 | M | After transcription the app shows "You asked: ..." with the text and calls `/ask` at once. It never calls `/ask` with empty text (FR-ST-3). | Test. |
| FR-FE-8 | M | `no_speech` and `stt_unavailable` happen before any question exists, so they show as an inline message under the input ("I didn't catch that, try again" / "I couldn't process the audio, try typing"), not as an entry. | Test per code. |

## While it works

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-10 | M | One status line shows the current step: "Listening...", "Transcribing...", then from the stream's stage names `thinking` "Thinking...", `reading_schema` "Looking at the data...", `running_query` "Running a query...", `retrying_query` "That didn't work, trying another way...", `writing_answer` "Writing the answer...". Labels live in the frontend; the server sends only stage names (FR-ST-22). An unknown stage keeps the previous label. | Test: each stage shows its label; unknown stage does not crash. |
| FR-FE-11 | M | On load, the page calls `GET /health` and ignores the result, to wake the backend. | Test: one call on mount; a failure shows nothing. |
| FR-FE-12 | M | If no stream event arrives within 4 s of sending `/ask`, the status line reads "Starting up, one moment...". | Test with fake timers. |

## The answer

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-20 | M | An entry shows: the question, the answer sentence (serif, large), the chart or table from `chart_spec`, a "Show SQL" toggle (closed by default, SQL in a monospace block), a "Show data" toggle (FR-FE-25), and a replay button for the audio. | Render test with a fixture result. |
| FR-FE-21 | M | `bar`: vertical bars, grouped when `series` is set; with one `y` column and no `series`, each bar takes the next `--chart-n` colour, every x label is shown (tilted to fit), and the y axis writes large numbers compactly ("200M"). `line`: one line per series. Colours and line styles follow `non-functional.md`. `value`: the single number large in the serif face with `title` as its label. `table`: every row in a table 10 rows tall; the rest scroll inside it under a header that stays in view. Column names read as headers ("market_value_in_eur" becomes "Market value (EUR)"), and columns of numbers are right-aligned. | One render test per type, including `series`. |
| FR-FE-22 | M | When `truncated` is true, a note reads "Showing the first 1,000 rows" next to the chart or table. | Test. |
| FR-FE-23 | M | `no_answer` and `off_topic` show the answer sentence as a normal entry: no chart, no SQL toggle. They are spoken like any answer. | Test. |
| FR-FE-24 | M | The frontend draws `chart_spec` as received and never recomputes or re-fetches data; `rows` are the source (FR-BE-18). If a chart spec arrives that it cannot draw, it shows the table. | Test with an unknown `type`. |
| FR-FE-25 | M | Entries drawn as `bar`, `line` or `value` have a "Show data" toggle (closed by default) that shows the `rows` in that same scrolling table. `table` entries already show their data and have no toggle. | Test: toggle shows the rows of the fixture. |
| FR-FE-26 | M | With `series`, every line or bar group (series values × `y` columns, at most 12) is drawn in one chart with the full x axis; there are no small multiples. Colour follows the series value (the six `--chart-n` colours); dash follows the `y` column, or, with one `y` column, the group of six series (series 7 to 12 repeat the colours but are dashed), so 12 lines stay apart. Lines are named at their end for 6 lines or fewer; above that the legend and the hover tooltip name them. More than 12 does not reach the frontend (the backend sends a table), and if it does the frontend draws the table. Hovering a bar or a line point on any bar or line chart shows a tooltip: the x label, then one row per series with its swatch (colour and dash, or fill), name and value, formatted like the table. The legend under a chart (lines, bars, one or several columns) is a row of buttons, one per line, each with its swatch: pressing one hides that line (it leaves the plot, the tooltip and the y range, and keeps its colour) and pressing it again shows it; a hidden name is dimmed and struck through, and the user may hide them all (an empty plot, the legend stays). Pointing at a legend item or a line, or tabbing to a legend item, draws that line heavier and dims the others. The chart is taller with more lines: 280 px up to 4 lines, then 12 px more per line, at most 460 px. | Tests: grouping, colour and dash rules at 6, 7, 12 and 13 series, end labels at 6/7, tooltip content and swatches on hover, hide and show (mouse and keyboard, y range, tooltip, all hidden), focus dimming, height by line count. Manual: hover and legend on a real browser. |
| FR-FE-27 | M | Each answered entry shows one muted line of timings, for example "Heard in 0.9 s · Answered in 2.4 s · Audio after 4.1 s". "Heard" is the `/transcribe` time from its `Server-Timing` header (left out on the text path); "Answered" is `result.timings.total_ms`; "Audio after" is measured in the browser from the moment recording stopped (or the question was sent) to the first audio playing. A missing number is left out, never shown as zero. | Test: the line built from fixtures for the voice path, the text path and an entry without audio. |
## History (accordion)

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-30 | M | Each question creates an entry. When a new entry starts, it opens and the others collapse. Any entry can be reopened or collapsed by clicking it, independently of the others. | Test. |
| FR-FE-31 | M | A collapsed entry shows the question, a one-line preview of the answer, and its status (answered, failed). | Test. |
| FR-FE-32 | M | History lives in the page's memory only and is gone after a reload. At most 20 entries are kept; the oldest is dropped (results can hold 1,000 rows each). | Test: the 21st entry drops the first. |
| FR-FE-33 | M | The text box placeholder says each question stands alone ("Ask a new question about football data"). No wording suggests follow-ups. On the landing page the example questions are also typed out over the empty box, one after another, as a decorative overlay (`aria-hidden`); the real placeholder stays in the DOM and the accessible name is "Your question". The typing stops under reduced motion, while the box has focus, once something is typed and while a question runs. | Review; hook and component tests. |

## Audio

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-40 | M | The audio element is created, or unlocked, inside the click handler of the mic, Ask or chip button, so Safari and iPhone allow the later playback. | Manual on iPhone (NFR-ST-8). |
| FR-FE-41 | M | `/speak` is called as soon as `result` arrives, in parallel with drawing the text and chart (FR-ST-27). It sends `{text, signature}`, using the `signature` from `result` when there is one; the entry keeps it for replays (FR-FE-42). Playback and fallback follow FR-ST-11. | Test: `/speak` is called before the chart finishes rendering. |
| FR-FE-42 | M | Starting a new question stops any audio that is playing. The replay button in an entry calls `/speak` again (a cache hit when possible). | Test. |
| FR-FE-43 | M | On `tts_unavailable`, `invalid_signature` or a playback error, the entry keeps its text and chart and shows "Voice unavailable" with a replay button (FR-ST-15). It is not treated as a failed question. | Test. |
| FR-FE-44 | S | While an entry's audio is loading or playing, the Replay button turns into a Stop button (same element, so keyboard focus stays on it) and stops it. The text and chart stay, the audio returns to idle and the button reads Replay again. | Test: click stops audio and Replay still works. |

## Failures

A failure of a question that exists becomes an entry in the failed state: the question, a plain message, and a **Retry** button. Retry is manual, never automatic (FR-ST-26). It asks the same question again as a new request and updates the same entry (back to pending), instead of adding a new one.

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-50 | M | Messages by code: `rate_limited` "You're asking too fast. Wait a minute and try again."; `daily_cap_reached` the server's own message; `llm_unavailable` "The analyst is unavailable right now. Try again."; `invalid_input` "That question is too long or empty."; connection lost (stream ended without a terminal event, a network error, a `result` or other event that is not valid JSON or lacks the minimum shape `status`, `answer`, `rows`, `chart_spec.type`, `timings`, `/ask` still running after 60 s, or `/transcribe` after 30 s) "Connection lost." Unknown codes show a generic message. | One test per code. |
| FR-FE-51 | M | Errors that arrive as HTTP status (pre-checks) and errors that arrive as an `error` event in the stream show the same entry. | Test both. |
| FR-FE-52 | M | The UI never shows raw error text, stack traces or codes. | Test: unknown code shows the generic message only. |

## Layout

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-70 | M | Chat-style page: one centred column, 720 px wide at most. Entries run oldest at the top, newest at the bottom. Once there is an entry, the input bar (mic, text box, Ask button) is pinned to the bottom of the screen. | Render test; manual at 360 px and 1280 px. |
| FR-FE-71 | M | On the landing page the title, one line, input bar, example chips and stats are one group, centred a little above the middle of the screen, with the input bar directly under the title. Once the first question is asked, the chips and stats are hidden and the bar moves to the bottom (it is the same element, so focus is kept). | Test. |
| FR-FE-72 | M | When a new entry starts, the page scrolls so it is in view (instant under reduced motion, otherwise smooth). The page does not scroll again while the entry fills in. | Test: scroll function called once per entry. |
| FR-FE-73 | M | The pinned bar stays visible above the on-screen keyboard and the iPhone home indicator: heights use `dvh` units and the bottom padding uses `env(safe-area-inset-bottom)`. | Manual on iPhone and Android (NFR-ST-8). |
| FR-FE-74 | M | The status line (FR-FE-10) sits inside the entry in progress. "Listening..." and "Transcribing..." sit just above the input bar, because no entry exists yet. The recording countdown is on the mic button. | Test. |
| FR-FE-75 | M | A chart has a minimum height of 240 px. A table wider than the column scrolls sideways inside its card; the page never scrolls sideways. | Manual at 360 px. |
| FR-FE-76 | S | A faint football pitch (outline, halfway line, centre circle, penalty and goal boxes) is drawn behind every screen in the accent colour at low opacity. On load the lines draw themselves over about 3 s and then stay for the whole visit. The drawing is decorative (`aria-hidden`), does not take clicks, and sits behind the content. Under reduced motion the pitch is simply there. | Component test; manual look. |

## Configuration and safety

| ID | Pri | Requirement | Test |
|---|---|---|---|
| FR-FE-60 | M | The backend base URL comes from one build-time variable (`VITE_API_URL`). The browser calls the backend directly, never through Vercel functions. | Config test. |
| FR-FE-61 | M | The frontend holds no API keys and sends no data except the question text and the recorded clip. | Review (NFR-BE-4, NFR-ST-4). |

## Proposed cut table (not in v1)

| Cut | Why | Where it goes |
|---|---|---|
| Follow-up questions (memory) | Needs history in the request, prompt changes and multi-turn evals | After v1; see decisions table |
| Confirm or edit the transcript | Adds a tap and 1-3 s per question | After v1, if mishearings are common |
| Saving history across reloads | No accounts; memory only is enough for a demo | After v1 |
| Light theme, language switch | Dark only (NFR-FE-2); English only | After v1 |
| Realtime transcript while speaking | FR-ST-4 (C) | After v1 |

## Open questions

1. **A 1,000-row table** is rendered in full inside its scroll region; check scroll performance on a phone. If it is slow, cap the rows or paginate.
2. **Two entries open at once** on a phone can make a very long page. Revisit after the first screen exists.
