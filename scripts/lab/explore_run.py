"""Research Lab Factor Explorer: one run = log the trial FIRST (hr-023, lab_trials -> nightly research_looks), then build decisions +
factor buckets (explore_engine.py) and score every session x bucket x direction (explore_stats.py). Called by the lab-query sidecar
(/explore) and from the shell: scratch/.venv/bin/python -I scripts/lab/explore_run.py --root NQ --factor vix_level"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
sys.path.insert(0, HERE)
import explore_engine as E  # noqa: E402
import explore_stats as S  # noqa: E402
import factor_guard as FG  # noqa: E402
import trials as TR  # noqa: E402

ENGINE = 'lab-explore v1 (2026-12-04)'
K_BUCKETS = {'va4h_migration': 7, 'va4h_acceptance': 3, 'day_of_week': 5}     # categories a run can show; numeric factors = 3 thirds


def run(root, factor, domain='market_explore', log=True):
    t0 = time.time()
    root = root.upper()
    factors = FG.load_factors()
    if factor not in factors:
        raise E.Unavailable(f'unknown factor {factor}')
    if factors[factor].get('explorerPending'):
        raise E.Unavailable(f"{factors[factor]['label']}: {factors[factor]['explorerPending']}")
    if domain != 'market_explore':
        raise E.Unavailable('only the market domain is open so far (setups_recent follows)')
    config = {'page': 'factor_explorer', 'engine': ENGINE, 'domain': domain, 'root': root, 'factor': factor,
              'sessions': list(E.SESSIONS), 'buckets': 'past-only thirds (250 / min 60)' if factor not in K_BUCKETS else 'categories'}
    k = S.k_choices(K_BUCKETS.get(factor, 3), len(E.SESSIONS))
    trial_id = TR.log_trial(domain, 'EXPLORE', 'factor_explorer', config, k_choices=k) if log else None
    n_trials = TR.cumulative_trials(domain)['total']
    dec, f, kind = E.build(root, factor, domain)
    cost = E.costs(root)
    out = {'config': config, 'config_hash': TR.config_hash(config), 'trial_id': trial_id, 'k_choices': k, 'n_trials': n_trials,
           'factor': {'id': factor, 'label': f['label'], 'role': f['role'], 'source': f['source'], 'kind': kind, 'mask_from': f['mask_from']},
           'cost': cost, 'window': {'name': 'EXPLORE', 'from': str(dec.trade_date.min().date()), 'to': str(dec.trade_date.max().date()),
                                    'note': 'Lab store EXPLORE rows: vault and the sealed year never read'},
           'sessions': {}}
    for s, spec in E.SESSIONS.items():
        g = dec[dec.session == s].reset_index(drop=True)
        buckets = S.sort_buckets([b for b in g.bucket.dropna().unique()])
        rules = []
        for i, b in enumerate(buckets):
            for d in (1, -1):
                rules.append(S.rule_stats(g, b, d, cost, n_trials, seed=1000 * i + (d > 0)))
        out['sessions'][s] = {'label': spec['label'], 'decisions': int(len(g)), 'with_bucket': int(g.bucket.notna().sum()),
                              'buckets': S.bucket_table(g), 'rules': rules}
    out['seconds'] = round(time.time() - t0, 2)
    return S.nan_none(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--factor', required=True)
    a = ap.parse_args()
    r = run(a.root, a.factor)
    brief = {s: [(x['bucket'], x['direction'], x['n'], x['verdict'], round(x.get('net_r') or 0, 4), round(x.get('edge_over_random_r') or 0, 4),
                  x.get('placebo_p'), x.get('dsr')) for x in v['rules']] for s, v in r['sessions'].items()}
    print(json.dumps({'trial_id': r['trial_id'], 'n_trials': r['n_trials'], 'window': r['window'], 'seconds': r['seconds'], 'rules': brief}, indent=1, default=str))


if __name__ == '__main__':
    main()
