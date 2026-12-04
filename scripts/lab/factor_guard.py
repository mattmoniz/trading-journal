"""Fail-closed guard for Research Lab factors (design v2 section 8, owed before P4: blind TAGS, not just blind outcomes; 2026-12-04).

A factor that is itself a blind forward stream (Swing10 tags until day 40, early-direction labels, tell bar speed, the daily-lean forward
shadow, ...) must never be joinable to outcomes on the dates its stream covers until the stream is read. Rules:
  * every entry of scripts/lab/factors.json must carry the key `blindStream` (null or a stream key); a missing key refuses the registry;
  * a named stream present in public/lab_blind_registry.json -> the factor is masked from the stream's `since` date (inclusive);
  * a named stream NOT in the registry (read done, or the registry failed to list it) -> refused unless the entry names the read in
    `readDone` (then unmasked);
  * a missing or unreadable blind registry refuses every factor that names a stream.
Usage: load_factors() -> {id: factor with 'mask_from' (ISO date or None)}; mask(df, factor_id, date_col) nulls masked values in place.
`python -I scripts/lab/factor_guard.py --selftest` checks the rules on synthetic registries."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FACTORS = os.path.join(HERE, 'factors.json')
REGISTRY = os.path.join(ROOT, 'public', 'lab_blind_registry.json')


class FactorRefused(Exception):
    pass


def resolve(factors, streams):
    """factors: list of dicts; streams: list of registry dicts or None (unreadable). -> {id: factor + mask_from}."""
    by_key = {s['key']: s for s in (streams or [])}
    out = {}
    for f in factors:
        fid = f.get('id')
        if not fid:
            raise FactorRefused('factor without id')
        if 'blindStream' not in f:
            raise FactorRefused(f'{fid}: no blindStream key (declare null or a stream key)')
        key = f['blindStream']
        mask_from = None
        if key is not None:
            if streams is None:
                raise FactorRefused(f'{fid}: blind registry unreadable, stream {key} cannot be checked')
            if key in by_key:
                mask_from = by_key[key].get('since')
                if not mask_from:
                    raise FactorRefused(f'{fid}: stream {key} has no since date')
            elif not f.get('readDone'):
                raise FactorRefused(f'{fid}: stream {key} not in the blind registry and no readDone named')
        if fid in out:
            raise FactorRefused(f'{fid}: duplicate id')
        out[fid] = {**f, 'mask_from': mask_from}
    return out


def load_factors(factors_path=FACTORS, registry_path=REGISTRY):
    factors = json.load(open(factors_path))['factors']
    try:
        streams = json.load(open(registry_path))['streams']
    except Exception:
        streams = None
    return resolve(factors, streams)


def mask(df, factor, date_col, value_cols):
    """Null `value_cols` of df on rows dated on/after the factor's mask_from (in place). Returns the number of rows masked."""
    import pandas as pd
    m = factor.get('mask_from')
    if not m:
        return 0
    sel = pd.to_datetime(df[date_col]).dt.tz_localize(None) >= pd.Timestamp(m)
    df.loc[sel, value_cols] = None
    return int(sel.sum())


def _selftest():
    streams = [{'key': 's:a', 'since': '2026-11-16'}]
    ok = resolve([{'id': 'x', 'blindStream': None}, {'id': 'y', 'blindStream': 's:a'}, {'id': 'z', 'blindStream': 's:gone', 'readDone': 'look 999'}], streams)
    assert ok['x']['mask_from'] is None and ok['y']['mask_from'] == '2026-11-16' and ok['z']['mask_from'] is None
    bad = [
        [{'id': 'x'}],                                         # key missing
        [{'id': 'y', 'blindStream': 's:gone'}],                # stream gone, no read named
        [{'id': 'x', 'blindStream': None}, {'id': 'x', 'blindStream': None}],
    ]
    for b in bad:
        try:
            resolve(b, streams); raise AssertionError(f'not refused: {b}')
        except FactorRefused:
            pass
    try:
        resolve([{'id': 'y', 'blindStream': 's:a'}], None); raise AssertionError('unreadable registry not refused')
    except FactorRefused:
        pass
    import pandas as pd
    df = pd.DataFrame({'d': ['2026-11-15', '2026-11-16', '2026-11-20'], 'v': [1.0, 2.0, 3.0]})
    assert mask(df, ok['y'], 'd', ['v']) == 2 and df['v'].isna().tolist() == [False, True, True]
    real = load_factors()
    blind = {k: v['mask_from'] for k, v in real.items() if v['mask_from']}
    print('[factor_guard selftest] 8 checks passed;', json.dumps({'factors': len(real), 'masked': blind}))


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        _selftest()
    else:
        print(json.dumps({k: v['mask_from'] for k, v in load_factors().items()}, indent=1))
