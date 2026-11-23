# Model and test names: glossary (2026-11-23)

Why: the project accumulated shorthand ("Model G", "Head 2", "J17", "A30"...) that does not say what a thing does. The user asked on 2026-11-23 for more distinct names. **Use the plain name in anything the user reads** (chat, Monitor page cards, summaries). The old shorthand stays valid as an identifier: file names, database keys, claim slugs, ledger families, signal names and the FROZEN preregistrations keep it, so nothing breaks and no frozen record is edited. Search either name here to translate.

## The three trading-engine pillars (docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md)

| Plain name | Old shorthand | What it does |
|---|---|---|
| **Globex Regime Gauge** | Model G (1A FFD + 1B HMM) | Says which overnight regime we are in (quiet / mid / wild) from volatility; skip-only input for overnight fires. Today = the plain "EWMA volatility >= rolling P67" rule (the HMM lost its test, parked). |
| **Trade Manager** | Model T | Stops, targets, let-it-run and adds for an OPEN trade. Stage A (the simulator) is built; the live pieces are tests, not rules. |
| **Risk Governor** | Model R | How many contracts, when to skip (VAR_VETO), halt, or flatten (kill) against the evaluation rules. Shadow only, 1 MNQ cap. |

## The market-state model (docs/MARKET_STATE_MODEL_PLAN_20261116.md)

| Plain name | Old shorthand | What it does |
|---|---|---|
| **Range Forecaster** | Head 1 (structure model) | Forecasts how big the next hour's move will be (not its direction). Works. |
| **Direction Reader** | Head 2 (Stage 1a depth, Stage 2 ticks) | Tried to predict direction from order flow / ticks. Failed; parked. |
| **Take/Skip Filter** | Head 3 | ML gate that skips weak fires. Failed its dev gate; parked. |
| **60-Minute Watch** | H60 | The blind 60-minute-ahead watch log (counts only, no P&L shown). |
| **Market-State Engine** | MSM | The whole family above plus its live sidecar. |

## Tests and tracks

| Plain name | Old shorthand | What it is |
|---|---|---|
| **Blind Sim1 Reads** | A30, A30b, A30c, A30d (SIM_FORWARD_TEST) | The 12 setups trading on Sim1 whose P&L stays hidden until each reaches its read (30 or 60 resolved fills). |
| **Let-It-Run Exit Test** | T-run (RUNNER_PLAIN / RUNNER_SNAP) | At the first target touch, when volatility is expanding, hold on (original stop, or stop moved to lock the gain) vs the designed exit. |
| **Later-Entry Test** | later-entry shadow (J15 / J15b) | Does entering the tell 90 s late, or the liquidity pull 60 s late, beat entering at the live lag? |
| **Tight-Stop Test (Liquidity Pull)** | VACUUM_EXP x0.75 tight-stop (J23) | Liquidity-pull stop at 0.75x the designed distance vs designed. |
| **Contango-Skip Test (Failed Sweep Reversal)** | FSR contango skip (J27) | Skip failed-sweep-reversal in the day session when the VX curve is in steep contango. |
| **Sim1 Step-Down** | SIM1_STEPDOWN (J16) | Automatic pull-back of a Sim1 setup to shadow when its last 20 real fills are clearly losing; re-promotion is manual. |
| **VX Curve Tags** | fire_vx_tags / vx-box | Each fire stamped stress / neutral / contango from the 15-minute-delayed VX curve. |
| **Tight-Wall Filter** | swing10 | Opening-hour fades that sit in a tight wall of nearby levels (one of the few passes; forward counting). |
| **Overnight Flow** | OVN order-flow, OVERNIGHT_ORDERFLOW | The overnight order-flow setup. |
| **Live-Speed Band** | LIVE band (J9 / J18) | Simulation priced at the measured real order delay; the leaderboard headline. "Fast-fill band" = the old REALISTIC 15 s; "slow-fill band" = STRESS. |
| **Every-Fire Board** | fs-box, fire_sim leaderboard | Tick-level replay of every setup fire, shrunk by family. |
| **Model Test History** | mh-box, "Tested models (history)" | Charts of past model tests with verdicts. |

## Hydrogen job numbers

`J1`..`J29` are just the order Claude queued jobs for Hydrogen (scripts/hydrogen_queue/job_J<n>_*.md). Refer to a job by what it did, not its number: J7 / J24 = QA reviews; J9 = live-lag + delay sensitivity; J15 / J15b = later-entry + let-it-run tracker; J16 = Sim1 Step-Down; J17 = Monitor cards; J18 = Live-Speed Band headline; J20 / J21 = Globex exit tests (none held up); J22 = bigger-picture context gates (none held up); J23 = Tight-Stop Test tracker; J25 = early-stop (futility) checks; J26 = clean VX regime re-test (none held up); J27 = Contango-Skip Test tracker; J28 = limit vs market entry (no gain); J29 = guard-skipped entries become shadow fires.

## Where the old names must stay
Frozen preregistrations (docs/*_PREREG_*.md), claim slugs, ledger families, performance_audit signal types, DB tables / columns, card ids (fs-box, mr-box, vx-box, mh-box, tw-box, oa-box), file names. Changing them would break records or code.
