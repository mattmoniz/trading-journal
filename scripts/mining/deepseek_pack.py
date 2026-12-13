"""DeepSeek pattern review data pack (2026-12-13, the user: "have deep seek look at our price data in trading setups and cross-reference it against the
statistics that we're sort of looking for and see if it notices any patterns, especially more recently ... new edges ... seasonal edges or any other
perspective ... especially in ES or NQ"). Claude pulls the data (hr-030); DeepSeek reads compact CSV / JSON files and proposes candidates; Claude audits.
Anything it proposes is MINED on data it has seen: a hypothesis for the candidate registry, judged on forward days (co-024), never a finding.

Left out, by rule: the sealed window 2025-05-17..2026-06-14 (the Days loader drops it, asserted); pre-2016 vault data (needs the user's go); every
SIM_FORWARD_TEST / blind Sim1 stream's results (STRONG_OPEN, BREAK_RUN, GRIND_UP, OOB_ORB, VOL_CONTROL_CLOSE: never P&L); BACKFILL rows (hr-006);
cluster siblings (hr-007); the 2026-07-09..09-16 16:00-18:00 flood rows (cv-051).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/deepseek_pack.py"""
import os, sys, json, subprocess, re
import numpy as np, pandas as pd
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'statbook')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import days as DY  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan'))
import oob_orb_live as OL  # noqa: E402

OUT = os.path.join(REPO, 'scratch', 'deepseek_pack_20261213')
LO, HI = pd.Timestamp('2016-01-01'), pd.Timestamp('2026-12-11'); SEALED = DY.SEALED
BLIND = ('STRONG_OPEN_', 'BREAK_RUN_', 'GRIND_UP_', 'OOB_ORB_', 'VOL_CONTROL_CLOSE_')
FAMILY = 'deepseek_pattern_review_20261213'


def log_look():
    lk = dict(family=FAMILY, dataWindow=f'{LO.date()}..2025-05-16 + 2026-06-15..{HI.date()} NQ+ES RTH day table + non-blind real setup results from 2026-06-15',
              kind='EXPLORE', tests=0, script='scripts/mining/deepseek_pack.py', claimSlug=FAMILY, ref='DeepSeek pattern review (user request 2026-12-13)',
              label="DeepSeek pattern review pack (the user: 'see if it notices any patterns ... new edges ... seasonal edges ... especially ES or NQ'); mining only, proposals go to the candidate registry and are judged on forward days",
              notes=json.dumps({'excluded': 'sealed window, pre-2016 vault, blind Sim1 streams, BACKFILL, cluster siblings, cv-051 flood rows'}))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def db():
    return OL.db_connect()                                             # the shared connection helper (scripts/edge_plan/oob_orb_live.py)


def day_table(root, events):
    D = DY.load(root); s = D.s.copy(); C, H, L = D.C, D.H, D.L; T = C.shape[1]
    dates = pd.DatetimeIndex(s.trade_date)
    keep = (dates >= LO) & (dates <= HI) & ~((dates >= SEALED[0]) & (dates <= SEALED[1])) & s.adr20.notna().to_numpy()
    assert not ((dates[keep] >= SEALED[0]) & (dates[keep] <= SEALED[1])).any()
    a = s.adr20.to_numpy(); o = s.o.to_numpy()
    f = pd.DataFrame({'date': dates.date, 'dow': dates.dayofweek, 'month': dates.month, 'dom': dates.day, 'adr20_pts': a.round(2)})
    for k in ('o', 'h', 'l', 'c', 'pd_h', 'pd_l', 'pd_c', 'on_h', 'on_l', 'ib_h', 'ib_l'):
        f[k] = s[k].to_numpy()
    if 'vix_t' in s:
        f['vix_pctile'] = s['vix_t'].to_numpy()
    with np.errstate(all='ignore'):
        f['gap_adr'] = (o - s.pd_c.to_numpy()) / a
        f['rth_range_adr'] = (s.h - s.l).to_numpy() / a
        f['on_range_adr'] = (s.on_h - s.on_l).to_numpy() / a
        f['ib_width_adr'] = (s.ib_h - s.ib_l).to_numpy() / a
        f['open_in_pd_range'] = (o - s.pd_l.to_numpy()) / (s.pd_h - s.pd_l).to_numpy()
        f['open_in_on_range'] = (o - s.on_l.to_numpy()) / (s.on_h - s.on_l).to_numpy()
        f['close_in_day_range'] = (s.c - s.l).to_numpy() / (s.h - s.l).to_numpy()
        f['open_to_close_adr'] = (s.c.to_numpy() - o) / a
        f['minute_of_high'] = H.argmax(axis=1); f['minute_of_low'] = L.argmin(axis=1)
        prev = np.column_stack([o, C[:, 29:T - 1:30]])                  # half-hour returns: 09:30-10:00 ... 15:30-16:00
        ends = C[:, 29::30]
        for i in range(ends.shape[1]):
            f[f'hh{i:02d}_adr'] = (ends[:, i] - prev[:, i]) / a
    for col in [c for c in f.columns if c.endswith('_adr') or c.startswith('open_in') or c == 'close_in_day_range']:
        f[col] = f[col].round(4)
    f = f[keep].reset_index(drop=True)
    for et in sorted(events.event_type.unique()):
        f[f'ev_{et.lower()}'] = f.date.isin(set(events.event_date[events.event_type == et])).astype(int)
    d = pd.to_datetime(f.date); third_fri = (d.dt.dayofweek == 4) & (d.dt.day >= 15) & (d.dt.day <= 21)
    f['opex_day'] = third_fri.astype(int)
    return f


def setup_results(conn):
    blind = ' AND '.join(f"setup_type NOT LIKE '{p.replace('_', chr(92) + '_')}%'" for p in BLIND)
    q = f"""SELECT setup_type, is_rth, trade_date, EXTRACT(HOUR FROM fired_at)::int AS hour, origin_status,
                   ROUND(actual_pnl::numeric, 2) AS pnl, resolution
            FROM active_setups
            WHERE origin_status IN ('ACTIVE','SHADOW') AND resolution IN ('TARGET_HIT','STOP_HIT','TIME_EXPIRED')
              AND actual_pnl IS NOT NULL AND resolved_at IS NOT NULL AND is_cluster_primary IS NOT FALSE
              AND trade_date >= '2026-06-15' AND trade_date <= '{HI.date()}' AND {blind}
              AND NOT (trade_date BETWEEN '2026-07-09' AND '2026-09-16' AND EXTRACT(HOUR FROM fired_at) BETWEEN 16 AND 17)
            ORDER BY trade_date, setup_type"""
    return pd.read_sql(q, conn)


def main():
    os.makedirs(OUT, exist_ok=True)
    look = log_look(); print('look', look)
    conn = db()
    ev = pd.read_sql("SELECT event_date, event_type FROM event_calendar WHERE event_date >= '2016-01-01'", conn)
    # event_calendar starts 2023; 2016-2022 come from the official Fed/BLS file kept OUT of the DB on purpose
    # (commit 97b5c57a: the live blackout gate reads every timed row there). FOMC_UNSCHED is left out.
    hist = pd.read_csv(os.path.join(REPO, 'scripts', 'stat_model', 'data', 'event_calendar_2016_2022.csv'))
    hist = hist[hist.event_type.isin(['CPI', 'NFP', 'FOMC_DECISION'])][['event_date', 'event_type']]
    ev = pd.concat([hist, ev]).assign(event_date=lambda x: pd.to_datetime(x.event_date).dt.date).drop_duplicates()
    assert ev[pd.to_datetime(ev.event_date).dt.year.between(2016, 2025) & (ev.event_type == 'CPI')].shape[0] >= 115, 'CPI coverage'
    ev.to_csv(f'{OUT}/event_calendar.csv', index=False)
    for root in ('NQ', 'ES'):
        t = day_table(root, ev); t.to_csv(f'{OUT}/daily_{root}.csv', index=False); print(root, len(t), 'days', t.date.min(), t.date.max())
    S = setup_results(conn); S.to_csv(f'{OUT}/setup_trades_real_nonblind.csv', index=False)
    print('setup trades', len(S), S.setup_type.nunique(), 'types', S.trade_date.min(), S.trade_date.max())
    sb = json.load(open(os.path.join(REPO, 'scratch', 'statbook', 'statbook_slim.json')))
    json.dump({r: sb['roots'][r] for r in ('NQ', 'ES')} | {'groups': sb['groups']}, open(f'{OUT}/statbook_lines.json', 'w'), default=float)
    reg = [l for l in open(os.path.join(REPO, 'docs', 'IMPROVEMENT_REGISTER_20261104.md')) if re.match(r'^\| \d+ \|', l)]
    rows = []
    for l in reg:
        c = [x.strip() for x in l.split('|')]
        if len(c) > 3 and c[1].isdigit() and int(c[1]) >= 200:
            rows.append(f"row {c[1]}: {c[2][:170]} || RESULT: {c[-2][:170]}")
    open(f'{OUT}/already_tested.txt', 'w').write('\n'.join(rows) + '\n')
    json.dump(dict(look=look, built=pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'), files=sorted(os.listdir(OUT))), open(f'{OUT}/manifest.json', 'w'), indent=1)
    print('register rows listed', len(rows)); print(sorted(os.listdir(OUT)))


if __name__ == '__main__':
    main()
