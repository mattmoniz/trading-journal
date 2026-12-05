#!/usr/bin/env node
// The real Sim1 book as an evaluation account, by Lucid plan size (user 2026-12-05: 'Running an account with all the setups that are good' / plan size by 'the highest,
// most probable success rate'). Same paired broker fills and the same account walk as the Models-page virtual evaluation account (virtualEvalAccount.walkAccount, hr-022),
// run with each plan's loss limit and target (Lucid help pages fetched 2026-12-05, unconfirmed by the user; the floor trails the best end-of-day balance). Two readings:
// (1) what actually happened in order since 2026-10-13; (2) a rough 'if the next months look like these weeks': the daily P&L resampled in 3-day blocks
// (learning_monitor_build.passProbability, end-of-day breach only = optimistic). Account-level dollars only: no per-setup figure is printed (blind forward streams).
// Display only: reads fills, places no order. Usage: node scripts/virtual_eval_by_plan.mjs
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { LIVE_FILLS_SQL, tradeDollars, walkAccount } from './lib/virtualEvalAccount.mjs';
import { passProbability } from './learning_monitor_build.mjs';

const PLANS = { '25K': [1000, 1250], '50K': [2000, 3000], '100K': [3000, 6000], '150K': [4500, 9000] };   // [maximum loss, profit target] USD
const id = await logLook({ family: 'virtual_eval_by_plan_20261205', dataWindow: 'Sim1 paired broker fills 2026-10-13..now (the whole Sim1 book, account level)', kind: 'EXPLORE', tests: 0,
  label: 'The real Sim1 book walked as an evaluation account at four Lucid plan sizes (actual order + a 3-day-block resample of its daily P&L)', script: 'scripts/virtual_eval_by_plan.mjs',
  prereg: 'docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md', ref: 'virtual_eval_by_plan_20261205_1', notes: { descriptive: true, plans: PLANS } });
console.log('look', id);
const rows = (await query(LIVE_FILLS_SQL)).rows.map((r) => ({ ...r, net: tradeDollars(r.side, r.entry_px, r.exit_px) }));
const byDay = new Map(); for (const r of rows) byDay.set(r.d, (byDay.get(r.d) || 0) + r.net);
const daily = [...byDay.values()]; const total = rows.reduce((s, r) => s + r.net, 0); const mean = total / daily.length;
const sd = Math.sqrt(daily.reduce((s, x) => s + (x - mean) ** 2, 0) / (daily.length - 1));
console.log(`trades ${rows.length} on ${daily.length} days (${rows[0].d} .. ${rows.at(-1).d}); total ${total.toFixed(0)} USD = ${(total / rows.length).toFixed(2)} a trade, ${mean.toFixed(0)} a day; a day swings about ${sd.toFixed(0)} USD (sd); worst day ${Math.min(...daily).toFixed(0)}, best ${Math.max(...daily).toFixed(0)}; ${(rows.length / daily.length).toFixed(1)} trades a day`);
for (const [plan, [trail, target]] of Object.entries(PLANS)) {
  const w = walkAccount(rows, target, trail); const p = passProbability(daily, { target, trail, maxDays: 500 });
  console.log(`${plan} (limit ${trail}, target ${target}): actual order -> ${w.attempts.map((a) => `${a.result} in ${a.days} days`).join(', ') || 'no attempt finished'}; open attempt at ${w.open.balance.toFixed(0)} after ${w.open.days} days | ` +
    `resampled: pass ${(p.pPass * 100).toFixed(0)}%, bust ${(p.pBust * 100).toFixed(0)}%, undecided ${(p.pUndecided * 100).toFixed(0)}%, typically over in ${p.medianDaysToFinish} days`);
}
process.exit(0);
