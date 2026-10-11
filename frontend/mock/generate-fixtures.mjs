// One-off generator for src/fixtures/*.json and mock/silence.mp3. The outputs are committed;
// run `node mock/generate-fixtures.mjs` only to regenerate them.
import { writeFileSync } from 'node:fs'

const out = (name, value) =>
  writeFileSync(new URL(`../src/fixtures/${name}.json`, import.meta.url), JSON.stringify(value, null, 2) + '\n')

const answered = (answer, sql, rows, chart_spec, truncated = false) => ({
  status: 'answered', answer, sql, rows, truncated, chart_spec,
})

const seasons = ['2020/21', '2021/22', '2022/23', '2023/24', '2024/25']
// Line charts need a numeric x (FR-BE-17), and the real data stores the season as its start year.
const years = [2020, 2021, 2022, 2023, 2024]

out('bar', answered(
  'Erling Haaland scored the most league goals last season, with 27.',
  'SELECT player, SUM(goals) AS goals FROM appearances GROUP BY player ORDER BY goals DESC LIMIT 5',
  [
    { player: 'Erling Haaland', goals: 27 },
    { player: 'Cole Palmer', goals: 22 },
    { player: 'Alexander Isak', goals: 21 },
    { player: 'Ollie Watkins', goals: 19 },
    { player: 'Mohamed Salah', goals: 18 },
  ],
  { type: 'bar', x: 'player', y: ['goals'], title: 'Top league goalscorers last season' },
))

const goals = { 'Erling Haaland': [0, 29, 36, 27, 22], 'Kylian Mbappé': [27, 28, 29, 44, 31], 'Harry Kane': [23, 17, 32, 36, 26] }
out('bar-series', answered(
  'Haaland peaked with 36 goals in 2022/23, and Mbappé scored 44 in 2023/24.',
  'SELECT season, player, goals FROM season_goals WHERE player IN (\'Erling Haaland\', \'Kylian Mbappé\', \'Harry Kane\')',
  Object.entries(goals).flatMap(([player, g]) => seasons.slice(1, 4).map((season, i) => ({ season, player, goals: g[i + 1] }))),
  { type: 'bar', x: 'season', y: ['goals'], series: 'player', title: 'Goals per season' },
))

const four = { 'Mohamed Salah': [23, 31, 19, 25, 29], 'Bukayo Saka': [11, 14, 16, 20, 12], 'Son Heung-min': [17, 23, 10, 17, 11], 'Phil Foden': [9, 9, 11, 19, 8] }
out('line-series-4', answered(
  'Salah has out-scored the other three in every season shown.',
  'SELECT season, player, goals FROM season_goals WHERE player IN (\'Erling Haaland\', \'Kylian Mbappé\', \'Harry Kane\')',
  Object.entries(four).flatMap(([player, g]) => years.map((season, i) => ({ season, player, goals: g[i] }))),
  { type: 'line', x: 'season', y: ['goals'], series: 'player', title: 'Goals per season' },
))

const clubs = ['Arsenal', 'Aston Villa', 'Chelsea', 'Liverpool', 'Manchester City', 'Manchester United', 'Newcastle United', 'Tottenham Hotspur']
out('line-series-8', answered(
  'These are the league points of eight clubs over five seasons.',
  'SELECT season, club, points FROM league_table WHERE club IN (\'Arsenal\', \'Aston Villa\', \'Chelsea\', \'Liverpool\', \'Manchester City\', \'Manchester United\', \'Newcastle United\', \'Tottenham Hotspur\')',
  clubs.flatMap((club, c) => years.map((season, i) => ({ season, club, points: 40 + ((c * 7 + i * 11) % 50) }))),
  { type: 'line', x: 'season', y: ['points'], series: 'club', title: 'League points per season' },
))

const salah = [[23, 13], [31, 16], [19, 12], [25, 14], [29, 18]]
out('line-two-y', answered(
  'Salah scored 29 goals and gave 18 assists in the latest season.',
  'SELECT season, goals, assists FROM season_goals WHERE player = \'Mohamed Salah\'',
  years.map((season, i) => ({ season, goals: salah[i][0], assists: salah[i][1] })),
  { type: 'line', x: 'season', y: ['goals', 'assists'], title: 'Salah: goals and assists per season' },
))

out('value', answered(
  'Lionel Messi scored 672 goals in total.',
  "SELECT SUM(goals) AS total_goals FROM appearances WHERE player_name = 'Lionel Messi'",
  [{ total_goals: 672 }],
  { type: 'value', y: ['total_goals'], title: 'Total goals by Lionel Messi' },
))

const tableRows = (n) =>
  Array.from({ length: n }, (_, i) => ({
    player: `Player ${i + 1}`,
    club: clubs[i % clubs.length],
    market_value_eur: 180_000_000 - i * 1_000_000 + (i % 7) * 10_000,
  }))
out('table', answered(
  'These are the 25 most valuable players by market value.',
  'SELECT player, club, market_value_eur FROM players ORDER BY market_value_eur DESC LIMIT 25',
  tableRows(25),
  { type: 'table', title: 'Most valuable players' },
))

out('table-truncated', answered(
  'There are more than 1,000 matching players; the first 1,000 are shown.',
  'SELECT player, club, market_value_eur FROM players ORDER BY market_value_eur DESC',
  tableRows(1000),
  { type: 'table', title: 'Players by market value' },
  true,
))

const refusal = (status, answer) => ({ status, answer, sql: null, rows: [], truncated: false, chart_spec: { type: 'table' } })
out('no-answer', refusal('no_answer', "I couldn't find that in the football data."))
out('off-topic', refusal('off_topic', 'I can only answer questions about football data.'))

const messages = {
  invalid_input: 'Please ask a shorter question.',
  rate_limited: "You've asked a lot of questions. Please wait a minute and try again.",
  daily_cap_reached: 'The demo has reached its daily limit. Please come back tomorrow.',
  llm_unavailable: 'The assistant is not available right now. Please try again.',
  no_speech: "I couldn't hear anything. Please try again.",
  stt_unavailable: 'Speech recognition is not available right now. You can type your question instead.',
  tts_unavailable: 'Speech is not available right now. The answer is shown as text.',
  invalid_signature: 'This answer could not be verified.',
}
for (const [code, message] of Object.entries(messages)) out(`error-${code}`, { error: { code, message } })

// About 1 s of silence: 38 MPEG-1 Layer 3 frames (128 kbit/s, 44.1 kHz, 417 bytes each), header then zeros.
const frame = Buffer.alloc(417)
frame.set([0xff, 0xfb, 0x90, 0x00])
writeFileSync(new URL('./silence.mp3', import.meta.url), Buffer.concat(Array.from({ length: 38 }, () => frame)))
