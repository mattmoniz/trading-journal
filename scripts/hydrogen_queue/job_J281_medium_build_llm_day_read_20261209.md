# J281 (Hydrogen Medium, worker build): the LLM day read script (register row 434). Build, selftest, two live dry runs, report.

The user wants a paper tournament entry where an LLM reads the morning like a person would (official calendars, free headlines, our own NQ numbers) and calls the day before it starts. The design is FROZEN in `docs/LLM_DAY_READ_PREREG_20261209.md`: read it first and build exactly that. If this brief and the prereg disagree, the prereg wins and you list the disagreement in your report. Claude audits your build before anything is scored.

Read first: `docs/LLM_DAY_READ_PREREG_20261209.md`; `scripts/edge_plan/llm_day_read_prompt.md` (the frozen system prompt: load it at run time, never edit it, never copy its text into the script); `scripts/edge_plan/context_tags.py` lines 28-36 (the `.env` -> psycopg2 connect pattern to reuse); `scripts/edge_plan/level_absorb.py` (`net_usd`, `cost_usd`, `SLIP_BASE`, `SLIP_STRESS`: import them if the import is light, hr-022; if importing drags heavy data loads, copy the arithmetic and assert equality against the original in the selftest); `scripts/edge_plan/tracking_tournament_fomc_forward.csv`.

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: do NOT create a worktree or a branch and run no git command that changes anything. Write new files directly in `/home/mmoniz/trading-journal`. You may not modify, move or delete any existing file. Your only new files: `scripts/edge_plan/llm_day_read.py`, files under `scratch/edge_plan/llm_day_read/`, and your report.
- NO LLM CALL OF ANY KIND from your build or your tests: never run the `read` stage for real, never call the Anthropic API, never launch `agy` or any other agent. Both readers are tested with stubs. Claude makes the first real call.
- Secrets and privacy: read `.env` only through the connect helper and the key loader described below; never print, log or write a key or password; requests to feeds carry `User-Agent: rss-reader/1.0` and nothing about the user or the project.
- Dependencies: Python stdlib, `requests`, `numpy`, `pandas`, `psycopg2`, `anthropic` (2.19.0, already in `scratch/.venv`; import it lazily inside the Claude reader so every other stage runs without it). No pip installs.
- DB: read-only SELECTs. Every `price_bars_primary` query has BOTH a lower and an upper `ts` bound and `symbol = 'NQ'`. `ts` is naive America/New_York wall-clock time, bars are stamped at their START.
- Shell: start commands with `cd /home/mmoniz/trading-journal &&`; Python is `scratch/.venv/bin/python -I -W ignore`; every command in the foreground with a timeout; never `--help` on a repo script. Never write more than 400 lines in one write (build the file in sections). Keep the script near 650 lines; plain functions, no classes needed.
- Clock: every function that needs the time takes `now` (an aware ET datetime) as an argument; only `main` reads the real clock. Tests never use the real clock, the network, the DB or the real store folder (they use a temp dir).

## Stages (`argv[1]`)
1. `selftest`: offline; prints one line per check and a final `selftest N/N` line; exit code 1 on any failure.
2. `snapshot`: fetch every source in the prereg (thread pool of 6, 15 s timeout, one retry, never raise on a failed source); append unseen headline items to `scratch/edge_plan/llm_day_read/headlines/<ET date>.jsonl` (fields: source, title, link, published_et or null, first_seen_et); print a table: source, HTTP status, items parsed, newest item time, new items stored.
3. `brief <morning|midday>`: snapshot, then build and print the briefing. Writes nothing to the reads log.
4. `read <morning|midday> [--reader claude|gemini|both] [--test]`: snapshot, briefing, reader calls in two threads, one appended line per reader in `reads.jsonl` (append under `fcntl.flock`, one `write` per line, flush + fsync), one summary line per reader on stdout. Default reader: both.
5. `score`: rebuild every score from `reads.jsonl` and the bars (deterministic, idempotent); write `scratch/edge_plan/llm_day_read/board.json`; print a summary.
6. `verdict`: prints the Read 1 / Read 2 due dates; computes the four tests only when a read is due (through that read's date); otherwise prints "not due" and exits 0.

## Sources and parsing
URLs, the tested-and-dead list, the window, the caps and the de-duplication are in the prereg. Notes from Claude's probe at 22:03 ET tonight:
- RSS items: `title`, `link`, `pubDate` (RFC 822; CNBC omits seconds, e.g. `Thu, 10 Dec 2026 02:51 GMT`; Fed wraps fields in CDATA). Atom: `entry` with `updated` / `published`. Investing.com: `2026-12-10 02:36:38` with no zone = UTC. `forexlive.com/feed/news` redirects to `investinglive.com/feed/news`: use the latter. Strip the `FinancialJuice: ` title prefix. An item with no parseable time is kept only if our first-seen time is inside the window.
- BLS ICS: `DTSTART;TZID=US-Eastern:20261210T083000` + `SUMMARY`; unfold continuation lines (CRLF + space). BEA ICS: `DTSTART:20261210T133000Z` (UTC -> ET), commas escaped as `\,`.
- Census: table rows `<td ...><a href="...">NAME</a></td> <td sorttable_customkey="YYYYMMDDHHMM">`; today the page starts 2027-01-04, so before then print `Census (starts 2027-01-04)` among the missing calendar sources.
- Treasury JSON list: `securityType`, `securityTerm`, `competitiveAuctionCloseDate` (`2026-12-10T00:00:00`), `competitiveAuctionCloseTime` (`01:00 PM`, may be empty), `offeringAmount` (string, may be empty).
- FOMC csv: `event_date,release_et`.
Do not guess a field that is not there: inspect the live response and report what you found.

## Briefing layout (exact; both readers get the same text)
```
Read: morning, Thursday 2026-12-10, 09:00 ET. Scored window: 09:30 to 16:00 ET.

SCHEDULED TODAY (ET)
08:30  BLS  Consumer Price Index  (already out)
13:00  Treasury  auction: 29-Year 11-Month Bond, $22bn
Calendar sources missing: Census (starts 2027-01-04)

PRICE NUMBERS (NQ futures, through 08:58 ET)
<one line per item, in the order the prereg lists them; midday adds its lines after them>

BASE RATES
The cash session closed above its 09:30 open on 54% of the last 250 full sessions.
<midday only> The 16:00 close was above the 13:00 price on 52% of the last 250 full sessions.

HEADLINES since Wednesday 16:00 ET, newest first (212 shown of 318 found; sources missing: none)
12-10 08:41  FinancialJuice  US CPI Actual ...
```
`(none listed)` under SCHEDULED TODAY when empty; `(already out)` when the event time is at or before the read time; events sorted by time. When prices are stale the PRICE NUMBERS block is the single line `Prices unavailable (feed stale).` and the flag `prices_stale` is logged. The user message is the briefing plus a last line: `Give your forecast for the scored window as the JSON object described.`

## Readers
Answer schema (one constant, used for both): object with `direction` (enum up / down / none), `confidence` (integer), `day_size` (enum smaller / normal / larger), `reason` (string), `drivers` (array of strings); all required; `additionalProperties: false`. The API schema cannot carry numeric bounds, so check 50 <= confidence <= 100 in code. Statuses: `ok`, `api_error`, `timeout`, `refusal`, `invalid_json`, `out_of_range`, `stop_<reason>`.

Claude, exactly this call shape (current Anthropic Python SDK; do not add `thinking`, `temperature`, `top_p`, `top_k`, `betas` or `fallbacks`: on this model several of them are rejected):
```python
import anthropic
client = anthropic.Anthropic(timeout=240.0, max_retries=1)      # reads ANTHROPIC_API_KEY from the environment
resp = client.messages.create(
    model="claude-opus-5-5", max_tokens=16000, system=SYSTEM_PROMPT,
    messages=[{"role": "user", "content": user_message}],
    output_config={"effort": "high", "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}})
# resp.stop_reason: "end_turn" is the only good one ("refusal" -> status refusal; anything else -> stop_<reason>)
text = next(b.text for b in resp.content if b.type == "text"); answer = json.loads(text)
# log resp.model, resp.usage.input_tokens, resp.usage.output_tokens, resp._request_id
```
If `ANTHROPIC_API_KEY` is not in `os.environ`, load that one value from `.env` into `os.environ` inside the reader (same line parser as the connect helper). Catch `anthropic.APITimeoutError` -> `timeout`, then `anthropic.APIStatusError` and `anthropic.APIConnectionError` -> `api_error` (log the class name and status code only). The reader takes the client as an optional argument so the selftest can pass a stub.

Gemini: `subprocess.run(['/home/mmoniz/.local/bin/agy', '--add-dir', WORK, '--model', 'Gemini 4 Hydrogen (Medium)', '--print', PROMPT, '--print-timeout', '4m'], cwd=WORK, capture_output=True, text=True, timeout=300)` where `WORK = scratch/edge_plan/llm_day_read/agy_cwd` (created empty; these are the flags `scripts/hydrogen_queue/run_job.sh` already uses) and `PROMPT` = system prompt text + `\n\n---\n\n` + user message + `\nAnswer with the JSON object only, no other text.` Take the LAST balanced `{...}` in stdout that parses and validates. The reader takes the runner as an optional argument so the selftest can pass a stub.

Call rules (prereg section "The log"): refuse a non-test read outside the slot's on-time window or on a weekend, before spending anything; one `ok` on-time read per date, slot and reader; at most 2 attempts; `--test` reads are logged with `test: true` and never scored. `on_time` is judged at the moment the answer line is written.

`reads.jsonl` fields: `date`, `slot`, `reader`, `model_requested`, `model_returned`, `t_fetch_et`, `t_answer_et`, `on_time`, `test`, `attempt`, `status`, `error`, `prompt_sha256`, `briefing`, `sources_ok`, `sources_failed`, `flags`, `raw`, `direction`, `confidence`, `day_size`, `reason`, `drivers`, `adr20`, `usage`, `request_id`.

## Score, board, tests
Scoring rules, the four tests, the reported extras and the read dates are in the prereg; implement them as pure functions over plain arrays so the selftest can drive them. Day-block permutation for direction: the day set is every full session on which the reader has at least one scored call; each day carries (morning move, afternoon move); shuffle the days' move pairs against the days' call pairs, 20,000 times, seed 20261209; p = (1 + count(stat_perm >= stat_obs)) / (1 + 20000). `board.json`: `updated_et`, `first_scored_day`, `read1_due`, `read2_due`, `prompt_sha256`, `readers.{claude,gemini}` each with `id` (T10 / T11), `name`, `model`, `today.{morning,midday}` (direction, confidence, day_size, reason, drivers, status, t_answer_et), `calls`, `none`, `scored`, `hit_rate`, `up_share`, `mean_net`, `total_net`, `mean_net_stress`, `always_long_mean_net`, `by_slot`, `confidence_buckets`, `size`, `missed`, `late`, `invalid`, `degraded`; `agree` (days, mean_net); `trades` (date, slot, reader, side, entry, exit, gross_pts, net_usd, net_usd_stress, mae_pts, confidence, day_size, range_adr).

## Selftest must cover (name each check so the line says what it proves)
Parsers on small embedded fixtures (CDATA, no-seconds dates, naive UTC, ICS folding, BEA UTC -> ET, Census rows, Treasury fields); the headline window, de-duplication, caps, newest-first, and a second snapshot adding nothing; price numbers on synthetic bars (the now-minus-2-minutes cut, the 6-minute stale flag, ADR20 from full sessions only, base rates, the overnight block, the roll case printing `n/a (contract roll)`, the dominant contract per day); a golden briefing for each slot; every answer status; the on-time boundaries (08:54:59 no, 08:55:00 yes, 09:29:00 yes, 09:29:01 no, and the midday four), the weekend refusal, the one-read and two-attempt rules, `--test`; the Claude stub asserting the exact request keyword arguments (and the absence of the forbidden ones), refusal and error paths; the Gemini stub asserting argv and cwd and the last-valid-JSON extraction from noisy output; scoring on synthetic bars (long, short, none, $4 / $7 equal to `level_absorb.net_usd`, the worst adverse move, a half day dropped, a missing 13:00 bar dropped, late / test / invalid reads never scored, idempotent); the permutation test (a planted skill passes, an always-long reader on a rising series does not, the size test, Holm on a hand case).

## Then run and report
`selftest`; `snapshot`; `brief morning`; `brief midday` (all live except the selftest; the briefs at night will simply show the overnight session). Report at `scratch/hydrogen_queue_reports/J281.md`: first line DONE / PARTIAL / BLOCKED; files written with line counts; the final selftest line verbatim; the snapshot table verbatim; the first 45 lines of the morning briefing; every judgement call you made (also marked `AMBIG:` in the code); anything in the prereg you could not build as written; run times.
