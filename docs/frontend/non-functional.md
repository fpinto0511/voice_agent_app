# Non-functional requirements: frontend

How the frontend looks and is built. Functional behaviour is in `functional.md`. Shapes the frontend consumes: `docs/api-contract.md`.

Status: settled 10 Oct 2026. Covers the base CSS (look and feel, tokens, reusable classes), testing, accessibility and project structure. Interviewed in three rounds. Priority: **M** = must for v1, **S** = should, **C** = could.

## Where the look comes from

Francisco chose a reference: the "GenAI Conference" template on Hostinger (`genai-conference-rsvp-667265.hostingersite.com`). Values below were read from its computed styles on 10 Oct 2026. Only colours, font names and sizes are reused; no markup, text or images are copied. Both fonts are open source (SIL OFL).

What it looks like: warm near-black background, cream text, one burnt-orange accent, big tight serif headings (Newsreader), small grotesk UI text (Space Grotesk), pill buttons, 16 px rounded cards, small uppercase labels with wide letter-spacing, and one cream-coloured card used as contrast against the dark ones.

## Requirements

| ID | Pri | Requirement | How verified |
|---|---|---|---|
| NFR-FE-1 | M | **One token file.** Every colour, font, size, radius and spacing value is a CSS custom property defined once in `frontend/src/styles/tokens.css`. Components use `var(--...)` only. | Script fails the build if a hex/rgb colour or a font name appears in `src/` outside `tokens.css`. |
| NFR-FE-2 | M | **Dark theme only** for v1, matching the reference. No theme toggle, no `prefers-color-scheme` switching. | Review. |
| NFR-FE-3 | M | **Fonts:** Space Grotesk (400, 500, 600, 700) for UI and body; Newsreader (500, 600) for headings, the spoken answer and big numbers. Self-hosted through `@fontsource` packages, not loaded from Google at runtime. `font-display: swap`. System fallbacks listed in the tokens. | Network tab shows no third-party font request. |
| NFR-FE-4 | M | **Contrast:** text meets WCAG AA (4.5:1; 3:1 for large text and chart marks) on the surface it sits on. Checked values are in the table below. | Contrast check run on the token pairs; re-run if a token changes. |
| NFR-FE-5 | M | **Reusable base classes** (listed below) live in `frontend/src/styles/base.css` and are used by every component. A new component adds its own CSS only for layout. | Review. |
| NFR-FE-6 | M | **Visible keyboard focus:** a 2 px accent outline, 2 px offset, on every interactive element. | Manual tab-through. |
| NFR-FE-7 | M | **Reduced motion:** transitions and animations (mic pulse, progress, accordion) are disabled under `prefers-reduced-motion: reduce`, and the scroll to a new entry is instant (FR-FE-72). | Manual. |
| NFR-FE-8 | M | **Responsive base:** body text never below 16 px; display sizes use `clamp()` so the 72 px reference heading does not overflow a phone. No horizontal page scroll at 360 px. | Manual at 360 px and 1280 px. |
| NFR-FE-9 | M | **Tests:** Vitest and Testing Library with a mocked `fetch`. The microphone, `MediaRecorder`, `MediaSource` and `Audio` are faked, so the suite runs in CI with no network, browser or backend. It covers the frontend tests named in `functional.md` and FR-ST-1, 11, 26 and 27. No end-to-end browser test in v1. | CI run with network off. |
| NFR-FE-10 | M | **Stack:** React with TypeScript in strict mode, built with Vite, charts with Recharts. | Build and type-check pass in CI. |
| NFR-FE-11 | M | **Markup rules for assistive technology:** the status line and each new answer sit in a polite live region; accordion headers are real buttons with `aria-expanded`; every button has an accessible name, and the mic button's name changes with its state ("Start recording", "Stop recording", "Transcribing"); each chart has an accessible name taken from `title`, with the exact values reachable through "Show data" (FR-FE-25). Focus moves only as a result of a user action (the one case: the text box after a blocked mic, FR-FE-6). | Covered by NFR-FE-12 and review. |
| NFR-FE-12 | M | **Automated accessibility check:** `jest-axe` runs inside the Vitest suite on the main states: empty screen, recording, an answered entry for each chart type, a failed entry, and the pinned input bar. Any violation fails CI. Colour contrast is not checked by it (the test environment cannot compute it); NFR-FE-4 covers that. | CI. |
| NFR-FE-13 | M | **Manual pass before release:** tab through the whole flow by keyboard, and run the main flow with NVDA on Windows (Chrome) and VoiceOver on iPhone (Safari). The checklist is [release-checklist.md](release-checklist.md). | Checklist done once. |
| NFR-FE-14 | M | **Code structure and styling** (read in interviews, so simple): plain CSS using `tokens.css` and `base.css`, with CSS modules for layout; no Tailwind and no component library. State with React hooks (`useReducer` for the list of entries); no Redux, no data-fetching library, no router. `frontend/src/` has `api/` (the three endpoints and the stream reader), `hooks/` (`useRecorder`, `useAsk`, `useSpeak`), `components/` and `styles/`. Hooks are testable without the screen. | Review. |

## Tokens (`tokens.css`)

Colours. Changed on 15 Oct 2026 from the charcoal and burnt-orange of the first template to deep green and beige, taken by eye from the Dribbble case study "Spaces Case Study" by Halo Projects that Francisco chose. Still a dark theme (NFR-FE-2). The last column is now only a note on the role the colour plays.

| Token | Value | Use | Reference variable |
|---|---|---|---|
| `--color-bg` | `#173b33` | Page background | `--background` 30 9% 7% |
| `--color-surface` | `#1f4a40` | Cards, panels | `--card` 30 8% 11% |
| `--color-surface-2` | `#28594d` | Hover, chips, table header | `--secondary` 30 6% 16% |
| `--color-border` | `#3a6a5d` | Card and divider lines | `--border` 30 6% 20% |
| `--color-border-input` | `#43766a` | Text-box outline | `--input` 30 6% 22% |
| `--color-text` | `#f0e8dc` | Main text | `--foreground` 40 22% 92% |
| `--color-text-muted` | `#c2cbb9` | Secondary text, captions | `--muted-foreground` 35 9% 58% |
| `--color-accent` | `#e3cba8` | Primary button, focus ring, key chart colour | `--primary` 22 58% 55% |
| `--color-on-accent` | `#12302a` | Text on the accent | `--primary-foreground` |
| `--color-accent-deep` | `#8a6f45` | Gradient end, pressed state (not for text or chart marks: fails 3:1 on the background) | seen in the orange card |
| `--color-cream` | `#efe6d8` | The one light card (e.g. the answer or the value tile) | seen in the cream card |
| `--color-on-cream` | `#12302a` | Text on cream | seen |
| `--color-danger` | `#f0806e` | Error messages | `--destructive` 0 62% 50% |

Type, radius, spacing. Sizes follow the reference; the app-specific uses are my proposal.

| Token | Value | Use |
|---|---|---|
| `--font-sans` | `"Space Grotesk", ui-sans-serif, system-ui, sans-serif` | UI, body, buttons, labels |
| `--font-serif` | `Newsreader, ui-serif, Georgia, serif` | Headings, spoken answer, big number |
| `--text-xs` / `--text-sm` / `--text-base` | 12 / 14 / 16 px | Caption and eyebrow / buttons / body |
| `--text-xl` | 24 px, serif 600, letter-spacing -0.025em | Answer sentence (proposal) |
| `--text-3xl` | 48 px, serif 500, line-height 1 | Section or app title |
| `--text-display` | `clamp(48px, 9vw, 72px)`, serif 500, -0.025em | The `value` chart's big number (proposal) |
| `--tracking-eyebrow` | 0.1em (reference: 1.2 px at 12 px) | Uppercase labels |
| `--radius-card` / `--radius-sm` / `--radius-pill` | 1rem / 0.5rem / 9999px | Cards / small controls / buttons |
| `--space-1..8` | 4, 8, 12, 16, 24, 32, 48, 64 px | Padding, gaps |

Chart colours (my proposal; the reference has no charts). Up to 12 lines are overlaid in one chart (FR-FE-26): colour follows the series value, so series 7 to 12 repeat the six colours and are told apart by a dashed line. The tooltip is drawn with `--color-surface-2`, `--color-border` and `--color-text`, never the series colour (the darker chart colours would not be readable on it). The first colour is the accent (sand). Contrast is against `--color-bg` (all at least 3:1, the bar for chart marks). Colour is never the only cue: lines are labelled at their end and use dashes or markers too.
| Token | Value | Contrast |
|---|---|---|
| `--chart-1` | `#e3cba8` (accent, sand) | about 7.8 |
| `--chart-2` | `#8fc9ac` (mint) | about 6.5 |
| `--chart-3` | `#de8f63` (clay) | about 4.8 |
| `--chart-4` | `#d9b8b8` (dusty rose) | about 6.7 |
| `--chart-5` | `#9db8d9` (soft blue) | about 6.0 |
| `--chart-6` | `#c9b85a` (olive gold) | about 6.1 |

With `series` (`docs/api-contract.md`), colour identifies the `series` value (the player, club and so on) and line style identifies the `y` column: solid for the first, dashed for the second, dotted for the third. Legend labels read "Haaland – goals". Without `series`, each `y` column takes the next colour; with a single `y` column on a bar chart, each bar takes the next colour instead (decoration only: the x labels name the bars, so colour is not a cue).

Grid lines use `--color-border`; axis text uses `--color-text-muted`.

Contrast, computed from the hex values (WCAG relative luminance):

| Pair | Ratio | Passes |
|---|---|---|
| Accent `#e3cba8` on bg `#173b33` | about 7.8 | AA text, graphics |
| `--color-on-accent` on accent (button label) | about 9.0 | AA |
| Muted `#c2cbb9` on bg | about 7.3 | AA |
| Muted on surface `#1f4a40` | about 5.9 | AA |
| Text `#f0e8dc` on bg | about 10.1 | AAA |
| Accent-deep `#8a6f45` on bg | about 2.6 | Fails; keep for fills only |

## Base classes (`base.css`)

| Class | What it is | Observed in the reference? |
|---|---|---|
| `.btn` | Primary: accent fill, `--color-on-accent` text, pill, 14 px bold Space Grotesk, padding 10 × 24 px (large: 16 × 32 px) | Yes |
| `.btn-secondary` | Transparent, 1 px `--color-border`, text colour, pill | No, derived from tokens |
| `.card` | `--color-surface`, 1 px `--color-border`, `--radius-card`, padding `--space-5` | Yes |
| `.card-cream` | `--color-cream` fill, `--color-on-cream` text | Yes |
| `.eyebrow` | 12 px, 600, uppercase, `--tracking-eyebrow`, muted | Yes |
| `.muted` | `--color-text-muted`, 12 to 14 px | Yes |
| `.serif` | `--font-serif`, tight tracking, for answers and numbers | Yes |
| `.input` | `--color-bg` fill, 1 px `--color-border-input`, `--radius-sm`, focus ring | No, derived from tokens |
| `.chip` | Pill with `--color-surface-2` fill, for example-question buttons | No, derived from tokens |

Marked "No" are my derivation from the tokens, since the reference page has no equivalent; review them when the first screen exists.

## Open questions

1. **Colour-blind check** of the six chart colours once real charts exist; orange, amber and brick red are close in hue and may need dashed lines or direct labels. The contrast ratios were computed by hand.
