# Forward-test portfolio policy (2026-11-26)

User go 2026-11-26 ("Yea set it up") after Claude noted that ~40 forward tests / logs run at once, so at a 10% bar several would "pass" by luck if each is judged alone.

## Rule (Benjamini-Hochberg false-discovery control, q = 0.10, per calendar quarter)
1. Every forward read reports, next to its own pre-registered verdict, ONE one-sided p-value for its primary question (day-block bootstrap or the test's own method), and appends a row to `docs/forward_portfolio_results.json` (`id`, `name`, `prereg`, `read_date`, `quarter`, `p`, `own_verdict`, `direction`).
2. A forward test is only PROMOTABLE (to Sim1, the tournament champion, or a live change proposed to the user) if (a) it passes its own prereg AND (b) it survives Benjamini-Hochberg at q = 0.10 across ALL reads recorded in the same quarter (re-checked whenever a read is added; a survivor can lose its status when more reads land that quarter, and the board says so).
3. Shadow tournament promotions keep their own Holm rule (Amendment 1) and additionally count as one read each in this portfolio.
4. Not a reason to stop logging: a test that fails the portfolio check keeps running if its prereg allows a second read.
5. The Monitor research board shows the live count of forward tests, how many could pass by luck at a 10% bar (count x 0.10), the reads recorded this quarter and the BH survivors. Counts only; no outcome before a read.

## Why BH and not Holm
Holm controls the chance of ANY false pass and would starve a 40-test pipeline; BH controls the expected SHARE of false passes among the passes (standard for research pipelines). Individual preregs keep their own stricter rules where they have them.
