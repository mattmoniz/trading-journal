// SWING10 SILENT TAG LOGGER (register row 119, docs/SWING10_REGIME_PREREG_20261115.md Amendment A7; user 2026-11-15 'If this looks good then lets implement it'). Tags every resolved RTH fade fire
// (setup_type ~ '_FADE_', VALUE_FADE / GLOBEX_LEVEL, cluster primary, real-trade basis flags) with the swing10 tight-wall label and the covariates of the A5 regression. Writes ONLY swing10_fade_tags:
// no order, no setup change, no gate, lives outside server/ (no restart). Append-only: a tag is written once at first sight and never revised (the definition is causal: last completed bar,
// rolling past-only cutoffs), so the nightly recompute inserts only new setup ids. FROZEN definition (A7): Length 10, 1-minute ATR(14), rolling 60-day median cutoff, RTH, last completed bar.
// Usage: ulimit -v 6000000; node scripts/swing10_fade_tags.mjs [--dry]
import { query } from '../server/db.js';
import { PERIODS, buildConfoundRows } from './lib/swing10Features.mjs';
import { etToday, shiftDays } from '../server/lib/dateMath.js';
const DRY = process.argv.includes('--dry'), FORWARD_FROM = '2026-11-16', CODE = 'sw10-v1';
await query(`CREATE TABLE IF NOT EXISTS swing10_fade_tags (
  setup_id integer PRIMARY KEY, trade_date date NOT NULL, fired_at timestamp NOT NULL, setup_type varchar(60) NOT NULL, origin_status varchar(12), direction smallint NOT NULL,
  px numeric(10,2), atr1 numeric(9,3), wall_atr double precision, wall_behind_atr double precision, cut_wall_atr double precision, cut_behind_atr double precision,
  tight boolean NOT NULL, tight_behind boolean NOT NULL, lvl_dist_atr double precision, in_pd smallint, in_on smallint, atr15_rank double precision, impulse_atr double precision,
  lv_t varchar(4), imp_t varchar(4), atr15_t varchar(4), no_wall_ahead boolean NOT NULL DEFAULT false, no_wall_behind boolean NOT NULL DEFAULT false,
  open_window boolean NOT NULL, is_forward boolean NOT NULL, code_version varchar(12) NOT NULL, computed_at timestamp NOT NULL DEFAULT now())`);
await query(`CREATE INDEX IF NOT EXISTS idx_s10tags_fwd ON swing10_fade_tags (is_forward, open_window, trade_date)`);
const today = etToday(), per = { ...PERIODS[0], bars: [PERIODS[0].bars[0], shiftDays(today, 1)], fires: [PERIODS[0].fires[0], today] };
const rows = await buildConfoundRows(per), have = new Set((await query(`SELECT setup_id FROM swing10_fade_tags`)).rows.map((r) => r.setup_id)), todo = rows.filter((r) => !have.has(r.id));
const fin = (x) => (Number.isFinite(x) ? x : null);   // infinite wall (no unbroken swing ahead / behind) is stored as NULL; tight is false in that case
console.log(`RTH fade fires with all controls ${rows.length}; already tagged ${have.size}; new ${todo.length}${DRY ? ' (dry run)' : ''}`);
let ins = 0;
if (!DRY) for (const r of todo) {
  const ok = await query(`INSERT INTO swing10_fade_tags (setup_id, trade_date, fired_at, setup_type, origin_status, direction, px, atr1, wall_atr, wall_behind_atr, cut_wall_atr, cut_behind_atr, tight, tight_behind, lvl_dist_atr, in_pd, in_on, atr15_rank, impulse_atr, lv_t, imp_t, atr15_t, no_wall_ahead, no_wall_behind, open_window, is_forward, code_version)
    VALUES ($1,$2::date,$3::timestamp,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27) ON CONFLICT (setup_id) DO NOTHING`,
    [r.id, r.d, r.fired_at, r.setup_type, r.origin_status, r.dir, fin(r.px), fin(r.atr1), fin(r.wall), fin(r.wallB), fin(r.cutW), fin(r.cutB), r.tight, r.tightB, fin(r.lvd), r.inPd, r.inOn, fin(r.rA), fin(r.imp), r.lvT, r.impT, r.aT, !Number.isFinite(r.wall), !Number.isFinite(r.wallB), r.m >= 570 && r.m < 660, r.d >= FORWARD_FROM, CODE]);
  ins += ok.rowCount || 0;
}
const c = (await query(`SELECT count(*)::int n, count(*) FILTER (WHERE is_forward)::int fwd, count(DISTINCT trade_date) FILTER (WHERE is_forward AND open_window)::int fwd_open_days FROM swing10_fade_tags`)).rows[0];
console.log(`inserted ${ins}; table now ${c.n} rows, forward (from ${FORWARD_FROM}) ${c.fwd}, forward opening-hour trading days ${c.fwd_open_days}`);
process.exit(0);
