JOB J174 (Hydrogen Medium build): make the B0 account card take ONLY what Sim1 would actually order. The user gave the go on 2026-12-02: "Yea fix the card". OPEN_DECISION b0_card_sim1_refusal_parity_20261202 has the evidence; also read /tmp/claude-1000/-home-mmoniz-trading-journal/0ab997bd-ba06-4f3a-8659-98dfe707c14b/scratchpad/opus_critique_rows242_243.md (the "B0 card != Sim1" part). Worktree ../tj-hydrogen-J174 (branch hydrogen/J174-card-parity) from main. You never merge. Under 150 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J174.md.

THE PROBLEM:
- The card (scripts/fire_sim/unified_account.py, the J146 live-like engine) still TAKES setup types that Sim1's order path refuses:
  - SIM1_STEPDOWN-DEMOTED types (latest performance_audit SIM1_STEPDOWN row per type; ~45-47 as of 12-01);
  - server/services/setupEligibility.js MARKET_MECHANICS_SIM1_EXCLUDED (BRACKET_BREAKOUT_*, added 2026-11-22);
  - CAPITAL_EXPOSURE_OVERRIDE (GLOBEX_VWAP_FADE_LONG, IB_BULLISH).
- Proof: order_placements has 0 ENTRY orders for those types on 11-23..12-01, while the card took STACK_VOL_BREAK_LIVE_LONG (11-24 / 11-25) and FAILED_AUCTION_SHORT (11-30).
- First-order size: 240 of 805 taken trades, -$6,242.

HARD RULES (on top of COMMON):
- NO live / server / order-path changes, no server restart, no DB writes. This changes only what the CARD replays.
- Read docs/TRADE_PREVENTION_REGISTER.md first (hr-073). The card must mirror the live gate family. It does not add a new gate.
- Reuse the REAL refusal logic (hr-022): do NOT retype the lists in Python.
  - Write scripts/fire_sim/export_sim1_refusals.mjs. It imports server/services/setupEligibility.js (and whatever function the live order path actually calls to refuse a type: trace it from server/services/sierraChart/ orderEligibility / the entry path; grep repo-wide, cv-107).
  - It writes scratch/fire_sim/sim1_refusals.json: per setup type, refused yes/no, the reason, and the date it took effect (step-down row date / addedDate).
  - Also include anything else the live path refuses at the type level that the card does not already model. List them in the report.
- Blind SIM_FORWARD_TEST streams: counts only (they are already removed upstream; keep it that way).
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...

BUILD:
1. unified_account.build: a new b0_reason SIM1_REFUSED (bit 128 in the reason bits) for fires of refused types, applied INSIDE the live-like engine before the day switch's TAKE decision, as live refuses before placing.
   - A refused fire never occupies the book: no BUSY, no DLL contribution.
   - It must not change the day-switch inputs. The live switch sees all candidate fires; check how live computes it and mirror that. Report what you found.
   - Main line ("today's rules", the card's stated design): TODAY's refusal set applied over the whole window, like L1.
   - Reported second line ("as-of"): each type refused only from the date its refusal took effect. Show both totals, max drawdown, the worst day and the first $2k EOD trailing breach.
   - Update the card note and layers text.
2. A nightly PARITY CHECK (hr-001, so this cannot drift silently again), on forward days (>= the card's forwardStart):
   - per day, the card's TAKEN fires vs Sim1's actual ENTRY orders (order_placements purpose='ENTRY' joined to active_setups by setup_id; cv-121);
   - write scratch/fire_sim/b0_sim1_parity.json: matched / card-only / Sim1-only, each with reasons;
   - the card shows a one-line parity status (phone + app, cv-103: a mismatch is visible, never hidden). Expected small mismatches (latency, fills) are listed with the reason, not hidden.
3. Keep everything else byte-identical. Identity: with an EMPTY refusal set, the card reproduces today's card exactly (taken set, P&L, curve).

VERIFY (verbatim output):
a. The identity test (empty refusal set == current card).
b. New card totals, both lines: total, trades, max drawdown, worst day, first $2k breach; by strategy_family.
c. Forward parity 2026-11-25..12-01: card TAKEN vs Sim1 ENTRY orders (counts per day + every mismatch with its reason).
d. Run the card publish in the worktree only (COMMON realpath rule: write nothing to main). lint:frontend + build if any UI file changed (hr-049).

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The numbers.
- The list of live type-level refusals you found and how each is mirrored.
- Questions for Claude.
