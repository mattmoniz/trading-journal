"""Option-chain recorder (PILOT, 2026-12-15; spec docs/OPTIONS_RECORDER_SPEC_20261215.md; user ~11:00 'Do what you think is most prudent and effective').
Stores the RAW Yahoo chain (every contract of every expiry, or expiries within --max-dte) as received, one parquet per snapshot, never overwritten.
Everything derived (implied forward, own IV, greeks, dealer gamma, walls, flip, pins) is computed later FROM these files, so new measures can be back-filled.
Context (NQ / ES prices, VIX family) is joined later from our own stored bars by timestamp, not fetched here.

Run (cron, scratch/.venv_yf): scratch/.venv_yf/bin/python -I -W ignore scripts/options/chain_recorder.py <label> [--max-dte N] [--symbols ^SPX,SPY,QQQ,^NDX]
  record  : one snapshot -> scratch/options_chains/<ET date>/<label>_<SYM>.parquet + one line per symbol in scratch/options_chains/fetch_log.jsonl
  check   : today's snapshot summary (exit 1 if a scheduled full snapshot is missing or thin)
  selftest: pure parsing checks, no network"""
import json, os, re, sys, time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'options_chains'); LOG = os.path.join(OUT, 'fetch_log.jsonl')
ET = ZoneInfo('America/New_York'); SYMBOLS = ['^SPX', 'SPY', 'QQQ', '^NDX']; PAUSE_S = 1.0
FULL_LABELS = ('0900', '1000', '1100', '1200', '1300', '1400', '1500', '1615')   # full-chain snapshots (hourly since user 12-15); the check requires them
OCC = re.compile(r'^([A-Z]+?)(\d{6})([CP])(\d{8})$')


def parse_symbol(cs):
    """OCC-style contract symbol -> (option root, expiry 'YYYY-MM-DD', 'C'/'P', strike). Root keeps SPX vs SPXW, NDX vs NDXP."""
    m = OCC.match(cs or '')
    if not m: return None
    root, ymd, cp, k = m.groups()
    return root, f'20{ymd[:2]}-{ymd[2:4]}-{ymd[4:]}', cp, int(k) / 1000.0


def record(label, max_dte=None, symbols=SYMBOLS):
    import pandas as pd, yfinance as yf
    now_et = datetime.now(ET); day = now_et.strftime('%Y-%m-%d'); d_out = os.path.join(OUT, day); os.makedirs(d_out, exist_ok=True)
    if now_et.weekday() >= 5: print('weekend, nothing recorded'); return 0
    bad = 0
    for sym in symbols:
        t0 = time.time(); fails, frames = [], []
        try:
            tk = yf.Ticker(sym); exps = list(tk.options)
        except Exception as e:
            exps = []; fails.append(f'expiries: {type(e).__name__}: {str(e)[:120]}')
        if max_dte is not None:
            exps = [e for e in exps if (datetime.strptime(e, '%Y-%m-%d').date() - now_et.date()).days <= max_dte]
        und = None
        try: und = float(tk.fast_info['last_price'])
        except Exception: pass
        for e in exps:
            time.sleep(PAUSE_S)
            try:
                ch = tk.option_chain(e); fetched = datetime.now(timezone.utc)
                for typ, df in (('C', ch.calls), ('P', ch.puts)):
                    if df is None or len(df) == 0: continue
                    df = df.copy(); df['type'] = typ; df['expiry'] = e; df['fetched_utc'] = fetched; frames.append(df)
            except Exception as ex:
                fails.append(f'{e}: {type(ex).__name__}: {str(ex)[:120]}')
        rows = 0
        if frames:
            D = pd.concat(frames, ignore_index=True)
            P = D.contractSymbol.map(parse_symbol); D['root'] = P.map(lambda p: p[0] if p else None)
            D['underlying'] = sym; D['underlying_last_yahoo'] = und; D['snapshot_label'] = label; D['snapshot_et'] = now_et.strftime('%Y-%m-%d %H:%M:%S')
            D['lastTradeDate'] = pd.to_datetime(D.lastTradeDate, utc=True, errors='coerce')
            path = os.path.join(d_out, f'{label}_{sym.lstrip("^")}.parquet')
            if os.path.exists(path): path = path.replace('.parquet', f'_{now_et.strftime("%H%M%S")}.parquet')   # never overwrite (append-only)
            D.to_parquet(path, index=False); rows = len(D)
        oi_cov = float(D.openInterest.notna().mean()) if frames else 0.0
        rec = dict(day=day, label=label, sym=sym, snapshot_et=now_et.strftime('%H:%M:%S'), max_dte=max_dte, expiries=len(exps), rows=rows, oi_coverage=round(oi_cov, 3),
                   failures=len(fails), fail_detail=fails[:5], seconds=round(time.time() - t0, 1))
        with open(LOG, 'a') as f: f.write(json.dumps(rec) + '\n')
        print(json.dumps(rec)); bad += int(rows == 0 or len(fails) > max(2, len(exps) // 5))
    return 1 if bad else 0


def check(day=None):
    day = day or datetime.now(ET).strftime('%Y-%m-%d'); recs = []
    if os.path.exists(LOG):
        for l in open(LOG):
            r = json.loads(l)
            if r['day'] == day: recs.append(r)
    now = datetime.now(ET); due = [l for l in FULL_LABELS if now.strftime('%H%M') >= l] if now.weekday() < 5 else []
    missing = [(l, s) for l in due for s in SYMBOLS if not any(r['label'] == l and r['sym'] == s and r['rows'] > 0 for r in recs)]
    summary = dict(day=day, snapshots=len({r['label'] for r in recs}), rows=sum(r['rows'] for r in recs), failures=sum(r['failures'] for r in recs), missing_full=missing)
    print(json.dumps(summary)); return 1 if missing else 0


def selftest():
    assert parse_symbol('SPXW261215C07265000') == ('SPXW', '2026-12-15', 'C', 7265.0)
    assert parse_symbol('QQQ261231C00730000') == ('QQQ', '2026-12-31', 'C', 730.0)
    assert parse_symbol('NDXP261215P27440000') == ('NDXP', '2026-12-15', 'P', 27440.0)
    assert parse_symbol('garbage') is None
    print('selftest ok')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    if a[0] == 'selftest': selftest(); sys.exit(0)
    if a[0] == 'check': sys.exit(check(a[1] if len(a) > 1 else None))
    md = int(a[a.index('--max-dte') + 1]) if '--max-dte' in a else None
    syms = a[a.index('--symbols') + 1].split(',') if '--symbols' in a else SYMBOLS
    sys.exit(record(a[0], md, syms))
