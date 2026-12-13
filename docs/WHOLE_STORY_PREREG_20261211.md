# The whole story at a heads-up moment: book pulls / stacks / pools / absorption with impact and aggressor flow (row 452) — pre-registration

Family / claim: `whole_story_20261211`. Script: `scripts/tape_state/whole_story.py`. Frozen 2026-12-11 08:05 ET, before any outcome is read.

User (2026-12-11 ~08:00): "Look at ... if brokers are pulling huge orders at moments too ... You're not gonna need huge volume to push through.
You gotta look at everything with the liquidity pools, the aggressor volume, who's winning, who's pulling back. You gotta look at the whole story."

## Data
- The 97 TapeLens replay days with a full baseline, 2026-07-24..2026-12-09. Each day has 500-contract bars with the book at bar end, classified by `states.classify`.
- NQ ticks for IA / OI (row 451's functions). The 15-minute decision times and HEADS-UP flag are the same as row 451 (LEARN per-hour cutpoints from row 451's rows).
- These days lie inside row 451's CHECK window. The IA / OI direction there is already known (fade). The BOOK features are new.

## Features (over the TapeLens bars that close in the 15 minutes before T; + = up pressure)
- `PULL_BAL` = (ask contracts pulled - bid contracts pulled) / (sum).
  - Ask pulled per bar = max(0, prev askK - askW_now - buyW). Bid side mirrored.
- `STACK_BAL` = (bid contracts added - ask contracts added) / (sum).
  - Added = max(0, W_now + traded inside the window - prev K).
- `BIG_PULL_NET` = the count of LARGE-tier pulled bars moving up minus those moving down.
- `ABSORB_NET` = absorbed-seller bars (st -3) minus absorbed-buyer bars (st +3).
- `REFILL_NET` = bid refill marks minus ask refill marks.
- `DEPTH_IMB` = log((bidK + 1) / (askK + 1)) at the last bar (the resting pools within 10 levels).
- `FLOW` = the sum of TapeLens flow (+ = bids added / asks pulled).
- Plus row 451's `IA` and `OI` from ticks.
- Outcome: fwd30 as in row 451.

## Reading (describe-first; about 97 days cannot carry a verdict)
1. The daily IC of each feature with fwd30, at HEADS-UP and at all samples, per session, in the first half (48 days) vs the second half
   (49 days) of the depth days.
2. **The whole story of the easy push.** At HEADS-UP moments, take the fade side: -sign(IA) in RTH, -sign(OI) in Globex.
   - Split by whether the book explains the easy move (the pushing side's opposite liquidity was pulled, PULL_BAL in the push's direction)
     or not (the pusher ate real size).
   - Report the oriented fade fwd30 (points), n, and the halves.
3. **One combined rule, chosen on the first half and read on the second.** fade-sign AND the single book feature (of the 7) whose first-half
   split gives the largest fade improvement with at least 40 moments. Report the second half's $/trade (30-min hold, costs) and n.
- Anything found is a LEAD for a frozen forward test (the book only exists from 2026-07), never a pass here.
