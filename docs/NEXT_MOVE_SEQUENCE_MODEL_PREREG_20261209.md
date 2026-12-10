# Row 429: can a sequence model find moments when the next move is predictable? (frozen 2026-12-09 19:20 ET, before any look)

Family / claim `next_move_sequence_20261209`. User 2026-12-09: LLMs predict the next word, so why not the next direction; 'I feel like the
market is highly predictable in the same way'; 'pick your poison ... then dial it in to the ... most successful level ... let's see'.
Scripts (to build) `scripts/edge_plan/next_move_seq.py` (data + learner A) and `next_move_seq_nn.py` (learner B).

## The question
Not 'is direction predictable on average' (every broad rule here was a coin flip) but: are there MOMENTS the model is confident about,
is its confidence honest (says 70% -> right ~70%), how often do they come, and do they pay after costs?

## Timeframes: all five at once (no sequential dial-in; trying one, then the next is optional stopping)
4-hour, 1-hour, 15-minute, 1-minute time bars and 500-volume bars, NQ, ALL hours (one all-hours model per timeframe, no session cut).
Time bars built from the tick store (same contract handling as bars500), so every timeframe has the same inputs incl. buy volume.

## Inputs (same recipe on every timeframe; a pure sequence, no levels, as the LLM analogy)
The last 64 bars, each: log return / ATR14, high-low / ATR14, close position in bar, delta share (2 buy - vol) / vol, volume z vs the same
clock slot of the prior 20 sessions (time bars) or bar seconds z (500V); plus time of day and day of week of bar t. Causal: bar t is
closed (minute bars stamped at START, cv-118); ATR and references from bars <= t / prior sessions only.

## Target
At bar t's close: does price reach +1.0 x ATR14(tf) before -1.0 x ATR14(tf) within the next 12 bars of that timeframe? Path walked on
1-minute bars (ticks for 1-minute and 500V); both barriers inside one path step = counted as the LOSING side; neither = 'no move'
(kept as a third class, reported; a trade on it exits at the 12th bar's close).

## Learners (same inputs, same splits)
A: LightGBM on the flattened 64-bar window (fast baseline). B: a small sequence model (1D-CNN or tiny transformer, CPU torch), built after A.
Both output P(up first), P(down first), P(no move). Confidence = max(P up, P down).

## Windows
Train 2016-10..2019-06; calibration (fit isotonic, pick the threshold) 2019-07..2019-12; EXPLORE TEST 2020 (one look per learner; these
years were read by other families, so explore only). Nothing after 2020-12-31 is read in this row without the user's go.

## Threshold (fixed on calibration only)
tau = the confidence level reached by the top 5% of calibration bars (per timeframe and learner). Fires = test bars with confidence >= tau,
one position at a time (no new fire while a trade is open).

## Counted tests (10 = 5 timeframes x 2 learners, Holm at 0.10)
For each cell, on the 2020 fires: the trade's mean net $ > 0, 1 MNQ, enter at bar t's close + 2 s (market, 1-minute/500V on ticks), stop
1 ATR, target 1 ATR in the model's direction, flat after 12 bars or 15:50 ET (RTH) / 16:59 ET (prop flat), $4.00 a round trip ($7 stressed
reported). One-sided day-block bootstrap p (validate.py). Break-even hit rate = 50% + cost / (2 x ATR in $), printed per cell.
Also reported, no test: reliability table (predicted vs realised, 10 bins) and ECE on 2020; fires a week; hit rate; a day-block LABEL
permutation null (the same pipeline on shuffled day labels, 200 runs; cv-007); gross R before costs; by year-half.

## Verdict
PASS = Holm-adjusted p < 0.10 AND calibration honest (realised hit rate of the fires within 5 points of predicted) AND >= 0.5 fires a week.
The best passing cell (by $ a trade) gets its own day-cluster / chronological check (hr-045), then ONE pre-registered look on 2021-01..
2025-05-16 with the user's go, then a forward paper log; never the app first. 'Dialling in' (5-minute, 2000V, other horizons or barriers)
is a NEW prereg after that, never a tweak inside this one. NOT SHOWN = no cell passes: say exactly which (e.g. 'calibrated but never
confident enough', 'confident but not after costs'); it parks under co-025.

## Addendum 1 (2026-12-09 evening, before any look; user: 'Go back to 2010')
- Training starts 2010-10 instead of 2016-10: TRAIN = 2010-10..2019-06 (calibration 2019-H2 and the 2020 explore test unchanged).
- 2010-10..2016-09 comes from the vault contract minute bars `scratch/stat_model/bars_1m_vault/NQ*.parquet` (wl-131; NEVER bars_1m),
  rolled as `scripts/quant/roll_full.py`; 1-minute and longer time bars are built from minute bars over the WHOLE span (2010-2020) so
  every year has the same construction (no tick-built time bars). Delta (ask_volume - bid_volume) is used only where populated; its
  coverage by year is printed in `build` (outcome-free); unpopulated years carry NaN for delta.
- 500V: 2010-2016 needs trade records; if the vault .scid / records allow building 500V bars read-only, they are built the same way as
  bars500 and stated; otherwise the 500V cell trains from 2016-10 and that is reported as a difference between cells.
- The 2010-2016 vault is used here for TRAINING, so it is no longer a holdout for this family; the confirm stays 2021-01..2025-05-16
  (user's go). Other families' vault status is unchanged.

## Addendum 2 (2026-12-09 evening, before any look; user: why stop at 2020, 'a volatile year')
- One unusual test year is replaced by a walk-forward over FOUR test years: for each Y in 2017, 2018, 2019, 2020: train 2010-10..(Y-1)-06,
  calibrate (isotonic + tau) on (Y-1)-H2, test on year Y. Each fold uses only data before its test year.
- The counted test per cell (still 10 cells, Holm 0.10) is on the POOLED test fires of 2017-2020 (day-block bootstrap over all test
  days); every year is also reported on its own (a pass carried by 2020 alone is reported as such and is not a PASS: at least 3 of
  the 4 years must have a positive mean net).
- 2021-01..2025-05-16 stays untouched as the one confirm (user's go); 2025-05-17..2026-06-14 stays sealed; after a confirm, the model
  is refit through the newest data before any forward paper log.

## Addendum 3 (2026-12-09 evening, after the outcome-free build, before any label is read): the builder's calls, accepted
- Minute bars: front contract per date from roll_NQ.parquet (roll_full.py), vault files to 2016-09, bars_1m after 2016-10-02; empty
  minutes carried flat with zero volume; 68 thin-contract sessions + 2016-09-12..30 (NQZ16 only in bars_1m) dropped. 4h = 5 bars a
  session (the partial 14:00-17:00 bar dropped). Delta NaN in 2010 (2% populated).
- A sample needs ATR14 >= 1.0 point (4 ticks, the data's resolution floor, hr-044); this drops much of 1m in 2010-2017 (kept, reported).
- 1m paths are walked on minute bars (no ticks before 2016-09); only 500V on ticks. Entry = next minute's open (time bars), stop / target
  1 ATR from the entry; both barriers in one step = 'no move' label with a tie flag, and the trade is stopped. Flat 15:50 for 09:30-15:50
  entries, else 16:59; label horizon cut the same way.
- Fixed LightGBM (lr 0.05, 15 leaves, feature 0.5, bagging 0.8, L2 10, <= 400 rounds, early stop 30 on the last 15% of train days,
  min leaf max(20, n/1000)); 1m train strided x4, 500V x2 (calib / test never strided).
- Null = model outputs shuffled across test days matched by clock position (paths, tau, costs real). Holm over the 5 learner-A cells now.
- 500V has no 2017 fold (bars500 starts 2016-10): its year rule is 3 of 3 (2018-2020). Building 500V from vault ticks is a separate job.

## Addendum 4 (2026-12-09 night, before learner B reads any label): learner B as built
`scripts/edge_plan/next_move_seq_nn.py`: 25,183 parameters; 64 bars x (5 features + 5 missing masks), centred with fixed constants,
clipped +/-6; 3 residual dilated Conv1d blocks (32 ch, k 5, dilation 1/2/4) + 1 pre-norm transformer layer (d 32, 2 heads, ff 64,
attention dropout 0 for CPU speed) + head (mean pool + last bar + time of day sin/cos + day-of-week embedding, Linear 32, dropout 0.1).
AdamW 1e-3, wd 1e-2, batch 512, <= 15 epochs, patience 3 on learner A's early-stop split, grad clip 1.0, one fixed seed. Everything
else (folds, strides, calibration, tau, fires, trade, null) is learner A's code (refactor reproduced A's 4h cell exactly). The counted
family is 10 tests: PASS uses Holm over A's 5 + B's 5.

## Addendum 5 (frozen 2026-12-10 02:45 ET, before the rerun): bug-fix rerun of both learners
Why: looks 1172 (learner A) and 1173 (learner B) ran on a minute cache laid out in four contract blocks instead of date order
(fixed in `order_sessions`, caches rebuilt and verified). The ATR, the 64-bar windows and the prior-20-session references were
stale for about the first 20 sessions of each block. Their numbers are superseded; the files are kept as `*_prefix_20261209.*`.
The rerun: same 10 counted tests, same folds, same Holm 0.10, no code change to either learner. Learner A first, then B (B's
family Holm reads A's file). The time-bar label caches are deleted so every label is recomputed; the 500V labels never depended
on the minute order and are reused. Each rerun logs a NEW look (the old `look.json` / `look_B.json` are moved aside).
An independent code review (Sonnet, outcome-free, 2026-12-10) found no lookahead, fold, walker or ordering defect. Reading notes
from it, no rule change: (1) the "calibration honest" gate (hit rate within 5 points of predicted confidence) is biased toward
FAIL because the isotonic fit and tau share one calibration window; with the 4h window's 24-31 top-5% bars it fails 75-92% of
the time even for a perfectly calibrated model with skill, so a gate failure on 4h or 1h is NOT read as dishonest confidence;
the gap is reported with the calibration bar count. It cannot create a false PASS. (2) tau can sit on an isotonic plateau, so
more than 5% of bars can fire; a cell whose calibration fire share exceeds 0.075 is flagged in the write-up.
