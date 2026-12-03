"""Head 1 LIVE SIDECAR (log-only; never places, changes or reads orders). docs/MSM_HEAD1_FORWARD_PREREG_20261117.md section R2, learning policy docs/MSM_HEAD1_LEARNING_POLICY_V1_20261117.md.
At every RTH decision minute t (09:35-15:00 ET) it reads today's live ticks from Sierra's .scid files with the tick store's own reader (tick_store.read_day), computes the inputs with
scripts/msm/live.py (the batch functions themselves; golden replay parity exact), and logs: the live-policy forecast (RANDOM population; CUSUM population when a CUSUM event fires at t),
the frozen DEPLOY forecast at CUSUM events (for the R2 read and parity), the touch probabilities (to60 recalibrated, to15), latency and input digests.
Output: scratch/msm/live/<date>.jsonl (one line per minute, appended atomically line by line). Stop: Ctrl-C / kill; it also stops after 15:00 ET.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/msm/sidecar.py [--once HH:MM]"""
import os, sys, json, time, pickle, hashlib, argparse, datetime, array, struct, dataclasses
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import store, live as L
import tick_store as TS
import scid_reader as SR                                                  # (path added by tick_store) the canonical .scid record reader and its live TradeMerger
X = TS.X
ROOT = store.ROOT; OUTD = os.path.join(ROOT, 'scratch', 'msm', 'live'); POLICY = os.path.join(ROOT, 'scratch', 'msm', 'policy')
DTC = '/mnt/c/SierraChart-DTC/Data'; A0, A1 = 56100, 75600


def front_contracts(d):
    """Today's NQ / ES front contracts from the DATABASE's own live bars (same rule as the nightly job)."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts')); from ml_meta_labeling.db import get_connection
    c = get_connection(); cur = c.cursor(); out = {}
    cur.execute("SELECT contract FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date - interval '1 day' AND ts < %s::date + interval '1 day' GROUP BY 1 ORDER BY count(*) DESC LIMIT 1", (d, d)); r = cur.fetchone(); out['NQ'] = r[0] if r else None
    cur.execute("SELECT contract FROM price_bars_es WHERE ts >= %s::date - interval '1 day' AND ts < %s::date + interval '1 day' GROUP BY 1 ORDER BY sum(volume) DESC LIMIT 1", (d, d)); r = cur.fetchone(); out['ES'] = r[0] if r else None
    c.close(); return out


def scid_path(contract):
    """Both namings exist: the DTC install uses a 2-digit year (NQZ26.scid), the older install a 1-digit year (NQZ6.CME.scid); the DB may give either (NQZ26 / ESZ6)."""
    root, mon, yr = contract[:2], contract[2], contract[3:]
    y1, y2 = yr[-1], (yr if len(yr) == 2 else '2' + yr)
    for p in (f'{DTC}/{root}{mon}{y2}.scid', f'{DTC}/{root}{mon}{y1}.CME.scid', f'/mnt/c/SierraChart/Data/{root}{mon}{y1}.CME.scid', f'/mnt/c/SierraChart/Data/{root}{mon}{y2}.scid'):
        if os.path.exists(p): return p
    return None


class LiveTail:
    """INCREMENTAL reader of a growing .scid for trade date d (calendar days d-1 and d): the first refresh reads from the day-(d-1) seek point like tick_store.read_day; every later refresh
    reads only the records appended since (a 1-2 GB file was re-read every minute before: ~24 s). Same pieces as the batch path, never a second rule: scid_reader's record layout, seek
    and TradeMerger (the merge read_ticks uses), extract_cells' layout sniff and price scale per day, tick_store.trade_row for the stored fields. As read_day, each calendar day has its own
    merger (a sub-trade bundle never merges across ET midnight) and a day's still-unmatched first sub-trade is included as read_day's end-of-file flush would include it.
    Parity: --check-tail compares it with read_day on the same file (identical arrays)."""

    def __init__(self, path, d):
        self.path = path; dd = datetime.date.fromisoformat(d); self.days = [dd - datetime.timedelta(days=1), dd]
        # Price scale is a property of the FILE (the DTC install stores NQZ26 at 1/100). It is sampled only from days that already
        # have ticks: price_scale() returns 1.0 for an empty day, so a tail built at 18:00 froze calendar day d at 1.0 and every
        # tick after ET midnight came out at 1/100 (t5a-live 2026-12-03 00:01: low 275.75). An empty day takes the file's scale,
        # decided at its first tick if no day had ticks yet (_scale_of); two days that disagree fail loudly (full re-read path).
        self.scale = {}
        for day in self.days:
            lay = X._sniff_layout(path, day)
            if lay not in ('std', 'empty'): raise ValueError(f'{path} {day}: layout {lay} (the tail handles the standard tick layout only)')
            if lay == 'std': self.scale[day] = X.price_scale(path, day, 'std')
        if len(set(self.scale.values())) > 1: raise ValueError(f'{path}: price scale differs between days {self.scale}')
        self.file_scale = next(iter(self.scale.values()), None)
        with open(path, 'rb') as f:
            self.hs = struct.unpack('<I', f.read(56)[4:8])[0]; n = (f.seek(0, 2) - self.hs) // SR.RECORD_SIZE
            self.idx = SR._seek_index_for_date(f, self.hs, n, self.days[0])
        self.cur = self.days[0]; self.merger = SR.TradeMerger(); self.past_end = False
        self.cols = {day: (array.array('q'), array.array('d'), array.array('i'), array.array('b'), array.array('h')) for day in self.days}

    def _scale_of(self, day):
        if day not in self.scale:
            if self.file_scale is None:                                    # no day had ticks at construction: sample the file now that this day has one
                lay = X._sniff_layout(self.path, day)
                if lay != 'std': raise ValueError(f'{self.path} {day}: layout {lay} at its first tick')
                self.file_scale = X.price_scale(self.path, day, 'std')
            self.scale[day] = self.file_scale
        return self.scale[day]

    def _add(self, day, t):
        sc = self._scale_of(day)
        t = dataclasses.replace(t, price=t.price * sc) if sc != 1.0 else t
        for col, v in zip(self.cols[day], TS.trade_row(t)): col.append(v)

    def refresh(self):
        if self.past_end: return
        with open(self.path, 'rb') as f:
            n = (f.seek(0, 2) - self.hs) // SR.RECORD_SIZE; f.seek(self.hs + self.idx * SR.RECORD_SIZE)
            while self.idx < n:
                k = min(200_000, n - self.idx); chunk = f.read(k * SR.RECORD_SIZE); k = len(chunk) // SR.RECORD_SIZE
                if k == 0: break
                for rec in SR.RECORD_STRUCT.iter_unpack(chunk[:k * SR.RECORD_SIZE]):
                    self.idx += 1
                    dt = SR.SCID_EPOCH + datetime.timedelta(microseconds=rec[0]); day = SR._to_et(dt).date()
                    if day < self.days[0]: continue
                    if day > self.days[1]: self.past_end = True; break
                    if day != self.cur:                                   # ET midnight: close day d-1 exactly as read_day's end-of-day flush does, then a fresh merger
                        last = self.merger.flush()
                        if last is not None: self._add(self.cur, last)
                        self._check(); self.cur = day; self.merger = SR.TradeMerger()
                    for t in self.merger.feed(dt, *rec[1:]): self._add(day, t)
                if self.past_end: break
        self._check()

    def _check(self):
        if self.merger.unknown_open_count: raise ValueError(f'{self.path}: {self.merger.unknown_open_count} records with a non-tick Open (read_ticks raises on these too)')

    def arrays(self, day):
        """(ts_us, price, size, side, nsub) numpy arrays of calendar day `day` so far, plus the pending first sub-trade if the day is still open (read_day's end-of-file flush)."""
        cols = [np.array(c) for c in self.cols[day]]
        pend = self.merger.pending_unbundled if day == self.cur else None
        if pend is not None:
            t = dataclasses.replace(pend, price=pend.price * self._scale_of(day)); cols = [np.append(c, np.array([v], dtype=c.dtype)) for c, v in zip(cols, TS.trade_row(t))]
        return cols


TAILS = {}


def _frame(parts, d):
    s = pd.concat(parts, ignore_index=True); a = store.session_open_utc_us(d); return s[(s.ts_us >= a) & (s.ts_us < store.session_close_utc_us(d))].reset_index(drop=True)


def live_session(d, contract):
    """The session of trade date d (previous 18:00 to now) from the live .scid, shaped like store.load_session: the incremental LiveTail; the full read_day re-read only if the tail fails (logged)."""
    p = scid_path(contract)
    if p is None: return None
    names = ('ts_us', 'price', 'size', 'side', 'nsub'); parts = None
    try:
        if p not in TAILS: TAILS[p] = LiveTail(p, d)
        tl = TAILS[p]; tl.refresh(); parts = [pd.DataFrame(dict(zip(names, tl.arrays(day)))) for day in tl.days]
    except Exception as e:
        print('tail failed, full re-read:', repr(e)[:200], flush=True); TAILS.pop(p, None)
    if parts is None:
        prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat(); parts = []
        for day in (prev, d):
            ts, px, sz, sd, ns, meta = TS.read_day(p, datetime.date.fromisoformat(day))
            parts.append(pd.DataFrame({'ts_us': np.frombuffer(ts, dtype=np.int64), 'price': np.frombuffer(px), 'size': np.frombuffer(sz, dtype=np.int32), 'side': np.frombuffer(sd, dtype=np.int8), 'nsub': np.frombuffer(ns, dtype=np.int16)}))
    s = _frame(parts, d); a = store.session_open_utc_us(d)
    s['sec'] = (s.ts_us - a) / 1e6
    code = contract[:3] + contract[-1]                                   # the tick store's code format (NQZ26 -> NQZ6): the same-contract checks compare with history in this format
    s.attrs.update(evening_missing=False, evening_other_contract=False, date=d, code=code); return s


def load_state(pop):
    st = json.load(open(os.path.join(POLICY, f'live_state_{pop}.json')))
    obj = pickle.load(open(st['model_file'], 'rb')); models = obj['models'] if isinstance(obj, dict) else obj
    return st, models[0]


def logit(p): p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))


def _rss_mb():
    try:
        with open('/proc/self/status') as f:
            for line in f:
                if line.startswith('VmRSS:'): return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        return None


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--once'); ap.add_argument('--check-tail', action='store_true'); ap.add_argument('--date'); A = ap.parse_args()
    d = A.date or datetime.datetime.now(store.ET).date().isoformat(); os.makedirs(OUTD, exist_ok=True); out = os.path.join(OUTD, f'{d}.once.jsonl' if A.once else f'{d}.jsonl')     # a --once test never appends to the day's live log
    if A.check_tail:                       # parity of the incremental tail with the batch reader on the same growing file: first read, then an incremental refresh after 60 s
        fr = front_contracts(d)
        for sym in ('NQ', 'ES'):
            p = scid_path(fr[sym]); tl = LiveTail(p, d)
            for rnd in (1, 2):
                if rnd == 2: time.sleep(60)
                t0 = time.time(); tl.refresh(); dt_tail = time.time() - t0
                for day in tl.days:
                    tail = [np.array(c) for c in tl.cols[day]]                 # completed trades only (the batch read happens later on a longer file, so compare the prefix)
                    t0 = time.time(); b = TS.read_day(p, day); dt_b = time.time() - t0
                    bat = [np.frombuffer(b[0], dtype=np.int64), np.frombuffer(b[1]), np.frombuffer(b[2], dtype=np.int32), np.frombuffer(b[3], dtype=np.int8), np.frombuffer(b[4], dtype=np.int16)]
                    n = len(tail[0]); same = all(np.array_equal(x, y[:n]) for x, y in zip(tail, bat))
                    print(f'{sym} round {rnd} {day}: tail {n} trades ({dt_tail:.2f} s), batch {len(bat[0])} ({dt_b:.1f} s); prefix identical: {same}', flush=True)
                    if not same: sys.exit(1)
        sys.exit(0)
    st_r, m_r = load_state('RANDOM'); st_c, m_c = load_state('CUSUM')
    if st_r['next_date'] != d or st_c['next_date'] != d: print('WARNING: the live state is for', st_r['next_date'], 'not', d, '(nightly job missing?); scoring with it anyway, flagged in every line')
    deploy = pickle.load(open(os.path.join(ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_y60_cand.pkl'), 'rb'))
    to60 = pickle.load(open(st_c['touch_heads']['to60']['model_file'], 'rb')); to15 = pickle.load(open(st_c['touch_heads']['to15']['model_file'], 'rb')); rc = st_c['touch_heads']['to60']['recalibration']
    if not A.once:                         # 2026-11-22: save the exact state used today for parity_live_vs_batch.py (only 11-17 had one; 11-18..20 were rebuilt from the nightly logs). Non-fatal.
        try:
            snap = os.path.join(OUTD, f'state_used_{d}'); os.makedirs(snap, exist_ok=True)
            for pop, st in (('RANDOM', st_r), ('CUSUM', st_c)): json.dump(st, open(os.path.join(snap, f'live_state_{pop}.json'), 'w'), indent=1)
            mf = [st_r['model_file'], st_c['model_file'], os.path.join(ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_y60_cand.pkl'), st_c['touch_heads']['to60']['model_file'], st_c['touch_heads']['to15']['model_file']]
            with open(os.path.join(snap, 'model_sha256.txt'), 'w') as f:
                for m in mf: f.write(f"{hashlib.sha256(open(m, 'rb').read()).hexdigest()}  {os.path.relpath(m, ROOT)}\n")
        except Exception as e: print('state snapshot failed (non-fatal):', repr(e)[:200], flush=True)
    fronts = front_contracts(d); print('fronts', fronts)
    cache = {}
    def sess(sym):
        return cache.get(sym)
    day = L.Day(d, lambda _d: sess('NQ'), lambda _d: sess('ES'))
    done = set()
    while True:
        now = datetime.datetime.now(store.ET); open18 = datetime.datetime.combine(now.date() - datetime.timedelta(days=1), datetime.time(18, 0), tzinfo=store.ET)
        t = float(((now - open18).total_seconds() // 60) * 60) if not A.once else float((int(A.once[:2]) * 60 + int(A.once[3:]) + 360) * 60)
        if t > A1 and not A.once: print('after 15:00 ET: stopping'); break
        if t < A0 or t in done:
            if A.once: break
            time.sleep(5); continue
        t0 = time.time(); cache['NQ'] = live_session(d, fronts['NQ']); cache['ES'] = live_session(d, fronts['ES']) if fronts.get('ES') else None; t_read = time.time() - t0
        row, cdir = day.inputs(t); done.add(t)
        rec = dict(date=d, dec_sec=t, et=f'{int(t // 3600 - 6) % 24:02d}:{int(t % 3600 // 60):02d}', read_s=round(t_read, 2), state_date_ok=(st_r['next_date'] == d))
        if row is not None:
            for c_ in L.F2.ALL:                                          # an input the day cannot provide (e.g. the ES feed missing) is MISSING, as in research, never a crash
                if c_ not in row.columns: row[c_] = np.nan
            rec['missing_inputs'] = [c_ for c_ in L.F2.ALL if pd.isna(row[c_].iloc[0])]
        if row is None: rec['error'] = 'no inputs (no closed bar at t-60 or empty session)'
        else:
            pr = float(m_r.predict(row)[0]) + st_r['c_d']; rec.update(kind='CUSUM' if cdir else 'RANDOM', cusum_dir=cdir, price=float(row.close.iloc[0]), sigma=float(row.sigma.iloc[0]),
                live_pred_y60=pr, forecast_range_pts=float(np.exp(pr) * row.close.iloc[0]), cutoff=st_r['cutoff'], c_d=st_r['c_d'],
                input_digest=hashlib.sha256(row[sorted(c for c in row.columns if c not in ('date', 'kind'))].to_numpy(dtype=float).tobytes()).hexdigest()[:16])
            if cdir:
                pc = float(m_c.predict(row)[0]) + st_c['c_d']; p60 = float(to60.predict(row)[0]); p60r = float(1 / (1 + np.exp(-(rc['a'] + rc['b'] * logit(p60)))))
                rec.update(cusum_live_pred_y60=pc, deploy_pred_y60=float(deploy.predict(row)[0]), p_timeout60=p60r, p_timeout15=float(to15.predict(row)[0]))
        rec['latency_s'] = round(time.time() - t0, 2)
        if 'input_digest' in rec:                                   # 11-17 parity: 0/149 digests matched the batch replay; log the inputs themselves so the next parity names the columns
            rec['inputs'] = {c: (float(row[c].iloc[0]) if pd.notna(row[c].iloc[0]) else None) for c in sorted(c for c in row.columns if c not in ('date', 'kind'))}
        rec['rss_mb'] = _rss_mb()  # leak watch (11-17: one 935 MB reading vs a 724.5 MB cgroup peak; log it per minute)
        with open(out, 'a') as f: f.write(json.dumps(rec) + '\n')
        print(rec.get('et'), rec.get('kind'), round(rec.get('forecast_range_pts', float('nan')), 1), 'latency', rec['latency_s'], flush=True)
        if A.once: break
