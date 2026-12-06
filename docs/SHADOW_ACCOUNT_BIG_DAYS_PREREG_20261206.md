# The paper account's biggest days: what they look like and why (register row 341)

Written 2026-12-06, after 08:30 ET, before any number is read. Family `shadow_account_big_days_20261206`.
Script `scripts/fire_sim/big_days_anatomy.py`.

User, 2026-12-06: "Can you check when the shaddow account has its largest pnl days and the shape the day and other factors that would
lead to more positive pnl like why are all those levels so close and all firing positively and other days they don't yet"

## 1. What is read

- The "all on" paper account behind the phone's Models card: every real fire (ACTIVE + SHADOW) of the window 2026-07-09..2026-12-04
  (107 sessions, about 10,700 fires), one MNQ each, realistic fills, $2 a round trip. Candidate set and dollars come from the card's own
  builder (`unified_account.build_context`, hr-022), not a second copy.
- Blind forward streams stay blind: a fire of a blind type on or after that type's blind date keeps its place in the counts but its
  dollars are removed before anything is summed (the card's `blindTypes`, every `is_sim_forward` row from its added date, GRIND_UP_LONG,
  BREAK_RUN_*). Daily totals are therefore the non-blind account.
- The day's shape needs the NQ minute bars of those 107 sessions (2026-06-15 onward, after the held-back year; the held-back year
  2025-05-17..2026-06-14 is not touched). The user's request is the go for this read and for nothing else on those bars.

## 2. What is measured

Per session: the account's dollars; number of fires; share long / short; share of winners; NQ's cash-session move (open to close) and
range, each as a share of the 20-session average range; how one-way the day was (|close - open| / range: 1 = one-way, 0 = came all the
way back); profile shape (the time median of the minute closes in the upper third of the range = P, lower third = b, else D); and what
was known early (overnight direction, the gap from the prior close, the first hour's range).

"Levels so close": fires are grouped into EPISODES, runs of same-direction fires on one session with no gap over 10 minutes between
neighbours (5 and 20 minutes shown beside). Per episode: number of fires, the price span of their entry levels, and whether its fires
won or lost together.

## 3. How it is read (a description, both ends, every day)

1. The 8 best and the 8 worst sessions side by side, with the measures above. Looking only at the best days would make any shared
   trait look like a cause.
2. Every session, not just the ends: the link of the day's dollars with each measure (rank correlation and thirds), 107 sessions.
3. Episodes: dollars a fire by episode size, how often an episode's fires all win or all lose, and how much of a big day comes from its
   largest episode.
4. Early signs get their own table, because only something known before the trades can become a rule.

One look, ledger tests = 0 (description). Nothing here is a rule or a gate. About 20 links are computed on 107 sessions, so one or
two will look strong by luck; anything that looks useful is a lead that needs its own registered forward test.

## 4. What I expect, said before the read

- The best and the worst days are both days with large same-side episodes: many near levels reached by one move are one bet counted
  many times.
- The sign depends on whether the day turns back (fades win) or keeps going (fades lose), which is known only afterwards.
- Odds that an EARLY sign separates good from bad days beyond luck: about 1 in 5.

## 5. Next-step tree

- A clear early sign: register its forward test (frozen rule, log-only tag), the user's call.
- Only after-the-fact traits: say so; the useful output is then about counting (how many separate bets a day really holds) and about
  size on episode days, as a note for the Sim1 roster review.
- Nothing: parked with what could not be shown.

## 6. Result (look 983, 2026-12-06 after 08:42 ET; `scratch/fire_sim/big_days_anatomy/result.json`, `audit.json`)

A description of one window, 2026-07-09..2026-12-04. Nothing here is a rule.

**The account.** 107 sessions, 10,660 fires (the fire table already drops every blind type from its blind date, so no blind dollars were
present). Total -$22,388 (the card shows -$22,204; day by day the two agree within $1 on 101 of 107 sessions, the rest is the card's
overnight profit-lock adjustment and 7 fires). 43 of 107 sessions up; average -$209 a session. Long fires -$20,865, short fires -$1,523;
level fades -$14,926, the rest -$7,462; cash hours -$19,919, overnight -$2,469. The pool grew from 33 fires a session in July to about
150 in December and the day-to-day spread from $530 to $1,450, so the biggest days in dollars are all from October on.

**Best and worst days side by side.**

| | Best 8 | Worst 8 |
|---|---|---|
| Dates | 10-30, 11-05, 11-12, 10-15, 11-16, 12-01, 10-12, 10-16 | 08-28, 11-19, 10-19, 11-24, 10-20, 10-02, 11-04, 11-23 |
| Dollars | +3,104 to +1,648 | -3,362 to -1,744 |
| How one-way the cash session was (0 = came back, 1 = one way) | 0.43 to 0.96 | 7 of 8 between 0.10 and 0.35 |
| Who made or lost it | the side that went with the day (11-05: NQ down 3.3 usual ranges, shorts +4,716, longs -1,824) | both sides lost on 7; on 11-19 (one-way down) longs lost 3,353 |
| Share of winning fires | 36% to 58% | 31% to 39% |
| The open against the prior close | 7 of 8 opened lower | 5 of 8 opened higher |

**Every session.** How one-way the day was is the strongest trait known afterwards: rank link +0.30 (90% band +0.14 to +0.44); by
thirds -$645, -$93, +$114 a session. Fires that go with the day's move against fires that go against it, dollars a fire: one-way days
+20.6 (49% win) against -21.0 (31%); middle +10.7 against -11.3; days that came back -1.3 against -5.8. The size of the day does not
matter by itself (+0.03). Profile shape: D 65 sessions -$102, P 29 sessions -$283, b 13 sessions -$582 (too few to judge).

**"Levels so close".** A median session has 101 fires on 29 different levels. The levels come in families built from the same few
numbers (yesterday's high, low and close; the first minutes of the day): prior-day levels, the two pivot sets, the opening ranges, the
initial balance. A move therefore reaches several at once. Same-side fires chained with no gap over 10 minutes: 3 to 5 fires span a
median 35 points in 9 minutes; 10 or more span 146 points in 42 minutes. They do NOT usually win together: two fires of one episode have
the same result 56.7% of the time, against 52.3% for two fires of one session and 51.7% for any two. An episode of 3 to 5 is all
winners 17% of the time and all losers 26%; of 10 or more, never all winners. Dollars a fire by episode size: one -2.72, two +4.88,
3 to 5 +1.09, 6 to 9 -4.77, 10 or more -5.41 (5-minute and 20-minute chaining say the same). So the all-green cluster is what a day
that keeps going looks like for the fires on its side; closeness by itself predicts nothing.

**The one early sign: where the day opens against yesterday's close.** Gap = cash open minus the prior cash close, as a share of the
usual range; thirds cut at -0.26 and +0.31.

| Cash-hours fires | Opened lower (36 sessions) | Flat (35) | Opened higher (36) |
|---|---|---|---|
| Account dollars a session | +108 (22 up) | -212 (13 up) | -455 (8 up) |
| The same without the 5 best and 5 worst sessions | +12 | -156 | -402 |
| Short fires, dollars a fire | +4.64 (1,500 fires) | -3.36 (1,067) | -9.84 (1,332) |
| Short fires, total | +6,963 | -3,581 | -13,102 |
| Long fires, dollars a fire | -1.84 | -3.24 | -2.25 |

- It sits in the short fires only. Rank link of a session's short dollars a fire with the gap: -0.36 on 104 sessions (-0.32 before
  2026-10-12, -0.44 after; -0.38 without the contract-roll days).
- 4 of the 5 full months agree (September does not); all 8 of the largest level families agree.
- Slid calendar (the gap of 1 to 20 sessions earlier or later): links between -0.15 and +0.27, mean +0.01. The real one stands apart.
- The gap says nothing about the cash session's own direction (link +0.05), so this is about how short entries fare, not about the day.
- Overnight direction (-0.37) and where the open sits in yesterday's range (-0.36) say the same thing. The first hour's range: nothing.
- Independent re-computation (a Sonnet helper, another bar file, own code): same cut points, the same table for the lower-open third to
  the cent, the same sign in all 8 families, link -0.33.

**How to read it.** About 20 links were looked at and this one was not predicted. It is large for 107 sessions and survives a 20-fold
allowance, but it is one five-month stretch, found afterwards. My odds that it holds on other data: about 1 in 3. The synthetic older
rows cannot test it (226 cash-hours shorts before the held-back year, mostly another kind of setup).

**Against what I expected (section 4).** Wrong: near levels are not one bet counted many times (agreement 57% against 52%), and the
worst days are not trend days that ran the fades over; 7 of the 8 worst are days that went nowhere. Right: the best days are decided
by the day keeping going, which is known afterwards. An early sign did show, against my 1 in 5.

**Next steps (section 5).**
1. History: test the gap sign for short entries at prior-day and pivot levels on the 10-year bars (to 2025-05-16), as its own
   registered row with the rule frozen first. My pick for the next test.
2. Forward: a log-only tag on cash-hours short fires (opened higher / flat / lower), read once at a fixed count. Needs the user's go
   (a live change and a flat restart).
3. No change to Sim1 or to the card from this row.
