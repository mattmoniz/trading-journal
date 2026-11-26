# Self-improvement loop: design input (2026-11-25, NOT a prereg)

User asked how "AI recursive self-improvement" can drive the app toward the most profit. Claude's frame: a closed loop
(propose -> honest test -> keep what beats the champion forward -> repeat); the danger is an automated overfitting machine.
Argon (Gemini) critique, pasted by the user, adopted as the starting design with Claude's notes. Scope AFTER the Sunday
2026-11-29 switch go-live; the live switch stack becomes the first champion.

## Adopted (Argon)
1. 3-tier roster assigned NIGHTLY BY RULE (not by hand-picked names): Tier 1 prop-ready (positive rolling shadow expectancy
   AND p95 single-trade loss within the prop risk limit), Tier 2 Sim1 / big-account only (positive but losses too big for a
   $2,000 trailing drawdown), Tier 3 shadow quarantine (benched by default; graduates only on positive shadow results).
   Nothing is deleted (user: setups rest, they are not dead).
2. Nightly shadow tournament in scripts/fire_sim/unified_account.py: Book 0 champion; Book 1 zero-tuition (start benched
   until prior-window shadow > 0); Book 2 prop-sized core; Books 3-4 = the only two challenger slots. Rank by
   Prop Score = net - 1.5 x max trailing drawdown (the 1.5 is a stated user/business choice, revisit).
3. Score challengers ONLY on disagreed fires (paired, day-blocked). Fast kill (~10-15 disagreed fires, delta < -1.5 sigma or
   drawdown worse by > $500); careful promote (>= 25 disagreed fires over >= 15 sessions, delta > 0, day-block CI80 > 0,
   drawdown <= champion). Thresholds to be set in a prereg, derived from data where possible (hr-003).
4. Weekly AI review may NOT invent rules from one week: it checks execution drift (Sim1 broker vs fire_sim), tier breaches,
   tournament promote/kill. Complexity cap: at most 3 live gating layers (day switch, in-day brake / DLL, one regime or
   signal veto); a new filter must beat and REPLACE a layer (one in, one out).

## Claude's notes before building
- Argon's figures (S2 + off-day + DLL -$3,135; five units -$7,069 before benching) come from J98, which is UNAUDITED
  (finished in ~10 min); verify on Sunday before using them.
- Tier membership must be computed by rolling rules each night; naming winners from this same history is curve fitting.
- The $400 p95 loss limit and the 1.5 drawdown weight are business choices tied to the prop account rules; label them so.
- Real / evaluation accounts and the sealed hold-out stay human decisions.

## Argon follow-up (operating cycle + timeline) and Claude's resolution
- Cycle: intraday only Book 0 (champion) sends Sim1 orders via the switch gate; every other fire writes a SHADOW row;
  nightly batch scores Books 0-4 on the same fires (disagreed-fire delta + Prop Score); weekly: auto-kill / promote check,
  promotions touching real / eval accounts need the user.
- Timeline (Argon): week 1 stop the bleed; weeks 1-2 build the tournament; 3-8 weeks per challenger (slow setups 3-6 months);
  ~1-2 genuine upgrades per quarter.
- CHANGE (Claude): the tiered roster / zero-tuition default is NOT switched on live on Sunday. It starts as challenger
  Books 1-2 from day one (it disagrees with the champion on many fires, esp. level fades, so a verdict comes in ~2-3 weeks);
  choosing the quarantine from this same history would be the curve fitting the loop exists to prevent. Sunday's live
  champion = audited S2 switch (+ off-for-the-day + DLL).
- J98 (S2) and J100 (skip SHADOW rows) are unaudited (minutes-long Gemini runs); the tournament depends on J100, audit first.
- Nightly scoring runs in scripts/msm/nightly.sh (unified_account.py), not the 21:45 watch job.

## Argon: keep the home runs (2026-11-26)
- Prop Score already favors asymmetric 1-MNQ winners (big net, small drawdown) and penalizes wide-stop gambling.
- Challengers should target "small loss, big runner" levers: regime / time filters (VIX1D/VIX, VX1/VX2) and trend-ride exits on
  convex setups (ODTE_ORB to 15:55, AMT_TELL, OPEN_DRIVE).
- "House money" gear (Phase A: 1 MNQ Tier 1 only on a fresh $2k-DD prop account; Phase B: after a +$2-3k cushion, unlock Tier 2 or
  1 -> 2 MNQ) = a USER decision about real/prop risk and contract size (cv-064: the user trades exactly 1 MNQ today); the loop
  must never scale size on its own.
- Note: ODTE_ORB_LONG 2026-11-25 +$1,101.50 was a SHADOW row (cap-skipped, 450-pt OR), not a traded result.
