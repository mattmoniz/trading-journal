#!/usr/bin/env python3
"""Register row 670 follow-up: FORWARD paper log of the thin-book hour-range forecast (no orders). Prereg docs/BOOK_THICKNESS_NEXT_HOUR_RANGE_EXPLORE_20261217.md (Forward section).
Two FROZEN models fitted once on the explore rows (2026-07-23..2026-12-16): BASE = prior-hour range, last-15-min range and volume, ADR20, clock norm, clock intercepts;
DEPTH = BASE + the book-thickness z (b40 + a40, 15 minutes before the clock, vs the same clock's 20-session norm). Each new session's hours get both forecasts.
  freeze  fit both on the explore table once -> frozen.json (refuses if it exists)
  log     nightly: sessions after 2026-12-16 -> hours.parquet; BLIND counts -> public/forward_shadow_counts.json key bookThicknessRangePaper
  read    the ONE read at 60 forward sessions or 2027-06-30: DEPTH's squared error below BASE's, day-blocked bootstrap one-sided p <= 0.05 (logs a FORWARD look first)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_thickness_range_forward.py <stage>"""
import datetime, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import book_thickness_range as K  # noqa: E402  (the same readings, hr-022)
OUT = os.path.join(K.ROOT, 'scratch', 'edge_plan', 'book_thickness_range_forward'); FROZEN = os.path.join(OUT, 'frozen.json'); COUNTS = os.path.join(K.ROOT, 'public', 'forward_shadow_counts.json')
KEY, FWD_FROM, READ_N, READ_BY = 'bookThicknessRangePaper', '2026-12-17', 60, '2027-06-30'
BASE = ['lprv', 'ladr', 'norm', 'l15', 'lv15']; DEPTH = ['z40'] + BASE


def with_recent(X, B):
    r15 = {}
    for td, g in B.groupby('trade_date'):
        for c in K.CLOCKS:
            w = g[(g.et >= c - 15) & (g.et <= c - 1)]
            if len(w) >= 12: r15[(td, c)] = float(w.high.max() - w.low.min())
    X = X.copy(); X['l15'] = [np.log(max(r15.get((d, c), np.nan), 0.25)) for d, c in zip(X.trade_date, X.clock)]; X['lv15'] = np.log(X.v15.clip(lower=1))
    return X.dropna(subset=['l15']).reset_index(drop=True)


def A(X, cols):
    return np.column_stack([X[c].to_numpy(float) for c in cols] + [(X.clock == c).astype(float).to_numpy() for c in K.CLOCKS])


def table(hi):
    K.HI = hi; X, _ = K.table(); return with_recent(X, K.bars())


def freeze():
    os.makedirs(OUT, exist_ok=True); assert not os.path.exists(FROZEN), 'refused: already frozen'
    X = table('2026-12-16'); out = {}
    for nm, cols in (('base', BASE), ('depth', DEPTH)):
        b, *_ = np.linalg.lstsq(A(X, cols), X.y.to_numpy(), rcond=None); out[nm] = dict(cols=cols, coef=[float(v) for v in b])
    out.update(fit_rows=int(len(X)), fit_sessions=int(X.trade_date.nunique()), through='2026-12-16', at=datetime.datetime.now().isoformat(timespec='seconds'))
    json.dump(out, open(FROZEN, 'w'), indent=1); print('frozen', out['fit_rows'], 'rows; depth coef on z40', round(out['depth']['coef'][0], 4))


def predict(X, fz):
    return {nm: A(X, fz[nm]['cols']) @ np.array(fz[nm]['coef']) for nm in ('base', 'depth')}


def log():
    fz = json.load(open(FROZEN)); X = table(datetime.date.today().isoformat()); X = X[X.trade_date >= pd.Timestamp(FWD_FROM)].reset_index(drop=True)
    if len(X):
        P = predict(X, fz); X['pred_base'], X['pred_depth'] = P['base'], P['depth']; X.to_parquet(os.path.join(OUT, 'hours.parquet'))
    n = int(X.trade_date.nunique()) if len(X) else 0; due = (n >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not os.path.exists(os.path.join(OUT, 'read.json'))
    blk = dict(row=670, since=FWD_FROM, sessions=n, hours=int(len(X)), target=READ_N, read_by=READ_BY, ready_for_read=bool(due), last_session=str(X.trade_date.max().date()) if len(X) else None,
               updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    try: cur = json.load(open(COUNTS))
    except (OSError, ValueError): cur = {}
    cur[KEY] = blk; tmp = f'{COUNTS}.btr.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, COUNTS); print('counts', json.dumps(blk))


def read():
    rp = os.path.join(OUT, 'read.json'); assert not os.path.exists(rp), 'refused: read done'
    X = pd.read_parquet(os.path.join(OUT, 'hours.parquet')); n = X.trade_date.nunique()
    if n < READ_N and datetime.date.today().isoformat() < READ_BY: sys.exit(f'refused: {n} sessions; read at {READ_N} or {READ_BY}')
    lk = dict(family=K.FAMILY, dataWindow=f'NQ forward {FWD_FROM}..{X.trade_date.max().date()}', kind='FORWARD', tests=1, label='row 670 forward read: frozen depth hour-range model vs frozen base',
              script='scripts/edge_plan/book_thickness_range_forward.py', prereg=K.PREREG, claimSlug=K.CLAIM, ref=K.FAMILY + '_fwd_read', notes={'sessions': int(n)})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=K.ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    d = (X.y - X.pred_base) ** 2 - (X.y - X.pred_depth) ** 2; days = X.trade_date.unique(); per = d.groupby(X.trade_date).sum()
    rng = np.random.default_rng(670); bb = np.array([per.sample(len(per), replace=True, random_state=int(rng.integers(1e9))).sum() for _ in range(2000)])
    out = dict(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], sessions=int(n), mse_base=float(((X.y - X.pred_base) ** 2).mean()), mse_depth=float(((X.y - X.pred_depth) ** 2).mean()),
               p_one=float((bb <= 0).mean())); out['verdict'] = 'HELD FORWARD' if out['mse_depth'] < out['mse_base'] and out['p_one'] <= 0.05 else 'NOT CONFIRMED FORWARD'
    json.dump(out, open(rp, 'w'), indent=1); print(json.dumps(out))


if __name__ == '__main__':
    a = sys.argv[1:]; st = dict(freeze=freeze, log=log, read=read)
    if len(a) == 1 and a[0] in st: st[a[0]]()
    else: print(__doc__)
