// Single source of truth for the Model Lineup shown at the top of the phone Models tab and the React Monitor & Learning view (J30, hr-001, hr-019, cv-112).
// Plain names and old shorthands MUST match docs/MODEL_NAMES_GLOSSARY.md (enforced by scripts/test_j30_model_lineup.mjs).
//
// HAND-MAINTAINED FIELD POLICY:
// `lifecycle` ('LIVE' | 'SHADOW' | 'FAILED' | 'PARKED') and its `asOf` date ('YYYY-MM-DD') are the ONLY hand-maintained
// fields in this file. Claude updates `lifecycle` + `asOf` only when a pre-registered read passes, fails, or retires,
// or when the user explicitly promotes/pauses a stream. All counts and testing progress are derived dynamically from
// learning_monitor.json keys via buildModelLineup() under try/catch; an absent key yields "not started" without error.

export const MODEL_LINEUP_GROUPS = [
  'Engine models',
  'Tests running in shadow',
  'Live on Sim1',
  'Data',
];

// Glossary entries in docs/MODEL_NAMES_GLOSSARY.md that represent umbrella/display concepts rather than individual lineup rows.
// Verified by scripts/test_j30_model_lineup.mjs so neither file can drift silently.
export const GLOSSARY_NON_LINEUP_NAMES = [
  'Market-State Engine',
  'Overnight Flow',
  'Real-Speed Results',
  'All-Setups Scoreboard',
  'Past Model Tests',
];

export const MODEL_LINEUP = [
  {
    id: 'model_g',
    plainName: 'Overnight: Quiet or Wild?',
    oldName: 'Model G (1A FFD + 1B HMM)',
    group: 'Engine models',
    what: 'Flags quiet vs wild overnight sessions from volatility',
    lifecycle: 'PARKED',
    asOf: '2026-11-22',
    cardId: null,
    statusFrom: null,
    verdictDate: '2026-11-22',
    verdictSummary: 'parked 2026-11-22',
    glossaryLine: 'Says which overnight regime we are in (quiet / mid / wild) from volatility; skip-only input for overnight fires. Today = the plain "EWMA volatility >= rolling P67" rule (the HMM lost its test, parked).',
    docRef: 'docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md (§3, §10)',
    next: {
      review: 'G1 forward test deferred until non-approximate Globex market-mechanics sample clears MDE; plain EWMA P33/P67 stays the primary regime input.',
      ifConfirmed: 'Propose skip-only overnight gate to user if EWMA-by-segment beats baseline on forward Globex fires.',
      ifFailed: 'Keep parked; optional next test is a vol-only warm-started HMM on explore bars against the EWMA baseline.',
    },
  },
  {
    id: 'model_t',
    plainName: 'Exit & Stop Tests',
    oldName: 'Model T',
    group: 'Engine models',
    what: 'Tests stops, let-it-run exits, and winner adds',
    lifecycle: 'SHADOW',
    asOf: '2026-11-22',
    cardId: null,
    statusFrom: 'forwardVariants.trun',
    glossaryLine: 'Stops, targets, let-it-run and adds for an OPEN trade. Stage A (the simulator) is built; the live pieces are tests, not rules.',
    docRef: 'docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md (§4, §11)',
    next: {
      review: 'Stage A runner + MTM simulation built; Stage B multi-leg add support queued behind forward counts.',
      ifConfirmed: 'Individual frozen variants (such as Hold-Winners Test) graduate only via their own pre-registered forward reads.',
      ifFailed: 'Keep designed exits unchanged; record failed exit variant in register.',
    },
  },
  {
    id: 'model_r',
    plainName: 'Position Size & Halts',
    oldName: 'Model R',
    group: 'Engine models',
    what: 'Shadow contract sizing and prop-floor halt checks',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: 'mr-box',
    statusFrom: 'modelRShadow',
    glossaryLine: 'How many contracts, when to skip (VAR_VETO), halt, or flatten (kill) against the evaluation rules. Shadow only, 1 MNQ cap.',
    docRef: 'docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md (§5)',
    next: {
      review: 'Counts only while forward fires accrue (2026-11-23+). Once forward sample clears MDE, freeze and pre-register test R1 before reading P(pass) or P&L.',
      ifConfirmed: 'R1 passes on forward fires: calibrate c_max and propose stepping up K_cap on the promotion ladder with user go (Sim1 stays 1 MNQ).',
      ifFailed: 'Keep 1 MNQ live cap; inspect VAR_VETO reasons, intraday kills, and VaR_hold calibration.',
    },
  },
  {
    id: 'head_1',
    plainName: 'Move-Size Forecast',
    oldName: 'Head 1 (structure model)',
    group: 'Engine models',
    what: 'Forecasts next-hour NQ move size in RTH (not side)',
    lifecycle: 'SHADOW',
    asOf: '2026-11-17',
    cardId: 'sm-box',
    statusFrom: 'structureModel',
    glossaryLine: "Forecasts how big the next hour's move will be (not its direction). Works.",
    docRef: 'docs/MSM_HEAD1_FORWARD_PREREG_20261117.md, docs/STRUCTURE_SHADOW_MODEL_DESIGN_20261105.md',
    next: {
      review: 'Counts only until 60 live forward sessions complete (R2); R1 historical replay did not pass calibration drift check (2026-11-17).',
      ifConfirmed: 'CI lower bound above 0 and both halves positive: keep as next-hour range display; any consumer needs its own prereg.',
      ifFailed: 'Retire to the hard persistence + clock baseline and log autopsy by decision time and feature group.',
    },
  },
  {
    id: 'head_2',
    plainName: 'Direction Guess (failed)',
    oldName: 'Head 2 (Stage 1a depth, Stage 2 ticks)',
    group: 'Engine models',
    what: 'Tried predicting 15–60m direction from flow & depth',
    lifecycle: 'FAILED',
    asOf: '2026-11-17',
    cardId: null,
    statusFrom: null,
    verdictDate: '2026-11-17',
    verdictSummary: 'Not passed 2026-11-17 (Stage 1a & Stage 2)',
    glossaryLine: 'Tried to predict direction from order flow / ticks. Failed; parked.',
    docRef: 'docs/MSM_HEAD2_STAGE1A_RESULT_20261117.md, docs/MSM_HEAD2_STAGE2_RESULT_20261117.md',
    next: {
      review: 'Final verdict 2026-11-17: Stage 1a (6 depth cells, look 415) and Stage 2 (3 tick cells, look 412) all failed. Stage 1b and Stage 3 not licensed.',
      ifConfirmed: 'N/A — failed pre-registered gates and parked.',
      ifFailed: 'Parked (H15_k2 and 15 s OFI/micro-price are powered null #1 under co-025). Any revival needs a new prereg on fresh sessions.',
    },
  },
  {
    id: 'head_2_forward',
    plainName: 'Order-Book Tape (Self-Retraining Shadow)',
    oldName: 'Head 2 Forward (J104)',
    group: 'Tests running in shadow',
    what: 'Self-retraining order-book OFI + micro-price forward shadow',
    lifecycle: 'SHADOW',
    asOf: '2026-11-25',
    cardId: null,
    statusFrom: 'msmHead2Forward',
    glossaryLine: 'Scores 5 s RTH order-book OFI + micro-price divergence at 15 s delay, retraining weekly on 2026-11-18+ sessions only (counts & generation status only until read).',
    docRef: 'docs/MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md',
    next: {
      review: 'Counts + refit generation status only until >= 60 clean forward sessions (or 2027-01-06 6-week cap blind futility check).',
      ifConfirmed: 'Day-block IC CI > 0 AND cost-aware 1-MNQ LIVE-band P&L > 0 in both halves: frozen-parameter follow-up review.',
      ifFailed: 'Powered null #2 under co-025 (MDE <= 0.015 ADR20): retires Head 2 touch-book OFI / micro-price family (user revives only).',
    },
  },
  {
    id: 'head_3',
    plainName: 'Skip-Bad-Trades Filter (failed)',
    oldName: 'Head 3',
    group: 'Engine models',
    what: 'ML take/skip gate on RTH fires; failed DEV gate',
    lifecycle: 'FAILED',
    asOf: '2026-11-18',
    cardId: 'mh-box',
    statusFrom: 'modelHistory',
    verdictDate: '2026-11-18',
    verdictSummary: 'Not passed 2026-11-18 (DEV Gate D)',
    glossaryLine: 'ML gate that skips weak fires. Failed its dev gate; parked.',
    docRef: 'docs/MSM_HEAD3_DEV_RESULT_20261118.md',
    next: {
      review: 'Final verdict 2026-11-18 (look 420): DEV Gate D failed (no gain over static setup family + distances). No prospective spend or nightly wiring.',
      ifConfirmed: 'N/A — failed DEV Gate D and parked.',
      ifFailed: 'Parked. Revival only via a new prereg (e.g. heat/MAE exit conditioning or Globex Stage 2G) on fresh data.',
    },
  },
  {
    id: 'h60',
    plainName: '60-Min Move Watch',
    oldName: 'H60',
    group: 'Engine models',
    what: 'Blind 60-min direction fire log; P&L stays sealed',
    lifecycle: 'SHADOW',   // Claude audit 2026-11-23: the watch-only log still counts every night (Gate A failed, no decisions use it) - SHADOW, not PARKED
    asOf: '2026-11-23',
    cardId: 'h60-box',
    statusFrom: 'msmH60Watch',
    verdictDate: '2026-11-17',
    verdictSummary: 'Gate A failed 2026-11-17; blind fire log only',
    glossaryLine: 'The blind 60-minute-ahead watch log (counts only, no P&L shown).',
    docRef: 'docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md',
    next: {
      review: 'Gate A failed 2026-11-17 (look 414: first half negative). Watch-only fire log runs nightly; P&L stays sealed.',
      ifConfirmed: 'Only a new prospective prereg written before reading 2026-11-18+ sessions can re-test it.',
      ifFailed: 'Stays parked (second powered null retires it under co-025); never places orders.',
    },
  },
  {
    id: 'trun',
    plainName: 'Hold-Winners Test',
    oldName: 'T-run (RUNNER_PLAIN / RUNNER_SNAP)',
    group: 'Tests running in shadow',
    what: 'Holds past T1 when volatility expands vs fixed exit',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: 'sft-box',
    statusFrom: 'forwardVariants.trun',
    glossaryLine: 'At the first target touch, when volatility is expanding, hold on (original stop, or stop moved to lock the gain) vs the designed exit.',
    docRef: 'docs/TRUN_EXIT_PREREG_20261122.md',
    next: {
      review: 'Blind counts only until 60 activated runners across >= 40 days (or 60 clean RTH sessions cap); interim futility checks only.',
      ifConfirmed: 'Runner arm beats fixed exit with positive lower bound and both halves positive: propose Sim1 trial to user.',
      ifFailed: 'Keep fixed T1 exits; record powered null or stop for futility under co-025.',
    },
  },
  {
    id: 'later_entry',
    plainName: 'Wait-to-Enter Test',
    oldName: 'later-entry shadow (J15 / J15b)',
    group: 'Tests running in shadow',
    what: 'Tests entering 60–90s later vs live signal delay',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: 'sft-box',
    statusFrom: 'forwardVariants.laterEntry',
    glossaryLine: 'Does entering the tell 90 s late, or the liquidity pull 60 s late, beat entering at the live lag?',
    docRef: 'docs/LATER_ENTRY_SHADOW_PREREG_20261122.md',
    next: {
      review: 'Blind counts only until target fires (120 tell / 200 liquidity pull across >= 25 days) or 60-session cap (~2027-01-08+).',
      ifConfirmed: 'Delayed entry beats live lag after entry-price control: propose frozen entry-delay test on Sim1.',
      ifFailed: 'Keep current live-lag entry path; log powered null or futility stop.',
    },
  },
  {
    id: 'vacuum_tight_stop',
    plainName: 'Tighter-Stop Test (Liquidity Pull)',
    oldName: 'VACUUM_EXP x0.75 tight-stop (J23)',
    group: 'Tests running in shadow',
    what: 'Tests 0.75x tighter stop on liquidity-pull fires',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: null,
    statusFrom: 'forwardVariants.tightStop',
    glossaryLine: 'Liquidity-pull stop at 0.75x the designed distance vs designed.',
    docRef: 'docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md',
    next: {
      review: 'Blind counts only until Globex n >= 60 on >= 20 nights (RTH read separately) or 60-session cap; interim futility at 1/3 and 2/3.',
      ifConfirmed: 'TIGHT_075 beats BASE in that session: propose frozen Sim1 stop change for VACUUM_EXP in that session only.',
      ifFailed: 'Keep designed 2.5xEMA10(TR) stop; record powered null #1 if MDE <= 0.015 ADR20.',
    },
  },
  {
    id: 'fsr_contango_skip',
    plainName: 'Skip-in-Calm-VX Test (Failed Sweep Reversal)',
    oldName: 'FSR contango skip (J27)',
    group: 'Tests running in shadow',
    what: 'Skips RTH sweep reversals in steep VX contango',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: null,
    statusFrom: 'forwardVariants.fsrContango',
    glossaryLine: 'Skip failed-sweep-reversal in the day session when the VX curve is in steep contango.',
    docRef: 'docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md',
    next: {
      review: 'Blind counts only until n >= 150 cohort fires on >= 40 RTH days (or 60-session cap); futility checks at n=50 and n=100.',
      ifConfirmed: 'SKIP_CONTANGO beats TAKE_ALL on paired day-block bootstrap: propose frozen Sim1 VX contango skip gate.',
      ifFailed: 'Keep taking all RTH FAILED_SWEEP_REVERSAL fires; VX tagging continues.',
    },
  },
  {
    id: 'noise_band_hold',
    plainName: 'Opening Breakout Held to Close (shadow)',
    oldName: 'look-279 T3 / row 139 (J39)',
    group: 'Tests running in shadow',
    what: '09:30–11:00 open-noise breakout held to 15:55 ET',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: null,
    statusFrom: 'forwardVariants.noiseBandHold',
    glossaryLine: 'First 09:30–11:00 ET breakout past trailing-20d open noise band, market entry, held to 15:55 ET with 1.5x ATR15 stop.',
    docRef: 'docs/MM4_AND_FOLLOWUPS_2026_PREREG_20261123.md (T2 / FORWARD TRACKER)',
    next: {
      review: 'Blind counts only from 2026-11-24 until n = 60 fires or 2027-01-04 six-week cap; interim futility checks at n = 20 and n = 40.',
      ifConfirmed: 'One-sided 95% day-block lower bound > 0, positive in both halves, and beats placebo: propose sealed look / Sim1 trial.',
      ifFailed: 'Fails futility or 2027-01-04 / n=60 read: park open-noise-band hold-to-close.',
    },
  },
  {
    id: 'volatility_forecast_sizing',
    plainName: 'Volatility-Forecast Sizing (shadow)',
    oldName: 'Model R H1_MAX / IV_RIDGE_MAX / GARCH_MAX (J41/J42)',
    group: 'Tests running in shadow',
    what: 'Safety-first sigma floor (H1 / IV Ridge / GARCH) vs EWMA',
    lifecycle: 'SHADOW',
    asOf: '2026-11-23',
    cardId: null,
    statusFrom: 'modelRForecastSizing',
    glossaryLine: 'Compares safety-first max(EWMA, forecast) position sizing (Head 1, pre-open IV Ridge, and daily GARCH) against EWMA baseline.',
    docRef: 'docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md (J40 / J41 / J42)',
    next: {
      review: 'Blind counts from 2026-11-24; 2027-01-04 blind futility check; final paired read >= 60 sessions (~2027-02-24).',
      ifConfirmed: 'Passes §5 criteria (Holm p<0.05 on P(breach), non-inferior P(pass), kills<=base, both halves): propose Model R sigma_eff update.',
      ifFailed: 'Fails 2027-01-04 futility or >=60d read: keep Model R on EWMA; record underpowered vs co-025 powered null.',
    },
  },
  {
    id: 'swing10',
    plainName: 'Crowded-Levels Filter',
    oldName: 'swing10',
    group: 'Tests running in shadow',
    what: 'Tracks opening fades inside tight swing-level walls',
    lifecycle: 'SHADOW',
    asOf: '2026-11-16',
    cardId: null,
    statusFrom: 'researchBoard:fwd_swing10_tag',
    glossaryLine: 'Opening-hour fades that sit in a tight wall of nearby levels (one of the few passes; forward counting).',
    docRef: 'docs/SWING10_REGIME_PREREG_20261115.md (Amendment A7)',
    next: {
      review: 'Silent tag from 2026-11-16; day 40 = futility-only check, day 100 = final read (scripts/swing10_forward_read.mjs).',
      ifConfirmed: 'Passes day 100 criteria (beta >= 5, CI > 0, top-5 share <= 0.5, placebo null): propose live filter for opening-hour fades.',
      ifFailed: 'Fails day 40 futility or day 100 read: park and halt further swing10 engineering (co-025).',
    },
  },
  {
    id: 'sim_forward_test',
    plainName: 'Hidden-Result Sim1 Tests',
    oldName: 'A30, A30b, A30c, A30d (SIM_FORWARD_TEST)',
    group: 'Live on Sim1',
    what: '12 Sim1 setup streams with P&L hidden until N=60',
    lifecycle: 'LIVE',
    asOf: '2026-11-12',
    cardId: 'sft-box',
    statusFrom: 'simForwardTest',
    glossaryLine: 'The 12 setups trading on Sim1 whose P&L stays hidden until each reaches its read (30 or 60 resolved fills).',
    docRef: 'docs/IMPROVEMENT_REGISTER_20261104.md (row 85, A30–A30d)',
    next: {
      review: 'Read ONCE per stream at its target (60 filled trades; 30 for Major Pivot Defended Break Short). P&L stays blind until then.',
      ifConfirmed: 'Positive mean, CI above 0, and positive ex-top-5 days: keep on Sim1 and register for Q1 2027.',
      ifFailed: 'Return stream to shadow (or auto-demote via SIM1_STEPDOWN after 20 real fills).',
    },
  },
  {
    id: 'sim1_stepdown',
    plainName: 'Auto-Demote Losers',
    oldName: 'SIM1_STEPDOWN (J16)',
    group: 'Live on Sim1',
    what: 'Demotes a Sim1 setup to shadow if last 20 fills lose',
    lifecycle: 'LIVE',
    asOf: '2026-11-22',
    cardId: 'sft-box',
    statusFrom: 'sim1Stepdown',
    glossaryLine: 'Automatic pull-back of a Sim1 setup to shadow when its last 20 real fills are clearly losing; re-promotion is manual.',
    docRef: 'scripts/hydrogen_queue/job_J16_stepdown.md',
    next: {
      review: 'Runs nightly over Sim1 market-mechanics setups with >= 20 real fills; demotion is automatic, re-promotion requires user go.',
      ifConfirmed: 'Clearly losing setups are pulled back to shadow before burning Sim1 equity.',
      ifFailed: 'Audit fill attribution and threshold calibration if healthy setups demote prematurely.',
    },
  },
  {
    id: 'vx_regime_tags',
    plainName: 'VX Calm/Stress Tags',
    oldName: 'fire_vx_tags / vx-box',
    group: 'Data',
    what: 'Stamps fires stress/neutral/contango from delayed VX',
    lifecycle: 'LIVE',
    asOf: '2026-11-22',
    cardId: 'vx-box',
    statusFrom: 'vxRegimeTags',
    glossaryLine: 'Each fire stamped stress / neutral / contango from the 15-minute-delayed VX curve.',
    docRef: 'server/services/vxTermStructure.js',
    next: {
      review: 'Outcome-blind tag logger from 2026-11-22 18:00 ET (15-min delayed VX1/VX2 vs prior 20-session P33/P67). Counts only here.',
      ifConfirmed: 'Low UNKNOWN share and clean forward prereg separation: feeds skip-only or context gates.',
      ifFailed: 'High UNKNOWN share: check Sierra VX1/VX2 .scid feed and roll calendar.',
    },
  },
];

function chipToneFor(label) {
  if (/^LIVE/.test(label)) return 'green';
  if (/^TESTING/.test(label)) return 'blue';
  if (/^SHADOW/.test(label)) return 'purple';
  if (/^FAILED/.test(label)) return 'red';
  if (/^PARKED/.test(label)) return 'amber';
  return 'muted';
}

function deriveRowState(row, out) {
  const baseChip = row.lifecycle;
  const fallback = {
    chipLabel: baseChip,
    chipTone: chipToneFor(baseChip),
    countText: row.statusFrom ? 'not started' : (row.verdictSummary || `as of ${row.asOf}`),
  };
  if (!out || typeof out !== 'object') return fallback;

  try {
    switch (row.id) {
      case 'model_g':
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: row.verdictSummary || `HMM parked ${row.verdictDate || row.asOf}`,
        };

      case 'model_t': {
        const fv = out.forwardVariants;
        if (!fv || fv.state !== 'OK' || !fv.trun) return fallback;
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `Stage A · ${Number(fv.trun.fires || 0)} T-run fires`,
        };
      }

      case 'model_r': {
        const mr = out.modelRShadow;
        if (!mr || mr.state !== 'OK') return fallback;
        const s = mr.summary || {};
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `${Number(s.fires || 0)} fires · ${Number(s.halts || 0)} halts`,
        };
      }

      case 'head_1': {
        const sm = out.structureModel;
        if (!sm || sm.state !== 'OK') return fallback;
        const fwd = Number(sm.era?.forwardDays ?? 0);
        const totalDays = Array.isArray(sm.daily) ? sm.daily.length : 0;
        const chipLabel = `TESTING ${fwd}/60`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${fwd}/60 fwd d · ${totalDays}d total`,
        };
      }

      case 'head_2':
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `not passed ${row.verdictDate || row.asOf}`,
        };

      case 'head_3': {
        const mh = out.modelHistory;
        if (!mh || (mh.state && mh.state !== 'OK')) return fallback;
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `not passed ${row.verdictDate || row.asOf}`,
        };
      }

      case 'h60': {
        const h60 = out.msmH60Watch;
        if (!h60 || h60.state !== 'OK') return fallback;
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `${Number(h60.sessions || 0)}d · ${Number(h60.fires || 0)} fires`,
        };
      }

      case 'head_2_forward': {
        const h2 = out.msmHead2Forward;
        if (!h2 || h2.state !== 'OK') return fallback;
        const sess = Number(h2.sessions ?? 0);
        const tgt = Number(h2.targetSessions ?? 60);
        const gen = Number(h2.refitGen ?? 0);
        const chipLabel = `TESTING ${sess}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${sess}/${tgt}d · gen ${gen} · ${Number(h2.predictions ?? 0)} pts`,
        };
      }

      case 'trun': {
        const fv = out.forwardVariants;
        if (!fv || fv.state !== 'OK' || !fv.trun) return fallback;
        const done = Number(fv.trun.activatedRunners ?? 0);
        const tgt = Number(fv.trun.targetActivatedRunners || 60);
        const days = Number(fv.trun.days ?? 0);
        const chipLabel = `TESTING ${done}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${done}/${tgt} runners · ${days}d`,
        };
      }

      case 'later_entry': {
        const fv = out.forwardVariants;
        if (!fv || fv.state !== 'OK' || !fv.laterEntry) return fallback;
        const le = fv.laterEntry;
        const tell = Number(le.amtTell?.fires ?? 0);
        const vac = Number(le.vacuumExp?.fires ?? 0);
        const sess = Number(le.tradingSessions ?? 0);
        const tgt = Number(le.targetFallbackSessions || 60);
        const chipLabel = `TESTING ${sess}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${tell} tell · ${vac} pull · ${sess}/${tgt}d`,
        };
      }

      case 'vacuum_tight_stop': {
        const fv = out.forwardVariants;
        const ts = fv?.tightStop || fv?.vacuumTightStop;
        if (!fv || fv.state !== 'OK' || !ts) return fallback;
        const gbx = ts.globex || ts.GLOBEX || ts;
        const fires = Number(gbx.fires ?? ts.fires ?? 0);
        const tgt = Number(gbx.targetFires ?? gbx.target_fires ?? ts.targetFires ?? 60);
        const nights = Number(gbx.nights ?? gbx.days ?? ts.nights ?? 0);
        const chipLabel = `TESTING ${fires}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${fires}/${tgt} paired · ${nights}n`,
        };
      }

      case 'fsr_contango_skip': {
        const fv = out.forwardVariants;
        const fsr = fv?.fsrContango || fv?.fsrContangoSkip;
        if (!fv || fv.state !== 'OK' || !fsr) return fallback;
        const fires = Number(fsr.fires ?? 0);
        const tgt = Number(fsr.targetFires ?? fsr.target_fires ?? 150);
        const days = Number(fsr.days ?? 0);
        const chipLabel = `TESTING ${fires}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${fires}/${tgt} fires · ${days}d`,
        };
      }

      case 'noise_band_hold': {
        const fv = out.forwardVariants;
        const nbh = fv?.noiseBandHold;
        if (!fv || fv.state !== 'OK' || !nbh) return fallback;
        const fires = Number(nbh.fires ?? 0);
        const tgt = Number(nbh.targetFires ?? nbh.target_fires ?? 60);
        const days = Number(nbh.days ?? 0);
        const chipLabel = `TESTING ${fires}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${fires}/${tgt} fires · ${days}d`,
        };
      }

      case 'volatility_forecast_sizing': {
        const mrfs = out.modelRForecastSizing;
        if (!mrfs || mrfs.state !== 'OK') return fallback;
        const sess = Number(mrfs.sessions ?? 0);
        const tgt = Number(mrfs.targetSessions ?? 60);
        const fires = Number(mrfs.fires ?? 0);
        const chipLabel = `TESTING ${sess}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${sess}/${tgt}d · ${fires} fires`,
        };
      }

      case 'swing10': {
        const items = out.researchBoard?.items;
        const it = Array.isArray(items)
          ? items.find((x) => x && (x.slugKey === 'fwd_swing10_tag' || x.row === 119))
          : null;
        if (!it || !Array.isArray(it.parts) || !it.parts.length) return fallback;
        const fin = it.parts[it.parts.length - 1];
        if (fin.count == null) return fallback;
        const days = Number(fin.count);
        const tgt = Number(fin.target || 100);
        const chipLabel = `TESTING ${days}/${tgt}`;
        return {
          chipLabel,
          chipTone: chipToneFor(chipLabel),
          countText: `${days}/${tgt}d (chk @40d)`,
        };
      }

      case 'sim_forward_test': {
        const sft = out.simForwardTest;
        if (!sft || sft.state !== 'OK' || !Array.isArray(sft.streams)) return fallback;
        const filled = sft.streams.reduce((acc, s) => acc + Number(s.resolved_filled || 0), 0);
        const fires = sft.streams.reduce((acc, s) => acc + Number(s.fires || 0), 0);
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `${filled} filled · ${fires} fires`,
        };
      }

      case 'sim1_stepdown': {
        const sd = out.sim1Stepdown;
        if (!sd || sd.state !== 'OK') return fallback;
        const dem = Array.isArray(sd.demoted) ? sd.demoted.length : 0;
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `${Number(sd.evaluated || 0)} types · ${dem} demoted`,
        };
      }

      case 'vx_regime_tags': {
        const vx = out.vxRegimeTags;
        if (!vx || vx.state !== 'OK') return fallback;
        return {
          chipLabel: baseChip,
          chipTone: chipToneFor(baseChip),
          countText: `${Number(vx.total || 0)} tagged · ${Number(vx.unknownCount || 0)} unk`,
        };
      }

      default:
        return fallback;
    }
  } catch {
    return fallback;
  }
}

export function buildModelLineup(learningMonitorOut = null) {
  const rows = MODEL_LINEUP.map((row) => {
    let derived;
    try {
      derived = deriveRowState(row, learningMonitorOut);
    } catch {
      derived = {
        chipLabel: row.lifecycle,
        chipTone: chipToneFor(row.lifecycle),
        countText: row.statusFrom ? 'not started' : (row.verdictSummary || `as of ${row.asOf}`),
      };
    }
    return {
      ...row,
      chipLabel: derived.chipLabel,
      chipTone: derived.chipTone,
      countText: derived.countText,
    };
  });

  return {
    state: 'OK',
    generatedAt: new Date().toISOString(),
    groups: MODEL_LINEUP_GROUPS.slice(),
    rows,
  };
}
