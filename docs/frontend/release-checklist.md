# Frontend release checklist

Run once, by hand, before the link is shared (NFR-FE-13). The automated side is `frontend/src/a11y.test.tsx` and the style checks in CI; everything below is what they cannot see. Backend and deployment items are in `SETUP.md` (FR-DP-52).

Run against the deployed preview or `npm run dev` with the real backend, unless a line says otherwise. Write the date, browsers and devices in the PR that closes the release.

- Date: ____ Tester: ____
- Browsers and devices used: ____

## Keyboard (NFR-FE-6, FR-FE-73)

- [ ] Tab through the whole flow with no mouse: chips, text box, Ask, mic, then an answered entry (header, Replay, Show SQL, Show data, Retry on a failed one).
- [ ] The focus outline (2 px accent) is visible on every one of them.
- [ ] Enter submits from the text box; Space or Enter opens and closes an entry header.
- [ ] Focus never jumps by itself after an answer or an error. The one exception: the text box takes focus when the mic is blocked.

## Screen readers (NFR-FE-11, NFR-FE-13)

- [ ] NVDA with Chrome on Windows: ask by text. "Thinking..." / the stage label is read, then the answer is read without moving focus.
- [ ] NVDA: a failed question reads its error; Retry is reachable and named.
- [ ] NVDA: the mic button is announced as "Start recording", then "Stop recording", then "Transcribing"; "Listening..." and "Transcribing..." are read.
- [ ] NVDA: a chart is announced by its title; "Show data" gives the exact values in a table.
- [ ] VoiceOver with Safari on iPhone: the same main flow with a spoken question.

## Layout (NFR-FE-8, FR-FE-70 to FR-FE-75)

- [ ] A table with more than 10 rows (`scenario:table`): it is 10 rows tall and scrolls inside, the header stays in view, Tab reaches the table and the arrow keys scroll it, numbers are right-aligned, and there is no "Show all" button.
- [ ] 360 px wide: no horizontal page scroll, in the empty state and with a long answer, a wide table and a chart.
- [ ] 1280 px wide: the column is centred and at most 720 px.
- [ ] iPhone and Android: the input bar stays above the on-screen keyboard and the home indicator.
- [ ] Many lines (a 7 to 12 series question): one chart with the full x axis; the 12 lines can be told apart (colours repeat, series 7 to 12 are dashed) and the legend lists every series; on a phone the legend wraps without covering the chart.
- [ ] Hover (desktop) or tap (phone) on a bar and on a line point: the tooltip shows the x label and each series with its colour swatch and value, readable on the dark card, and does not stay stuck on screen.
- [ ] Legend: pressing a name hides that line and the y axis rescales, pressing it again brings it back (also with Tab and Enter or Space); the hidden name is dimmed and struck through; hiding every line leaves the legend so they can be shown again. A hidden line is gone from the tooltip too.
- [ ] Focus: pointing at a legend item (or a line) makes that line heavier and dims the others; moving away restores them. With 8 to 12 lines the chart is taller and the legend wraps without being clipped, also at 360 px.

## Motion (NFR-FE-7)

- [ ] With "reduce motion" on in the OS: no mic pulse or animations, and a new entry scrolls into view instantly.

## Microphone (FR-FE-6, FR-FE-7)

- [ ] Real microphone on Chrome: ask by voice; the 15 s countdown stops the recording by itself.
- [ ] Real microphone on iPhone Safari (this uses the `audio/mp4` path): ask by voice.
- [ ] Deny the permission prompt: the mic is disabled with the reason and focus lands in the text box.

## Audio (NFR-ST-8, FR-FE-40)

- [ ] Speech starts and the answer is audible on Chrome, Firefox, Safari on desktop and iPhone Safari (first question after page load included).
- [ ] The whole-clip fallback path plays (for example Firefox, or force it with `MediaSource` off in the console).
- [ ] Replay works; asking a new question stops the previous audio.
- [ ] Replay turns into Stop while the audio loads or plays, stops it, and reads Replay again afterwards; focus stays on that button (keyboard: Tab to it, Enter twice).
- [ ] With `scenario:tts-fail` on the mock server, the answer still shows and "Voice unavailable" appears.

## Look

- [ ] Colour-blind check of the six chart colours (a simulator such as the Chrome DevTools vision deficiency emulation): lines and bars stay distinguishable.
- [ ] Fonts load from the app itself, not Google (Network tab shows no request to `fonts.googleapis.com` or `fonts.gstatic.com`).
- [ ] The timings line shows heard / answered / audio after for a spoken question.
