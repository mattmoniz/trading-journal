"""Statistical Edge Model results card for the Models tab (phone + app, cv-110): reads the out-of-sample trades and reports written by train.py and
merges ONE key, `statModel`, into public/learning_monitor.json through scripts/lib/monitorFileMerge.mjs (cv-130; the monitor summary re-reads the file
on every request, so no server restart). Weekly points keep the polled summary small.
Lines: model cumulative net R and $ at today's size (1 MNQ, today's ADR and cost), RTH and Globex apart, the same-direction random-time baseline
(the average random trade of the same session, month, side and shape) and the direction placebo (the same trade flipped), all out of sample;
2016-10..2017-12 is training only; DISCOVERY out-of-sample 2017-12-14..2022-12-13; SEEN 2022-12-14..2026-11-30; FORWARD (sealed) after.
B0 (what Sim1 trades) is overlaid over its own window from scratch/onoff_journal/unified_account.json.
Usage: scratch/.venv/bin/python scripts/stat_model/results_page.py [--tag dry_plant] [--publish]"""
import argparse
import json
import sys
import os
import subprocess

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
NEXT_STEPS = [   # co-022 next-step tree (row 226 -> row 228)
    'v1 (all shapes, both sessions): NOT PASSED (looks 663 / 664), parked. Its lead (Globex direction skill) was turned into v2 after an Opus xhigh build review fixed 6 problems.',
    'v2 (Globex, one wide bracket): the pre-registered ES skill test PASSED both gates (look 665): trades beat random timing in the same hour by +0.033 R (p 0.016); ranking skill IC +0.045 measured with hour cells (p 0.001; the pre-registered month-by-hour figure +0.057 was inflated by a look-ahead in those cells, Opus final review, look 667). Skill is not profit: ES nets -0.043 R/trade at stress fills, about 0 at realistic fills. ES and NQ share the same nights, so this rules out an NQ-only quirk, not lucky nights.',
    'Running: an NQ forward shadow since 2026-12-01, no orders: every new Globex session is scored nightly with the frozen model; kill at 100 trades if mean net R < -0.10; full read after 2 years (forward ranking skill with hour cells p < 0.05 and the 90% lower bound of net R > -0.03). Forward results count only while its DATA WARNINGS are clear. Any live use needs the user\'s go.',
]


def load_phase(phase, tag):
    name = f'{phase}_{tag}' if tag else phase
    p = os.path.join(SM, f'trades_{name}.parquet')
    rp = os.path.join(SM, f'stat_model_{name}.json') if tag else os.path.join(ROOT, 'reports', f'stat_model_{phase}.json')
    if not os.path.exists(p):
        return None, None
    return pd.read_parquet(p).assign(phase=phase), (json.load(open(rp)) if os.path.exists(rp) else None)


def weekly(T):
    T = T.sort_values('decision_ts')
    wk = T.trade_date.dt.to_period('W-FRI').dt.end_time.dt.strftime('%Y-%m-%d')
    g = pd.DataFrame({'date': wk, 'R': T.R, 'usd': T.usd_today, 'rand': T.R_random, 'plac': T.R_placebo.fillna(0),
                      'rth': np.where(T.session == 'RTH', T.R, 0.0), 'gbx': np.where(T.session == 'GLOBEX', T.R, 0.0)}).groupby('date', sort=True).sum()
    c = g.cumsum()
    return [{'date': d, 'cumR': round(float(r.R), 2), 'cumUsd': round(float(r.usd), 0), 'cumRandom': round(float(r.rand), 2),
             'cumPlacebo': round(float(r.plac), 2), 'cumRth': round(float(r.rth), 2), 'cumGlobex': round(float(r.gbx), 2)} for d, r in c.iterrows()]


def yearly(T):
    out = []
    for y, t in T.groupby(T.trade_date.dt.year):
        out.append({'year': int(y), 'trades': int(len(t)), 'R': round(float(t.R.sum()), 2), 'usd': round(float(t.usd_today.sum()), 0),
                    'R_rth': round(float(t[t.session == 'RTH'].R.sum()), 2), 'R_globex': round(float(t[t.session == 'GLOBEX'].R.sum()), 2),
                    'win_rate': round(float((t.R > 0).mean()), 3), 'phase': t.phase.iloc[0]})
    return out


def b0_curve():
    p = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
    if not os.path.exists(p):
        return []
    c = json.load(open(p)).get('curve') or []
    return [{'date': r['date'], 'cumUsd': r['unified']} for r in c]


def build(tag):
    parts, reps = [], {}
    for ph in ('discovery', 'seen'):
        T, r = load_phase(ph, tag)
        if T is not None:
            parts.append(T)
            reps[ph] = r
    if not parts:
        return {'state': 'NOT_RUN', 'note': 'train.py has not written out-of-sample trades yet'}
    T = pd.concat(parts, ignore_index=True)
    T['trade_date'] = pd.to_datetime(T.trade_date)
    last = T.trade_date.max()
    recent = T[T.trade_date >= last - pd.Timedelta(days=90)]
    card = {
        'state': 'OK', 'dry': tag or None, 'generatedAt': pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'),
        'prereg': 'docs/STAT_MODEL_ENGINE_PREREG_20261130.md', 'register_row': 226,
        'phases': {'trainOnly': ['2016-10-07', '2017-12-13'], 'discovery': ['2017-12-14', '2022-12-13'], 'seen': ['2022-12-14', '2026-11-30'], 'forwardFrom': '2026-12-01'},
        'adrToday': (reps.get('discovery') or {}).get('adr_today'),
        'tau': (reps.get('discovery') or {}).get('tau_tree'),
        'weekly': weekly(T), 'yearly': yearly(T), 'b0': b0_curve(),
        'totals': {'trades': int(len(T)), 'R': round(float(T.R.sum()), 2), 'usd': round(float(T.usd_today.sum()), 0),
                   'usd_hist': round(float(T.usd_hist.sum()), 0), 'win_rate': round(float((T.R > 0).mean()), 3),
                   'random_R': round(float(T.R_random.sum()), 2), 'placebo_R': round(float(T.R_placebo.fillna(0).sum()), 2)},
        'last90': {'trades': int(len(recent)), 'R': round(float(recent.R.sum()), 2), 'usd': round(float(recent.usd_today.sum()), 0)},
        'gates': {ph: (r or {}).get('gates') for ph, r in reps.items()},
        'summary': {ph: (r or {}).get('summary') for ph, r in reps.items()},
        'pbo': {ph: (r or {}).get('pbo') for ph, r in reps.items()},
        'topFeatures': ((reps.get('discovery') or {}).get('top_features') or [])[:12],
        'lookIds': {ph: (r or {}).get('look_id') for ph, r in reps.items()},
        'next': NEXT_STEPS,
    }
    card['costNote'], card['forwardNote'] = notes(T, reps)
    card['v2'] = v2_block()
    card['compare'] = compare_block(T)
    tf_p = os.path.join(SM, 'v3', 'forward', 'setup_fire_tags_summary.json')
    if os.path.exists(tf_p):
        tf = json.load(open(tf_p))
        n_tf, sh_tf = int(tf.get('fires') or 0), tf.get('tagged_share')
        pct_str = f'{sh_tf * 100:.1f}%' if sh_tf is not None else 'n/a'
        card['setupFireTags'] = {
            'fires': n_tf, 'tagged': int(tf.get('tagged') or 0), 'taggedShare': sh_tf,
            'line': f'Setup fires tagged: {n_tf} ({pct_str} covered)',
        }
    htf_parts = {}
    for r in ('NQ', 'ES'):
        hp = os.path.join(SM, 'htf_dir', 'forward', f'{r}_forward_summary.json')
        if os.path.exists(hp):
            htf_parts[r] = json.load(open(hp))
    if htf_parts:
        n_logged = sum(int(v.get('blocks_logged') or 0) for v in htf_parts.values())
        n_scored = sum(int(v.get('blocks_scored') or 0) for v in htf_parts.values())
        parked = {r: v.get('kill_flag', 'OK') for r, v in htf_parts.items()}
        stalls = []
        for r, v in htf_parts.items():
            st = v.get('status')
            if st and st != 'OK':
                since = f' since {v["since"]}' if v.get('since') else ''
                rsn = f': {v["reason"]}' if v.get('reason') else ''
                stalls.append(f'{r} {st}{since}{rsn}')
        stall_str = f' [{"; ".join(stalls)}]' if stalls else ''
        card['htfForward'] = {
            'blocksLogged': n_logged, 'blocksScored': n_scored, 'killFlag': parked,
            'status': {r: v.get('status', 'OK') for r, v in htf_parts.items()},
            'line': f'Bigger-picture lean forward: {n_logged} blocks logged, {n_scored} scored{stall_str}',
        }
    sg_p = os.path.join(SM, 'v3', 'forward', 'size_gate_summary.json')
    if os.path.exists(sg_p):
        sg = json.load(open(sg_p))
        nq_sg = (sg.get('roots') or {}).get('NQ') or {}
        es_sg = (sg.get('roots') or {}).get('ES') or {}
        as_of = str(nq_sg.get('generated_at') or sg.get('generated_at') or '')[:10]
        as_of_str = f' as of {as_of}' if as_of else ''
        if nq_sg.get('missing'):
            miss_str = ', '.join(nq_sg['missing'])
            card['sizeGate'] = {
                'missing': nq_sg['missing'],
                'generatedAt': nq_sg.get('generated_at') or sg.get('generated_at'),
                'line': f'v3 size-gated NQ: MISSING ({miss_str}){as_of_str}',
            }
        else:
            f_sg = nq_sg.get('fires') or {}
            k_sg = (nq_sg.get('kill') or {}).get('status', 'NOT_PARKED')
            es_miss = ' [ES missing]' if es_sg.get('missing') else ''
            card['sizeGate'] = {
                'firesG': int(f_sg.get('G') or 0),
                'firesU': int(f_sg.get('U') or 0),
                'killStatus': k_sg,
                'generatedAt': nq_sg.get('generated_at') or sg.get('generated_at'),
                'line': f'v3 size-gated NQ: {int(f_sg.get("G") or 0)} G / {int(f_sg.get("U") or 0)} U ({k_sg}){es_miss}{as_of_str}',
            }
    return card


def _cum_weekly(dates, vals):
    wk = pd.to_datetime(pd.Series(dates)).dt.to_period('W-FRI').dt.end_time.dt.strftime('%Y-%m-%d')
    g = pd.DataFrame({'date': wk.to_numpy(), 'v': np.asarray(vals, float)}).groupby('date', sort=True).v.sum().cumsum()
    return [{'date': d, 'cumUsd': round(float(v), 0)} for d, v in g.items()]


# Model comparison view (user 2026-12-01: "a chart with all the models as we go ... toggle certain ones on and off"). Unit (Amendment 1 S14 of
# docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md): DOLLARS of a 1-MNQ trade at STRESS fills, because R differs by model (width, instrument):
# v1 = its own usd_today; v2 and its variants = R x width x NQ's 250-session ADR x $2. A test not run yet is a disabled chip with the reason.
NEXT_TESTS = [('t2_ES_05', 'v2 ES top 5% only (T2, descriptive)', 230, None), ('t2_ES_10', 'v2 ES top 10% only (T2, descriptive)', 230, None),
              ('t2_NQ_05', 'v2 NQ top 5% only (T2, descriptive)', 230, None), ('t2_NQ_10', 'v2 NQ top 10% only (T2, descriptive)', 230, None),
              ('t3', 'v2 bigger moves 0.80 ADR / 240 min (T3, Globex)', 231, None),
              ('t3r', 'v2 bigger moves 0.80 ADR / 240 min (T3R, RTH)', 231, 'closed without a look: RTH-only is underpowered (next-tests Addendum G)'),
              ('t6', 'v2 + how today went (T6)', 234, 'not run: T1 did not reject, so the fixed sequence stops (Amendment 1 M9)'),
              ('t7', 'v2 minus one input group (T7)', 235, 'no input group qualified to drop (look 686): no ES confirmation run'),
              ('t8', 'v2 on RTH (T8)', 236, 'closed without a look: RTH-only DRY could not see +0.03 R (Addendum G)'),
              ('v3_NQ', 'v3 all hours, NQ (description, spent data)', 237, None), ('v3_ES', 'v3 all hours, ES (the one look)', 237, None)]


def compare_block(T1v):
    """Series for the comparison chart (cumulative $ per 1 MNQ-equivalent at STRESS): v1 (all / RTH / Globex; fold 2018 flagged), v2 ES and NQ,
    the v2 forward shadow, then the next-test model arms as they are read (T1 / T4 / T5 are not trading arms: their results live on the card)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'next_tests'))
    import common as NC
    usd_r = NC.mnq_usd_per_R(0.40)
    out = []

    def add(mid, name, status, dates, vals, note):
        v = np.asarray(vals, float)
        out.append({'id': mid, 'name': name, 'status': status, 'n': int(len(v)), 'meanUsd': round(float(v.mean()), 2) if len(v) else None,
                    'totalUsd': round(float(v.sum()), 0) if len(v) else None, 'note': note, 'weekly': _cum_weekly(dates, v) if len(v) else []})
    if T1v is not None:
        add('v1', 'v1 (RTH + Globex)', 'NOT PASSED', T1v.trade_date, T1v.usd_today, 'row 226: scored from 2017-12-14; fold 2018 (59% of trades) used a non-nested threshold')
        for s_, nm in (('RTH', 'v1 RTH only'), ('GLOBEX', 'v1 Globex only')):
            t = T1v[T1v.session == s_]
            add('v1_' + s_.lower(), nm, 'NOT PASSED', t.trade_date, t.usd_today, 'part of v1')
    for key, tag, nm, st in (('v2_es', 'ES_skill', 'v2 ES (the skill test)', 'SKILL PASS, ~0 after cost'),
                             ('v2_nq', 'NQ_describe', 'v2 NQ (description)', 'DESCRIPTION')):
        tp = os.path.join(SM, f'v2_trades_{tag}.parquet')
        if os.path.exists(tp):
            T = pd.read_parquet(tp).sort_values('decision_ts')
            add(key, nm, st, T.trade_date, T.R_STRESS * usd_r, 'row 228: Globex, scored from 2019-12-14')
    fwd = os.path.join(SM, 'forward', 'forward_log.parquet')
    T = pd.read_parquet(fwd) if os.path.exists(fwd) else None
    T = T[T.fired & T.R_STRESS.notna()] if T is not None and len(T) else None
    if T is not None and len(T):
        add('v2_fwd', 'v2 NQ forward shadow (new data)', 'RUNNING', T.trade_date, T.R_STRESS * usd_r, 'no orders; nightly since 2026-12-01')
    else:
        out.append({'id': 'v2_fwd', 'name': 'v2 NQ forward shadow (new data)', 'status': 'RUNNING', 'n': 0, 'weekly': [],
                    'disabled': 'no forward trade yet (first nightly run 2026-12-01 16:20 ET)'})
    nt = os.path.join(SM, 'next_tests', 'compare_series.json')         # written by the next-test scripts after each read
    done = json.load(open(nt)) if os.path.exists(nt) else {}
    for mid, nm, row, closed in NEXT_TESTS:
        if mid in done:
            out.append(done[mid])
        else:
            out.append({'id': mid, 'name': nm, 'status': 'CLOSED' if closed else 'NOT RUN', 'n': 0, 'weekly': [],
                        'disabled': closed or f'not run yet (register row {row})'})
    es_cost = 'ES lines include ES costs (~4x MNQ in R per trade): read them as skill, not as MNQ P&L'   # Opus v3 ES review S3
    for o in out:
        if o.get('n') and (o['id'] == 'v2_es' or o['id'].endswith('_ES')) and es_cost not in (o.get('note') or ''):
            o['note'] = ((o.get('note') or '') + '; ' + es_cost).lstrip('; ')
    return out


def v2_block():
    """Row 228 (v2: Globex, one wide shape): the ES skill test (look 665, the pre-registered test) and the NQ description (look 666, NOT a test:
    v2 was designed after seeing NQ). Weekly cumulative STRESS net R and the hour-matched random baseline of the same trades."""
    out = {}
    ap = os.path.join(ROOT, 'reports', 'stat_model_v2_gateA_hourcells_audit_20261201.json')     # MF-A audit (look 667): unbiased hour-cell IC
    audit = json.load(open(ap)) if os.path.exists(ap) else {}
    for key, tag in (('es', 'ES_skill'), ('nq', 'NQ_describe')):
        tp = os.path.join(SM, f'v2_trades_{tag}.parquet')
        rp = os.path.join(ROOT, 'reports', f'stat_model_v2_{tag}.json')
        if not (os.path.exists(tp) and os.path.exists(rp)):
            continue
        T = pd.read_parquet(tp).sort_values('decision_ts')
        r = json.load(open(rp))
        wk = pd.to_datetime(T.trade_date).dt.to_period('W-FRI').dt.end_time.dt.strftime('%Y-%m-%d')
        g = pd.DataFrame({'date': wk, 'R': T.R_STRESS, 'rand': T.R_random_hour, 'Rr': T.R_REALISTIC}).groupby('date', sort=True).sum().cumsum()
        a = audit.get(key.upper(), {})
        test = key == 'es'
        out[key] = {'look': r['look_id'], 'test': test, 'PASS': r['PASS'], 'ic': round(a.get('ic_hour_cells', r['ic_month_hour']), 4),
                    'ic_cells': 'hour' if a else 'month x hour', 'ic_month_hour': round(r['ic_month_hour'], 4),
                    'p_gateA': a.get('p_hour_cells', r['p_gateA']) if test else None, 'p_gateB': r['p_gateB'] if test else None, 'gain_vs_random': round(r['gain_vs_random_hour'], 4), 'trades': r['summary']['trades'],
                    'trades_per_year': r['summary']['trades_per_year'], 'mean_R_stress': r['summary']['STRESS']['mean_R'],
                    'mean_R_realistic': r['summary']['REALISTIC']['mean_R'], 'by_year_R': r['summary']['by_year_R_STRESS'],
                    'weekly': [{'date': d, 'cumR': round(float(x.R), 2), 'cumRandom': round(float(x.rand), 2), 'cumRealistic': round(float(x.Rr), 2)} for d, x in g.iterrows()]}
    fs = os.path.join(SM, 'forward', 'forward_summary.json')
    if os.path.exists(fs):
        out['forward'] = json.load(open(fs))
    if out:
        out['note'] = ('v2 = Globex only, one wide bracket (0.40 x ADR, 120 min, placed from the fill). ES is the pre-registered skill test (passed both gates). '
                       'The NQ line is a description, not a test (v2 was designed after seeing NQ), so it shows no p-values. Ranking skill IC uses hour cells: '
                       'the pre-registered month-by-hour cells inflated it (look 667).')
    return out


def notes(T, reps):
    """Opus xhigh review 2026-11-30 (must-fix 2, 4): disclose that 'today's cost' rests on a volatility-spike ADR, and never claim a forward test that
    the prereg did not grant (only a session that PASSED discovery and is confirmed on SEEN goes forward)."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import train as TR
    ev = pd.read_parquet(os.path.join(SM, 'events_NQ.parquet'))
    a = ev[ev.trade_date <= TR.FREEZE].groupby('trade_date').adr20.first()
    adr_t = float((reps.get('discovery') or {}).get('adr_today') or a.iloc[-20:].median())
    med = float(a.iloc[-250:].median())
    c = TR.cost_pts(T.outcome.to_numpy(), (T.session == 'RTH').to_numpy())
    w = T.w_adr.astype(float).to_numpy()
    r_med = float((T.R.to_numpy() + c / (w * adr_t) - c / (w * med)).sum())
    cost = (f"Costs are charged at today's ADR ({adr_t:.0f} pts = the last 20 sessions, a volatility spike); at the 1-year median ADR "
            f"({med:.0f} pts) the same trades total {r_med:+.0f} R instead of {float(T.R.sum()):+.0f} R.")
    g = reps.get('discovery', {}) or {}
    gs = reps.get('seen', {}) or {}
    go = [s for s in ('RTH', 'GLOBEX') if ((g.get('gates') or {}).get(s) or {}).get('PASS') and ((gs.get('gates') or {}).get(s) or {}).get('SEEN_CONFIRMS')]
    fwd = ('v1: forward shadow test for: ' + ', '.join(go) + ' (no orders).') if go else 'v1: nothing passed, so v1 goes to no forward test (v2 has its own NQ forward shadow, above).'
    return cost, fwd


def publish(card):
    js = os.path.join(SM, 'stat_model_card.json')
    json.dump(card, open(js, 'w'), default=float)
    script = ("import { mergeIntoMonitorFile } from './scripts/lib/monitorFileMerge.mjs'; import fs from 'fs';"
              "const card = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));"
              "await mergeIntoMonitorFile('public/learning_monitor.json', { statModel: card }, 'statmodel'); console.log('merged statModel');")
    r = subprocess.run(['node', '--input-type=module', '-e', script, js], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag')
    ap.add_argument('--publish', action='store_true')
    a = ap.parse_args()
    c = build(a.tag)
    print(json.dumps({k: c.get(k) for k in ('state', 'dry', 'totals', 'last90', 'tau')}, default=float))
    print('weekly points', len(c.get('weekly', [])), 'bytes', len(json.dumps(c, default=float)))
    if a.publish:
        if c.get('dry'):
            raise SystemExit('refusing to publish a DRY (synthetic) card to the live page')
        publish(c)
