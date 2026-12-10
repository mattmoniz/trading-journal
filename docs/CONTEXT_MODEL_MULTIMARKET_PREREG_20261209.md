# Row 432: the context model, trained on every market we have (frozen 2026-12-09 night, before any look)

Family / claim `context_model_20261209`. User 2026-12-09: on the 'optimal LLM style' (long context, lots of data, act when confident,
check forward, refit at its pace): 'Train on all the instruments and feeds we have if you want'. Row 429 (64 bars of one market's
price / flow, no context) found no tradable direction (looks 1172 / 1173); Neon's review named the missing context (levels, volatility
state / higher-timeframe trend, cumulative flow). Script (to build) `scripts/edge_plan/context_model.py`, reusing row 429's code
(`next_move_seq.py`, `next_move_seq_nn.py`: folds, labels, calibration, tau, fires, trade walk, null, Holm) and multi-market prices ONLY
via `scripts/quant/panel.py` / the stat-model minute bars (vault files for 2010-2016, never bars_1m for vault years; wl-130, wl-131).

## Markets
Training data = every market with minute bars: NQ, ES, RTY (CME from 2017-07), ZN, 6E, CL, GC, VX (as available per year; a market
enters training only for years it exists). TRADED (tested) = NQ, ES, RTY (the prop account's micros: MNQ $2, MES $5, M2K $5 a point;
$4.00 a round trip, $7 stressed). Others are training data and inputs only.

## What the model sees at bar t (all causal: bars closed by t, references from prior sessions only)
1. Its own last 64 bars (row 429's five features).
2. Levels, distance in ATR: prior-day high / low / close, overnight high / low, session VWAP, prior-week high / low.
3. Volatility state: ATR vs the same clock slot of the prior 20 sessions; daily ATR20 vs its prior 250-day median; VX front level and
   its 5-day change (the market's own move-size expectation).
4. Higher-timeframe trend: 1-, 5- and 20-day returns over daily ATR; position in the 20-day range.
5. Cumulative flow: session cumulative delta / session volume; rolling 60-bar delta share (where bid / ask volume exists, else missing).
6. Other markets now: the last 1, 4 and 24 bars' returns over ATR of NQ, ES, RTY, ZN, 6E, CL, GC, VX (missing when not trading).
7. Clock: time of day, day of week, sessions to month-end and to the monthly option expiry; a market id.

## Target, timeframes, windows, trade, evaluation: as row 429
+1 ATR before -1 ATR within 12 bars; 1-hour and 4-hour bars only (row 429: below 1 hour the $4 cost makes break-even unreachable).
Walk-forward: for Y in 2017..2020 train 2010-10..(Y-1)-06 (pooled over all markets), calibrate (Y-1)-H2 per traded market, test year Y.
Top-5% confidence fires per traded market, one position at a time, 1 ATR stop / target, 12 bars, flat clock, costs as above.

## Learners and counted tests
A = LightGBM; B = row 429's sequence net with the context (2-7) joined at its head. Cells = 2 learners x 2 timeframes x 3 traded
markets = 12 tests, Holm at 0.10. PASS per cell = Holm p < 0.10 AND calibration honest (fires' hit within 5 points of predicted) AND
>= 0.5 fires a week AND >= 3 of 4 test years positive (RTY: of its years). Also reported, no test: gross R, the shuffled-day null,
the reliability table, which input groups the model leaned on (LightGBM gain by group), and the same model WITHOUT the other markets
(group 6) for NQ 1h / 4h (does cross-market add anything).

## After
Whatever the result, the fold-2020 NQ models (1h, 4h; the learner with the better pooled test $) enter the tracking tournament as T6
(user: track it); a PASS additionally earns one look on 2021-01..2025-05-16 with the user's go. Refitting pace (the half-life idea)
is a separate prereg after a pass. NOT SHOWN parks under co-025.

## Addendum 1 (frozen 2026-12-10 03:23 ET, before any look): the builder's calls and the code-review fixes, accepted as built

No outcome has been read for this row: no look is logged and no result file exists. The script is `scripts/edge_plan/context_model.py` at commit c0e3952f (selftest 36/36, rerun by Claude; outcome-free `check` stage clean for all 8 markets).

- **Builder's calls:** every choice marked `AMBIG` in the script at that commit is accepted as built.
- **Costs (changes the prereg's flat $4 / $7):** round trip = $2 commission + slip ticks at the micro's own tick value. NQ (MNQ) $4 base / $7 stress, ES (MES) $7 / $14.50, RTY (M2K) $4 / $7. MES and M2K commission is provisional in `scripts/quant/contract_specs.json`.
- **Never-trained inputs:** a column with zero finite rows in a fold's fit set is masked for that fold in both learners (listed per fold in the result). The neural net's market embedding starts at zero. Reason: the first build applied untrained weights to RTY columns that enter the data late.
- **RTY is not powered:** RTY history is short (about 20,300 hourly bars against about 58,400 for NQ) and its 2018 / 2019 folds have little or no own-market training data. RTY cells are reported with a `powered` note; a RTY pass alone is read as a lead, not a result. The "3 of 3 years" rule is unchanged.
- **VX gap:** the VX series has many invalid bars (19,918 valid of 41,520 hourly), including a gap in 2016; VX inputs are NaN there and handled by the masking rule.
- **CL and GC for 2010 to 2016** are read from `scratch/stat_model/bars_1m` because no vault copy of those two markets exists. They are inputs only (never traded, never scored) and the use is training, which is what the vault years are for. Flagged to the user.
- **Look rule:** a plain `run` is refused once a result exists; `--rerun-look` logs a new look and keeps the old files under the old look id. A lab cache without a matching integrity key is recomputed.
- **Frozen fold-2020 NQ models** are saved with golden rows and verified after freezing (entry T6 of the tracking tournament). Learner B's golden rows against batched predictions are reported but not part of the pass check.
- **Known and not fixed:** row 429's `delta_time_bars` (imported) sets a zero-volume bar's delta to 0 or NaN from the session's full-day side-volume coverage. That is a same-session flag about data availability by era (coverage is near 0 before about 2011 and near 1 after); it carries no price information.
- **Not exercised before the run:** `run_stage` end to end on real data.
