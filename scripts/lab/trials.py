"""Research Lab trial log (P2, design v2 section 5.2). Every Factor Explorer / Strategy Builder run that reads outcomes calls log_trial()
BEFORE computing anything (hr-023); the nightly scripts/lab/rollup_trials.mjs turns each day's distinct configs into research_looks rows
(family research_lab_<domain>, registered in scripts/quant/domain_groups.json), so later preregs count Lab exploration too.
cumulative_trials() = the ledger's count for the domain's group (validate.trial_count, which already includes rolled-up Lab days) + Lab trials
not yet rolled up (distinct configs, each charged its k_choices). Never resets per session. DB password only from .env."""
import hashlib
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))

DOMAINS = {
    'market_explore': {'group': 'lab_market_explore_pre_sealed', 'family': 'research_lab_market_explore', 'windows': ('EXPLORE',)},
    'setups_recent': {'group': 'setups_recent_2026_06_15', 'family': 'research_lab_setups_recent', 'windows': ('RECENT',)},
}


def _env():
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def _conn():
    import psycopg2
    e = _env()
    return psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])


def config_hash(config):
    return hashlib.sha1(json.dumps(config, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def log_trial(domain, window, page, config, k_choices=1, conn=None):
    if domain not in DOMAINS:
        raise ValueError(f'unknown lab domain {domain}')
    if window not in DOMAINS[domain]['windows']:
        raise ValueError(f'domain {domain} is not explorable on window {window} (VAULT / SEALED / RECENT price rules: design v2 5.1)')
    own = conn is None
    c = conn or _conn()
    try:
        cur = c.cursor()
        cur.execute('INSERT INTO lab_trials (domain, data_window, page, config_hash, config, k_choices) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id',
                    (domain, window, page, config_hash(config), json.dumps(config, default=str), int(max(1, k_choices))))
        tid = cur.fetchone()[0]
        c.commit()
        return tid
    finally:
        if own:
            c.close()


def cumulative_trials(domain, conn=None):
    import validate as V
    d = DOMAINS[domain]
    ledger = V.trial_count(d['group'])
    own = conn is None
    c = conn or _conn()
    try:
        cur = c.cursor()
        cur.execute('SELECT COALESCE(SUM(k), 0) FROM (SELECT config_hash, MAX(k_choices) AS k FROM lab_trials WHERE domain = %s AND look_id IS NULL GROUP BY 1) t', (domain,))
        pending = int(cur.fetchone()[0])
    finally:
        if own:
            c.close()
    return {'domain': domain, 'group': d['group'], 'ledger': ledger, 'lab_pending': pending, 'total': ledger + pending}


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        assert config_hash({'a': 1, 'b': [2, 3]}) == config_hash({'b': [2, 3], 'a': 1})
        for bad in (('nope', 'EXPLORE'), ('market_explore', 'VAULT'), ('market_explore', 'SEALED'), ('setups_recent', 'EXPLORE')):
            try:
                log_trial(bad[0], bad[1], 'selftest', {}, conn=object()); raise AssertionError(f'accepted {bad}')
            except ValueError:
                pass
        print('[trials selftest] ok;', json.dumps({k: cumulative_trials(k) for k in DOMAINS}))
