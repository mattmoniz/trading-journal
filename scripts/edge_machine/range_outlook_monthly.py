#!/usr/bin/env python3
"""Edge machine build item 2c (docs/EDGE_MACHINE_DESIGN_20261217.md section 7c): the 1 to 3 month RANGE outlook, frozen monthly, graded.

What it says: how big the average daily range of the next 21 and 63 sessions is likely to be (NQ; ES / RTY beside), as a band, and a word
(QUIET / NORMAL / WIDE against the last year). Size only, never direction. Information and planning only: it gates nothing (hr-073).
Model = register row 683's M1 (recent range a20 + a63 + the index's implied vol), code reused from scripts/edge_plan/range_outlook_spreads.py
(hr-022). Coefficients and the error band are fitted ONLY on 2016-09-09..2025-05-16 (the explore window; the sealed window is never read
for fitting); recent sessions enter only as inputs. Graded against the simple rule 'the next h sessions look like the last h' (row 683).
Drop rule (section 7c): once 12 one-month NQ forecasts are graded, if the model's squared log error is not below the simple rule's, the
outlook says so on every page and falls back to the simple rule.
  run      nightly: grade every frozen forecast whose window has closed; freeze this month's forecast if none yet; write latest + attestation
  --force  re-freeze this month's forecast (refuses if it was already graded)
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/range_outlook_monthly.py run"""
import datetime, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)
import range_outlook_spreads as RS  # noqa: E402

OUT = os.path.join(REPO, 'reports', 'edge_machine', 'outlook'); LATEST = os.path.join(REPO, 'reports', 'edge_machine', 'outlook_latest.json')
FIT_END = pd.Timestamp('2025-05-16'); ROOTS = ('NQ', 'ES', 'RTY'); HS = (21, 63); FEATS = RS.MODELS['M1']
WORD_LOOK, DROP_AFTER, IMP_MAX_AGE = 252, 12, 3


def et_today():
    from zoneinfo import ZoneInfo
    return pd.Timestamp(datetime.datetime.now(ZoneInfo('America/New_York')).date())   # trading date in ET (cv-073); drops the forming session


def frame(root):
    """row 683's inputs over the whole panel; the forming session (today, ET) is dropped."""
    RS.END = '2100-01-01'; X = RS.build(root)
    # a missing panel day (RTY 2026-12-03) blanks the strict 20 / 63-session means for 20 / 63 sessions (cv-134): fill ONLY those gaps with a
    # NaN-tolerant mean (15 of 20, 50 of 63 sessions present); rows the strict mean already covers are untouched (row 683's definition)
    X['a20'] = X['a20'].fillna(np.log(X['r'].rolling(20, min_periods=15).mean())); X['a63'] = X['a63'].fillna(np.log(X['r'].rolling(63, min_periods=50).mean()))
    return X[X.index < et_today()]


def fit(X, h):
    """M1 on explore rows whose whole target window ends by FIT_END; the walk-forward log-error quantiles (row 683 method) for the band."""
    y, nv = RS.targets(X['r'], h); pos = np.arange(len(X)); end_pos = int(np.searchsorted(X.index, FIT_END, 'right')) - 1
    ok = (np.isfinite(y) & np.isfinite(X[FEATS]).all(axis=1)).values & (pos + h <= end_pos)
    assert X.index[pos[ok] + h].max() <= FIT_END, 'a fitted target window reaches past the explore window'
    A = np.column_stack([np.ones(ok.sum()), X[FEATS].values[ok]]); b, *_ = np.linalg.lstsq(A, y.values[ok], rcond=None)
    Xe = X[X.index <= FIT_END]; ev = RS.evaluate(Xe, h, {'M1': FEATS})
    e_m, e_n = ev['y'] - ev['pred']['M1'], ev['y'] - ev['naive']
    q = lambda e: [float(np.quantile(e, p)) for p in (0.10, 0.50, 0.90)]
    return dict(coef=[float(v) for v in b], fit_rows=int(ok.sum()), band_log=q(e_m), naive_band_log=q(e_n),
                wf_mse_model=float(np.mean(e_m ** 2)), wf_mse_naive=float(np.mean(e_n ** 2)), wf_n=int(len(e_m)))


def word(X, pred_frac, h):
    """QUIET / NORMAL / WIDE: the forecast against the last WORD_LOOK sessions' trailing-h mean ranges (terciles), all known today."""
    hist = X['r'].rolling(h).mean().dropna().iloc[-WORD_LOOK:]
    lo, hi = np.quantile(hist, [1 / 3, 2 / 3]); pct = float((hist < pred_frac).mean())
    return ('QUIET' if pred_frac < lo else ('WIDE' if pred_frac > hi else 'NORMAL')), pct


def forecast(root):
    X = frame(root); last = X.index[-1]; row = X.iloc[-1]
    import panel as P
    d = P.load(root, 'daily'); d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize(); close = float(d.loc[last, 'sess_last'])
    out = dict(root=root, as_of=str(last.date()), close=close, imp=float(np.exp(row['imp'])) if np.isfinite(row['imp']) else None, horizons={})
    for h in HS:
        f = fit(X, h); a20_pts = float(np.exp(row['a20']) * close); naive = float(X['r'].iloc[-h:].mean())
        if np.isfinite(row[FEATS]).all():
            lp = f['coef'][0] + float(np.dot(f['coef'][1:], row[FEATS].values)); model = 'M1'
        else:
            lp = float(np.log(naive)); model = 'NAIVE (an input is missing)'
        frac = float(np.exp(lp)); w, pct = word(X, frac, h)
        out['horizons'][str(h)] = dict(model=model, range_frac=frac, range_pts=frac * close, band_pts=[float(np.exp(lp + e) * close) for e in (f['band_log'][0], f['band_log'][2])],
                                       naive_pts=naive * close, last20_pts=a20_pts, vs_last20=frac * close / a20_pts - 1.0, word=w, pct_of_last_year=pct,
                                       fit=f, inputs={k: float(row[k]) for k in FEATS})
    return out


def grade_all():
    """Every frozen file whose h-session window has closed gets graded once (realized mean range vs the forecast and the simple rule)."""
    graded = []
    cache = {r: frame(r) for r in ROOTS}
    for fn in sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []:
        if not fn.startswith('outlook_') or not fn.endswith('.json'): continue
        p = os.path.join(OUT, fn); F = json.load(open(p)); changed = False
        for fc in F['forecasts']:
            X = cache[fc['root']]; a = pd.Timestamp(fc['as_of'])
            for h, H in fc['horizons'].items():
                h = int(h)
                if 'grade' in H: graded.append((fc['root'], h, H['grade'])); continue
                after = X[X.index > a]
                if len(after) < h: continue
                real = float(after['r'].iloc[:h].mean()); y = np.log(real)
                naive_frac = H['naive_pts'] / fc['close']
                H['grade'] = dict(realized_frac=real, realized_pts=real * fc['close'], err_model=float(y - np.log(H['range_frac'])), err_naive=float(y - np.log(naive_frac)),
                                  inside_band=bool(H['band_pts'][0] <= real * fc['close'] <= H['band_pts'][1]), graded_on=str(et_today().date()))
                graded.append((fc['root'], h, H['grade'])); changed = True
        if changed:
            tmp = p + '.tmp'; json.dump(F, open(tmp, 'w'), indent=1); os.replace(tmp, p)
    return graded


def scoreboard(graded):
    sb = {}
    for root in ROOTS:
        for h in HS:
            g = [x[2] for x in graded if x[0] == root and x[1] == h]
            if not g: continue
            em, en = np.array([x['err_model'] for x in g]), np.array([x['err_naive'] for x in g])
            sb[f'{root}_{h}'] = dict(n=len(g), mse_model=float(np.mean(em ** 2)), mse_naive=float(np.mean(en ** 2)), inside_band=float(np.mean([x['inside_band'] for x in g])))
    nq = sb.get('NQ_21'); drop = bool(nq and nq['n'] >= DROP_AFTER and nq['mse_model'] >= nq['mse_naive'])
    return sb, drop


def attest(status, detail):
    sql = ("INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES (CURRENT_DATE, 'edge_machine_outlook', $1, $2::jsonb) "
           "ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail")
    js = ("import { query } from '%s/server/db.js'; await query(%s, [process.argv[1], process.argv[2]]); process.exit(0);" % (REPO, json.dumps(sql)))
    r = subprocess.run(['node', '--input-type=module', '-e', js, status, json.dumps(detail)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: print('attestation write failed:', r.stderr[-300:])


def render(cur, sb, drop):
    L = [f"RANGE OUTLOOK (edge machine 2c), frozen {cur['made']} from sessions to {cur['forecasts'][0]['as_of']}. Size only, never direction; gates nothing."]
    for fc in cur['forecasts']:
        for h, H in fc['horizons'].items():
            m = '1 month' if h == '21' else '3 months'
            L.append(f"  {fc['root']} next {m}: average day ~{H['range_pts']:.0f} pts (80% band {H['band_pts'][0]:.0f}-{H['band_pts'][1]:.0f}), {H['word']} vs the last year, "
                     f"{H['vs_last20']:+.0%} vs the last 20 sessions ({H['last20_pts']:.0f}); simple rule {H['naive_pts']:.0f}; model {H['model']}")
    try:   # row 685's scale curve, read from its result (hr-019: no hand-typed rates)
        sc = json.load(open(os.path.join(REPO, 'scratch', 'edge_machine', 'range_level_race', 'result.json')))['scale_curve']; ks = sorted(sc, key=float); ps = [sc[k][0] for k in ks]
        L.append(f"  Wider days mean bigger stops, targets and daily swings; row 685: with the floor fixed, the 50K race passes {min(ps):.0%}-{max(ps):.0%} from {ks[0]}x to {ks[-1]}x today's range "
                 '(wider decides sooner, not worse). A planning read, not a reason to change seats.')
    except (OSError, ValueError, KeyError):
        L.append('  Wider days mean bigger stops, targets and daily swings (row 685 result not found).')
    if sb:
        for k, v in sb.items(): L.append(f"  graded {k}: n {v['n']}, model error {v['mse_model']:.4f} vs simple rule {v['mse_naive']:.4f}, inside band {v['inside_band']:.0%}")
    else:
        L.append('  graded: none yet (the first 1-month grade is due about 21 sessions after the first freeze)')
    if drop: L.append('  DROP RULE MET: the model has not beaten the simple rule over 12 months; read the simple rule instead.')
    return '\n'.join(L)


def run(force=False):
    os.makedirs(OUT, exist_ok=True)
    try:
        graded = grade_all(); month = et_today().strftime('%Y-%m'); fp = os.path.join(OUT, f'outlook_{month}.json')
        if force and os.path.exists(fp) and any('grade' in H for fc in json.load(open(fp))['forecasts'] for H in fc['horizons'].values()):
            sys.exit('refused: this month was already graded')
        if force or not os.path.exists(fp):
            cur = dict(month=month, made=datetime.datetime.now().astimezone().isoformat(timespec='seconds'), fit_end=str(FIT_END.date()), forecasts=[forecast(r) for r in ROOTS])
            tmp = fp + '.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, fp); print('froze', fp)
        cur = json.load(open(fp)); sb, drop = scoreboard(graded); txt = render(cur, sb, drop)
        lat = dict(month=month, text=txt, scoreboard=sb, drop_rule_met=drop, current=cur, updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
        tmp = LATEST + '.tmp'; json.dump(lat, open(tmp, 'w'), indent=1); os.replace(tmp, LATEST); print(txt)
        attest('OK', dict(month=month, graded=len(graded), drop_rule_met=drop))
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        attest('ERROR', dict(error=str(e)[:300])); raise


if __name__ == '__main__':
    run(force='--force' in sys.argv)
