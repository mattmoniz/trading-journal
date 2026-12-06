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
