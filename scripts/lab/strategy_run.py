"""Research Lab P5 Strategy Builder (design v2 section 3e; 2026-12-04). Bounded: a rule only SELECTS among B0's own candidate fires.

A strategy = B0 (the live book, every live gate, hr-073) + one skip rule built from a factor: SKIP the fires (of a family, or all) whose
factor bucket is in the chosen set, or TAKE ONLY those. It is replayed through the tournament's own simulate_book (hr-022) from the
nightly B0 context (scripts/lab/b0_context.py), so day switches, off-day and the $1k DLL react to the skips exactly as live would.
Always shown against B0 itself:
  * net / trades / max trailing DD, replay and forward windows (forward = the tournament's FORWARD_START on);
  * the tournament's own champion-vs-challenger score (day-block bootstrap, jackknife, up / down split);
  * Lucid evaluation ($2k trailing / $3k target, simulate_prop_eval) passes and busts for both;
  * random-timing placebo: the rule's skip pattern circularly shifted over the same in-scope fires (40 replays), edge = rule minus median;
  * luck check: deflated Sharpe of the daily difference against the domain's cumulative tries; halves = before / after 2026-10-12;
  * the "$100 a day" reality check: net per day at 1 MNQ vs $100, and the smallest daily edge this sample could detect.
Every run logs a Lab trial BEFORE any outcome is read (hr-023); k = 2 modes x every non-trivial bucket subset.
Usage: scratch/.venv/bin/python -I -W ignore scripts/lab/strategy_run.py --factor vix_level --mode skip --buckets "High third" [--scope VALUE_FADE]"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'fire_sim'), HERE):
    sys.path.insert(0, p)
import b0_context as B  # noqa: E402
import explore_engine as E  # noqa: E402
import explore_stats as S  # noqa: E402
import factor_guard as FG  # noqa: E402
import trials as TR  # noqa: E402
import validate as V  # noqa: E402

ENGINE = 'lab-strategy v1 (2026-12-04)'
N_PLACEBO = 40
TARGET_PER_DAY = 100.0
CONFOUND = pd.Timestamp('2026-10-12')
LUCID_FEE_RT, SIM1_FEE_RT = 1.0, 2.0


def _replay(T, ctx, skip_ids):
    spec = dict(ctx['champ_spec'])
    if spec.get('signal_skip'):
        raise E.Unavailable('the champion already has a signal skip; combining two is not supported yet')
    spec['signal_skip'] = {'model': 'explicit_ids', 'ids': sorted(int(i) for i in skip_ids)}
    return np.asarray(T.simulate_book(ctx['work'], ctx['all_days'], spec, ctx['unit_stats'], sig_class_map=ctx['sig_class_map'],
                                      p2_skip_set=ctx['p2_skip_set'], p2_v2_skip_set=ctx['p2_v2_skip_set'], blind_mask=ctx['blind_mask']), bool)


def _daily(w, mask):
    return pd.Series(np.where(mask, w.y.to_numpy(float), 0.0)).groupby(w.eff_session_date.astype(str).to_numpy(), sort=True).sum()


def _book(T, w, mask, sel):
    m = T.compute_book_metrics(w[sel].reset_index(drop=True), mask[sel])
    m.pop('fires', None)
    return m


def run(factor, mode, buckets, scope='ALL', log=True, n_placebo=N_PLACEBO):
    import tournament as T
    t0 = time.time()
    if mode not in ('skip', 'take_only'):
        raise E.Unavailable('mode must be skip or take_only')
    if scope not in E.FAMILIES:
        raise E.Unavailable(f'unknown setup family {scope}')
    factors = FG.load_factors()
    if factor not in factors:
        raise E.Unavailable(f'unknown factor {factor}')
    ctx = B.load()
    w = ctx['work']
    dec = E.fire_frame(w)
    lab, _vals, kind, f = E.bucket_fires(dec, factor, factors)          # factor readings only: no outcome read yet
    labels = S.sort_buckets([b for b in lab.dropna().unique()])
    buckets = [b for b in buckets if b in labels]
    if not buckets or len(buckets) == len(labels):
        raise E.Unavailable(f'pick at least one and not every bucket of: {", ".join(labels)}')
    in_scope = np.ones(len(w), bool) if scope == 'ALL' else (w.bet_class.astype(str) == scope).to_numpy()
    has = lab.notna().to_numpy()
    chosen = lab.isin(buckets).to_numpy()
    skip = in_scope & has & (chosen if mode == 'skip' else ~chosen)   # no reading -> never skipped (like B6)
    config = {'page': 'strategy_builder', 'engine': ENGINE, 'domain': 'setups_recent', 'baseline': ctx['champ_spec'].get('id'),
              'factor': factor, 'mode': mode, 'buckets': sorted(buckets), 'scope': scope, 'context_built_at': ctx['built_at']}
    k = 2 * max(1, 2 ** len(labels) - 2)
    trial_id = TR.log_trial('setups_recent', 'RECENT', 'strategy_builder', config, k_choices=k) if log else None
    n_trials = TR.cumulative_trials('setups_recent')['total']

    b0 = np.asarray(ctx['b0_mask'], bool)
    if not (_replay(T, ctx, []) == b0).all():
        raise E.Unavailable('the B0 replay does not match the nightly B0 (context stale?); rebuild scratch/lab/b0_context.pkl')
    cand = _replay(T, ctx, w.id[skip])
    dates = pd.to_datetime(w.eff_session_date)
    fwd = (w.eff_session_date.astype(str) >= ctx['forward_start']).to_numpy()
    windows = {'all': np.ones(len(w), bool), 'replay': ~fwd, 'forward': fwd}
    books = {name: {'b0': _book(T, w, b0, sel), 'rule': _book(T, w, cand, sel)} for name, sel in windows.items()}
    b0_m, c_m = books['all']['b0'], books['all']['rule']
    comp = T.score_challenger_vs_champion(w, cand, b0, b0_m['max_trailing_dd'], c_m['max_trailing_dd'])
    prop = {'b0': T.simulate_prop_eval(w, b0), 'rule': T.simulate_prop_eval(w, cand)}
    for v in prop.values():
        v.pop('curve', None)
    d0, d1 = _daily(w, b0), _daily(w, cand)
    diff = (d1 - d0)
    days = len(diff)
    # placebo: the same skip pattern, circularly shifted over the in-scope fires that have a reading (keeps its day clustering)
    pool = np.flatnonzero(in_scope & has)
    P = V.circular_shift_placebo(skip[pool].astype(float), n=n_placebo, seed=11, min_shift=1)
    pl_net = np.array([float(np.where(_replay(T, ctx, w.id.to_numpy()[pool[p != 0]]), w.y.to_numpy(float), 0.0).sum()) for p in P])
    rule_net = float(np.where(cand, w.y.to_numpy(float), 0.0).sum())
    p_val = float((1 + np.sum(pl_net >= rule_net)) / (n_placebo + 1))
    edge = rule_net - float(np.median(pl_net))
    pre = diff[pd.to_datetime(diff.index) < CONFOUND]
    post = diff[pd.to_datetime(diff.index) >= CONFOUND]
    h1 = float(pre.mean()) if len(pre) else None
    h2 = float(post.mean()) if len(post) else None
    dsr = V.deflated_sharpe(diff.to_numpy(float), n_trials)
    sd = float(diff.std(ddof=1)) if days > 1 else float('nan')
    mde = 2.5 * sd / math.sqrt(days) if days > 1 else None
    changed = int((cand != b0).sum())
    gain = float(diff.sum())
    per_day = float(d1.mean())
    grey = []
    if changed < 20: grey.append(f'changes only {changed} of B0\'s trades')
    if h1 is None or h2 is None: grey.append('no days on one side of 10-12')
    elif (h1 > 0) != (h2 > 0): grey.append('before and after 10-12 disagree in sign')
    if comp.get('jackknife_pass') is False: grey.append('the gain rests on its single best day')
    if changed < 5:
        verdict, why = 'TOO FEW TRADES', f'the rule changes only {changed} of B0\'s trades'
    elif gain <= 0 or p_val > 0.10:
        verdict = 'NO EDGE'
        why = (f'loses ${abs(gain):,.0f} against B0 over {days} days' if gain <= 0
               else f'the same skip pattern at shifted times does this well {p_val:.0%} of the time')
    elif grey or not (dsr == dsr and dsr >= 0.90):
        verdict = 'COULD BE LUCK'
        why = (f'beats B0 by ${gain:,.0f} and beats shifted timing (p {p_val:.2f}), but after {n_trials:,} tries the chance it is more '
               f'than the luckiest try is {dsr:.0%}' if dsr == dsr else f'beats B0 by ${gain:,.0f} but too short to judge')
        if grey:
            why += '; ' + '; '.join(grey)
    else:
        verdict = 'WORTH TESTING'
        why = (f'beats B0 by ${gain:,.0f} over {days} days, beats shifted timing (p {p_val:.2f}) and survives {n_trials:,} tries; next: a '
               'forward challenger slot (CONFIRM) on days it has not seen')
    out = {'config': config, 'config_hash': TR.config_hash(config), 'trial_id': trial_id, 'k_choices': k, 'n_trials': n_trials,
           'factor': {'id': factor, 'label': f['label'], 'role': f['role'], 'kind': kind, 'mask_from': f['mask_from']}, 'labels': labels,
           'window': {'from': str(dates.min().date()), 'to': str(dates.max().date()), 'forward_start': ctx['forward_start'], 'days': days},
           'skipped_fires': int(skip.sum()), 'changed_trades': changed, 'books': books, 'comparison': comp, 'prop_eval': prop,
           'placebo': {'n': n_placebo, 'p': p_val, 'median_net': float(np.median(pl_net)), 'p10': float(np.quantile(pl_net, 0.1)),
                       'p90': float(np.quantile(pl_net, 0.9)), 'edge_over_random': edge},
           'gain': gain, 'halves': {'labels': ['before 10-12', 'after 10-12'], 'per_day': [h1, h2]}, 'dsr': dsr,
           'reality': {'target_per_day': TARGET_PER_DAY, 'rule_per_day': per_day, 'b0_per_day': float(d0.mean()),
                       'lucid_per_day': per_day + (SIM1_FEE_RT - LUCID_FEE_RT) * c_m['trades'] / max(days, 1),
                       'mde_per_day': mde, 'days': days},
           'verdict': verdict, 'why': why, 'grey_reasons': grey,
           'basis': "fire_sim LIVE band, 1 MNQ, net of Sim1's $2 round trip (Lucid charges $1: 'Lucid per day' adds the $1 back per trade)"}
    out['seconds'] = round(time.time() - t0, 1)
    return S.nan_none(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--factor', required=True)
    ap.add_argument('--mode', default='skip')
    ap.add_argument('--buckets', required=True, help='comma-separated bucket labels')
    ap.add_argument('--scope', default='ALL')
    a = ap.parse_args()
    r = run(a.factor, a.mode, [b.strip() for b in a.buckets.split(',')], a.scope)
    print(json.dumps({k: r[k] for k in ('trial_id', 'n_trials', 'verdict', 'why', 'gain', 'changed_trades', 'placebo', 'halves', 'dsr', 'reality', 'seconds')}, indent=1, default=str))
    print(json.dumps({w: {b: {k: v[b][k] for k in ('net', 'trades', 'max_trailing_dd')} for b in ('b0', 'rule')} for w, v in r['books'].items()}))


if __name__ == '__main__':
    main()
