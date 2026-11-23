# Pre-registration: post-stop cooldown / consecutive-stop halt (written 2026-11-23, BEFORE any run)

Origin: the 2026-11-23 post-spike session (6 liquidity-pull / tell stop-outs inside 90 minutes) and Hydrogen's handoff (repeat fires within 30 min of a prior fire: -$2.90 / fire, n 224, vs first fires +$11.79). Claim vacuum_exp_post_loss_brake_explore_20261123 is INCONCLUSIVE (removal-only, in-sample C, 10 days). Hydrogen J32 gave the correct design; this prereg freezes it. User go 2026-11-23 ("queue the post-stop cooldown test").

## Populations (outcome-blind)
P1 liquidity pull: ALL `vacuum_live_events` with taken = true (RTH and Globex apart), 2023-03-09..2025-05-16 if the table / simulator reaches that far for onsets (look for the 9,116 explore onsets, scripts/vacuum_live and scripts/vacuum_sim), plus 2026-06-15..2026-11-20 as a separate forward-style block. Outcome per event = net_stop25 x $2 (corr 0.97 with broker fills; points include the $2 cost) on 1 MNQ. SEALED 2025-05-17..2026-06-14 never read.
P2 pooled market-mechanics fires: fire_sim LIVE band, 2026-07-09..2026-11-20, clean filters of leaderboard.load_clean_sim_data, cv-051 flood rows excluded, blind A30 streams excluded, one position per family at a time.

## Arms (frozen)
Sequential simulation over each day's events in time order with ONE open position at a time (a skipped event frees the slot, so later events can be taken: this removes the removal-only bias Hydrogen found). Arms:
- BASE: take every event the slot allows.
- COOL_1: after a STOP-OUT, take nothing for 1 x M minutes, where M = the median holding time (minutes) of the 60 prior sessions' stopped trades of the same family and track (rolling, causal, no look at the current day; first 60 sessions are warm-up and excluded from all arms).
- COOL_2: same with 2 x M.
- HALT_2: after 2 consecutive stop-outs in a session (same family, track), take nothing more that session.
(Winners never trigger a brake.) No parameter is tuned on outcomes.

## Tests (6 total, Holm m = 6): each of COOL_1, COOL_2, HALT_2 minus BASE on P1 and on P2.
Statistic = mean daily $ difference (arm - BASE) with day-block bootstrap (B = 10,000, seed 20261123), one-sided alpha 0.025 before Holm. MDE80 per test printed BEFORE the result. A test "holds up" only if: positive in both chronological halves of its block, Holm-adjusted 95% bound > 0, and it beats the day-block placebo (same number of skipped events per day chosen at random, cv-007). RTH and Globex reported apart; pooled is the primary.

## Read, next steps (co-022)
- Explore blocks are leads only. A passing arm becomes a frozen forward shadow tracker (counts only, no order change) via forward_variants.py, early futility checks, six-week cap 2027-01-04.
- No arm passes AND the realised MDE80 <= 0.015 x ADR20 (about $10 / day): one powered null (co-025). Otherwise INCONCLUSIVE and the brake stays off.
- A live brake would be a live order-path change: user go, flat-broker deploy.
