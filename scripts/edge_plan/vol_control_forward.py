"""Register row 400: the vol-control close rule, a FORWARD PAPER WATCH LOG (no orders) on NQ, ES and RTY (the user 2026-12-08: "I want to wire some of these in to watch
them" / "Why not build all three?"). The rule is frozen as in looks 1086 / 1087: pending forced cut S = mean ES X over the 3 prior sessions (X = 1 - sd20 before / sd20 incl.
the day, ES closes); SHORT 15:50-15:59 when S > the prior 250 sessions' 80th percentile, LONG when S < the 20th, else flat. One side a day, the same for all three markets
(NQ is the tested one; ES and RTY are watched before their own history check). Paper dollars: one micro (MNQ 2, MES 5, M2K 5 dollars a point), 3 dollars a trade.
  freeze  ONCE (2026-12-08): from the family's already-spent window (user go 'Do the one more look'), save PREDICTORS ONLY: ES daily closes for 2025-05-01..2026-06-30 and the NQ session list
          2025-05-01..2026-12-07 (the 250-session reference), and the held rule's SIDES for 2026-07-01..2026-12-07 (the wiring check). No outcome is saved.
  dry     rebuild 2026-07-01..2026-12-07 with the forward code and compare SIDES with the frozen ones (no outcome printed)
  log     after a close: rebuild the log from FORWARD_FROM (prints counts only; BLIND counts -> public/forward_shadow_counts.json key volControlPaper)
  read    the one read at 60 NQ trades (a FORWARD look is logged first)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_forward.py freeze|dry|log|read"""
import datetime
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_selling as VC  # noqa: E402
import vol_control_held as VH  # noqa: E402
import opening_half_hour_forward as OHF  # noqa: E402   windowed load that refuses the held-back year
MP = VC.MP
ROOT = VC.ROOT; OUT = os.path.join(VC.OUT, 'forward'); FORWARD_FROM, LIVE_FROM = '2026-12-09', '2026-07-01'
REF_ES, REF_DAYS, CHECK = (os.path.join(OUT, f) for f in ('ref_es_closes.parquet', 'ref_days.parquet', 'check_sides.parquet'))
LOG, READ = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'read.json')
USD_PT = {'NQ': 2.0, 'ES': 5.0, 'RTY': 5.0}; COST, READ_N = 3.0, 60; FAMILY = 'vol_control_20261208'


def freeze():
    os.makedirs(OUT, exist_ok=True); assert not os.path.exists(REF_DAYS), 'already frozen'
    S = VH.S; Be = pd.concat([S.load('ES', '2016-10-01', '2025-05-16', held=False), S.load('ES', *VH.HELD, held=True)], ignore_index=True); E = VH.es_daily(Be)
    Bn0 = VC.BRM.V.frame('NQ', 'calib'); Bn0 = Bn0[Bn0.ns <= VC.BRM.CUTOFF_NS]; Bn1 = S.load('NQ', *VH.HELD, held=True)
    Bn = pd.concat([Bn0, Bn1[Bn0.columns]], ignore_index=True).sort_values('ns').reset_index(drop=True)
    days, side, usd, tr, X, Y, m = VH.rule(E, Bn, '2016-10-01', VH.HELD[1])
    k = days >= '2025-05-01'   # the session list only (which days have the window), through 2026-12-07
    E[(E.trade_date >= '2025-05-01') & (E.trade_date <= '2026-06-30')].to_parquet(REF_ES)
    pd.DataFrame(dict(trade_date=days[k])).to_parquet(REF_DAYS)
    c = (days >= LIVE_FROM) & (days <= VH.HELD[1]); pd.DataFrame(dict(trade_date=days[c], side=side[c])).to_parquet(CHECK)
    print('frozen: ES closes', int(((E.trade_date >= '2025-05-01') & (E.trade_date <= '2026-06-30')).sum()), 'reference sessions', int(k.sum()), 'check sides', int(c.sum()))


def build(first, last=None, add_next=False):
    last = pd.Timestamp(last or datetime.date.today()); F = {r: OHF.load_window(r, LIVE_FROM, last) for r in ('NQ', 'ES', 'RTY')}
    E = pd.concat([pd.read_parquet(REF_ES), VH.es_daily(F['ES'])], ignore_index=True).drop_duplicates('trade_date').sort_values('trade_date')
    Wn = VC.windows(F['NQ'], MP.adr20_table(F['NQ'])); live_days = Wn.index[np.isfinite(Wn.adr.to_numpy()) & (Wn.index > pd.Timestamp(VH.HELD[1]))]   # same day rule as VH.rule
    days = pd.DatetimeIndex(sorted(set(pd.to_datetime(pd.read_parquet(REF_DAYS).trade_date)) | set(live_days)))
    if add_next:   # the next session (side known tonight; its bars come tomorrow)
        days = days.append(pd.DatetimeIndex([days[-1] + pd.offsets.BDay(1)]))
    X = VH.X_of(E).reindex(days); Sx = X.shift(1).rolling(3, min_periods=2).mean()
    qh = Sx.rolling(250, min_periods=120).quantile(0.8).shift(1); ql = Sx.rolling(250, min_periods=120).quantile(0.2).shift(1)
    side = pd.Series(np.where(Sx > qh, -1, np.where(Sx < ql, 1, 0)), index=days)
    keep = ((days >= pd.Timestamp(first)) & (days <= last)) | (add_next & (days == days[-1]))
    Z = pd.DataFrame(dict(trade_date=days[keep], side=side[keep].to_numpy(), S=Sx[keep].to_numpy(), q80=qh[keep].to_numpy(), q20=ql[keep].to_numpy()))
    for r, B in F.items():
        if B is None or not len(B):
            Z[f'{r}_pts'] = np.nan; continue
        W = VC.windows(B, MP.adr20_table(B)); raw = W.last10 * W.adr          # back to points (windows() divides by ADR20)
        Z[f'{r}_pts'] = Z.trade_date.map(raw).to_numpy(); Z[f'{r}_adr'] = Z.trade_date.map(W.adr).to_numpy()
    through = {r: (None if B is None or not len(B) else str(pd.Timestamp(B.trade_date.max()).date())) for r, B in F.items()}
    return Z, through


def dry():
    Z, through = build(LIVE_FROM, VH.HELD[1]); C = pd.read_parquet(CHECK); J = C.merge(Z[['trade_date', 'side']], on='trade_date', how='outer', suffixes=('_frozen', '_fwd'))
    eq = int((J.side_frozen == J.side_fwd).sum()); print(json.dumps(dict(bars_through=through, sessions=len(J), sides_equal=eq, long=int((Z.side == 1).sum()), short=int((Z.side == -1).sum()))))
    sys.exit(0 if eq == len(J) else 1)


def counts(Z):
    t = Z.side != 0
    return dict(sessions=int(len(Z)), long=int((Z.side == 1).sum()), short=int((Z.side == -1).sum()), flat=int((Z.side == 0).sum()),
                **{f'{r}_trades_with_bars': int((t & Z[f'{r}_pts'].notna()).sum()) for r in USD_PT})


def log():
    os.makedirs(OUT, exist_ok=True); Z, through = build(FORWARD_FROM, add_next=True); nx = Z.iloc[-1]; Z = Z.iloc[:-1]; Z.to_parquet(LOG)
    nxt = dict(session=str(nx.trade_date.date()), side={1: 'LONG', -1: 'SHORT', 0: 'flat'}[int(nx.side)], window='15:50-16:00 ET', S=round(float(nx.S), 4), q20=round(float(nx.q20), 4), q80=round(float(nx.q80), 4))
    print(json.dumps(dict(bars_through=through, next=nxt, since=FORWARD_FROM, counts=counts(Z), read_at=f'{READ_N} NQ trades', note='paper watch log, no orders; dollars hidden until the read')))
    write_counts(counts_block(Z, through))


COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')   # 2026-12-16: the count was on no surface, so the 60-trade read could pass unseen
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n', 'long', 'short', 'flat', 'es_n', 'rty_n', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_session', 'bars_through', 'updated'}   # counts only


def counts_block(Z, through):
    """Counts only (blind): no points, no dollars. n = NQ trades with bars, the number the read waits for (READ_N)."""
    c = counts(Z); done = os.path.exists(READ); n = c['NQ_trades_with_bars']
    return dict(prereg='docs/VOL_CONTROL_PREREG_20261208.md', row=400, since=FORWARD_FROM, sessions=c['sessions'], n=n, long=c['long'], short=c['short'], flat=c['flat'],
                es_n=c['ES_trades_with_bars'], rty_n=c['RTY_trades_with_bars'], target=READ_N, read_by=None, ready_for_read=bool(n >= READ_N and not done), read_done=bool(done),
                last_session=(str(Z.trade_date.max().date()) if len(Z) else None), bars_through=through.get('NQ'), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur['volControlPaper'] = block; tmp = f'{path}.vcp.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def read():
    assert not os.path.exists(READ), 'refused: the one read is done'; Z = pd.read_parquet(LOG); t = (Z.side != 0) & Z.NQ_pts.notna()
    assert t.sum() >= READ_N, f'refused: {int(t.sum())} NQ trades, the read is at {READ_N}'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ / ES / RTY 15:50-15:59', kind='FORWARD', tests=1, script='scripts/edge_plan/vol_control_forward.py',
                        prereg='docs/VOL_CONTROL_PREREG_20261208.md', claimSlug='vol_control_selling_20261208', ref='vol_control_20261208_forward_read', label='Row 400: the one forward read of the vol-control close rule (NQ primary)', notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]
    res = dict(look=json.loads(r.stdout.strip().splitlines()[-1])['id'])
    for k, u in USD_PT.items():
        m = (Z.side != 0) & Z[f'{k}_pts'].notna(); x = Z.side[m] * Z[f'{k}_pts'][m] * u - COST
        res[k] = dict(n=int(m.sum()), usd=round(float(x.mean()), 2) if m.any() else None, se=round(float(x.std(ddof=1) / np.sqrt(m.sum())), 2) if m.sum() > 1 else None)
    json.dump(res, open(READ, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'freeze': freeze, 'dry': dry, 'log': log, 'read': read}[sys.argv[1]]()
