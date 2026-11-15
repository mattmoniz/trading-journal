// Claims for the four Gemini Hydrogen study families (looks 337-340, sealed window read, approved by the user 2026-11-15). In-sample LEADS only; the forward logs of
// docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md are the test. Numbers are Gemini's as reported, re-checked by Claude where noted.
import { recordClaim } from '../record_claim.mjs';
const common = { rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-11-15' };
await recordClaim({ ...common, slug: 'gemini_dynamic_target_20261114', sampleSize: 442, evPerTrade: 25.62, sourceFile: 'scratch/backtest_final_target_ruleset.mjs',
  claimText: 'IN-SAMPLE LEAD (Gemini, sealed window read, no multiplicity correction; 5 setups and filters chosen on the same data): dynamic key-level targets on 5 core RTH fades +$25.62 vs +$13.73 for the 11-13 targets (N 442), +$9.66 vs a 50x shuffled-distance placebo; 77 percent of rows are 2026, 2023-24 lost under every rule; pooled across all RTH fades the same targets lose.',
  unblockCondition: 'Forward log A (prereg GEMINI_FORWARD_SHADOWS_PREREG_20261115): read once at 60 qualified forward fades.' });
await recordClaim({ ...common, slug: 'gemini_swing10_20261113', sampleSize: 5929, evPerTrade: 2.88, sourceFile: 'scratch/gemini_swing10_full3yr_thirds_audit.mjs',
  claimText: 'IN-SAMPLE LEAD (Gemini): RTH VALUE_FADE with a near opposing unbroken Swing10 line (tight wall) +$2.88 vs -$7.12 wide (real rows 2026-07-09..11-13, 3 of 3 thirds; mixed in Y1 of the 3-year check incl. the sealed window). Blind Swing10 trailing hurts fades (-$2.34 -> -$7.97).',
  unblockCondition: 'Tight wall is a filter inside forward log A (OR5_MID_FADE_LONG, VALUE_AREA_RESPONSIVE_SHORT); a pooled tight-wall forward label is not yet registered.' });
await recordClaim({ ...common, slug: 'gemini_regime_weekly_20261113', sampleSize: 148, evPerTrade: 21.08, sourceFile: 'reports/gemini_regime_weekly_audit_claude_handoff_2026-11-13.md',
  claimText: 'IN-SAMPLE, SELECTION-BIASED (Gemini): 395 setup/session pairs x regime/Swing10 variants screened; the reported 6/6 winners (e.g. GLOBEX_VWAP_FADE_LONG STRICT_NOT_ACTIVE +$21.08, N 148) are picks from that screen. Claude check 2026-11-15: the pre-2026 part rests on BACKFILL rows incl. fires outside same-day RTH (Gemini agreed); on clean same-day RTH rows the type has 87 trades, all 2026.',
  unblockCondition: 'No forward test of the screen as a whole; only the specific forward logs A / B / C.' });
await recordClaim({ ...common, slug: 'gemini_gbx_2000v_20261113', sampleSize: 285, evPerTrade: 7.56, sourceFile: 'scratch/gemini_gbx_dynamic_study.py',
  claimText: 'IN-SAMPLE LEAD (Gemini, sealed window read, gate chosen among about 10 regime gates): GBX 2000V liquidity pull with ADR20 <= its 250-day median, 20-bar hold, lock 30: +7.56 points a trade (N 285), +8.58 vs the opposite direction; unfiltered 2000V +0.69 (null, as in register row 41). Claude re-ran Gemini code: N 285 reproduced.',
  unblockCondition: 'Forward log B: read once at 60 forward trades.' });
console.log('claims recorded'); process.exit(0);
