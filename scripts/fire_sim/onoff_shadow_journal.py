"""Forward SHADOW journal for the come-and-go switch (Engine B, day level) and the level lock (Engine A). NO orders, NO live change.
Runs nightly after simulate_fires.py (scripts/msm/nightly.sh). Plan: docs/FLUID_EDGE_PLAN_20261125.md; design: scratch/hydrogen_queue_reports/J81.md;
rules reused from scripts/fire_sim/switch_day_replay.py (J82) and intraday_brakes.py (J79), hr-022.
FROZEN choices (Claude 2026-11-24, before any forward outcome): ONE day-switch arm W_down=5, C_min=5, W_up=7 (middle of J82's grid; no best-of-6 picking);
level lock = L2 (2 resolved losses per level per session); a seeded RANDOM-SKIP arm per session with the same count as the lock blocks (placebo).
Writes (append-only, idempotent by key):
  scratch/onoff_journal/decisions.jsonl     one row per (unit, next session date): state ON / BENCHED + the inputs (last 7 day P&Ls on fire_sim LIVE)
  scratch/onoff_journal/level_lock_tags.jsonl one row per clean fire of the latest completed session: would_lock (L2), random_skip (placebo)
Scoring happens later (forward read at >= 30 sessions); this file never prints P&L summaries."""
import os, sys, json, datetime as dt, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import switch_day_replay as SD
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal'); os.makedirs(OUT, exist_ok=True)
HOLIDAYS = {'2026-11-26', '2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15'}
W_DOWN, C_MIN, W_UP = 5, 5, 7

def next_trading_day(after):
    d = pd.Timestamp(after) + pd.Timedelta(days=1)
    while d.weekday() >= 5 or str(d.date()) in HOLIDAYS: d += pd.Timedelta(days=1)
    return str(d.date())

def load_keys(path, keyf):
    if not os.path.exists(path): return set()
    return {keyf(json.loads(l)) for l in open(path) if l.strip()}

def main():
    today = dt.date.today().isoformat()
    SD.WINDOW_END = today
    d = SD.prepare_fires()
    if len(d) == 0: print('no fires'); return
    last_sd = str(d['eff_session_date'].astype(str).max())
    target = next_trading_day(max(last_sd, today) if dt.datetime.now().hour >= 16 else last_sd)
    all_days = sorted(d['eff_session_date'].astype(str).unique()) + [target]
    dec_path = os.path.join(OUT, 'decisions.jsonl'); have = load_keys(dec_path, lambda r: (r['unit'], r['session_date']))
    n_dec = 0
    with open(dec_path, 'a') as fh:
        for unit, g in d.groupby('unit'):
            recent = g[g['eff_session_date'].astype(str) >= str((pd.Timestamp(target) - pd.Timedelta(days=45)).date())]
            if len(recent) == 0 or (unit, target) in have: continue
            dummy = g.iloc[[-1]].copy(); dummy['eff_session_date'] = target; dummy['y'] = 0.0
            dummy['exit_abs'] = pd.Timestamp('2100-01-01'); dummy['id'] = -1
            gg = pd.concat([g, dummy], ignore_index=True)
            day_df, _ = SD.simulate_day_switch(gg, w_down=W_DOWN, c_min=C_MIN, w_up=W_UP, all_trading_days=all_days)
            st = day_df[day_df['eff_session_date'] == target]
            if len(st) == 0: continue
            hist = day_df[day_df['eff_session_date'] < target].tail(7)
            rec = {'session_date': target, 'unit': unit, 'state': 'ON' if bool(st['on'].iloc[0]) else 'BENCHED', 'rule': f'day_hys W{W_DOWN} C{C_MIN} U{W_UP}',
                   'inputs_last7_day_pnl': [round(float(x), 2) for x in hist['day_pnl']], 'inputs_last7_dates': list(hist['eff_session_date']),
                   'decided_at': dt.datetime.now().isoformat(timespec='seconds'), 'source': 'fire_sim LIVE band (shadow; no orders)'}
            fh.write(json.dumps(rec) + '\n'); n_dec += 1
    # level-lock + random-skip tags for the latest completed session
    tag_path = os.path.join(OUT, 'level_lock_tags.jsonl'); have_t = load_keys(tag_path, lambda r: r['id'])
    x = d[d['eff_session_date'].astype(str) == last_sd].copy(); n_tag = 0
    if len(x):
        rng = np.random.default_rng(int(last_sd.replace('-', '')))
        with open(tag_path, 'a') as fh:
            for unit, g in x.groupby('unit'):
                blocked, _ = SD.apply_l2_on_unit(g.reset_index(drop=True))
                k = int(blocked.sum()); rnd = np.zeros(len(g), bool)
                if k: rnd[rng.choice(len(g), k, replace=False)] = True
                for (fid, st, b, r) in zip(g['id'], g['setup_type'], blocked, rnd):
                    if int(fid) in have_t: continue
                    fh.write(json.dumps({'id': int(fid), 'session_date': last_sd, 'unit': unit, 'setup_type': st, 'would_lock': bool(b), 'random_skip': bool(r)}) + '\n'); n_tag += 1
    print(f'onoff journal: {n_dec} decisions for {target}; {n_tag} level-lock tags for {last_sd}')

if __name__ == '__main__':
    main()
