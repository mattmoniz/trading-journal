"""Row 249 live: probability that the next 120 minutes break the session part's high / low so far (frozen model B, display only).

Prereg docs/T5A_BREAK_OR_INSIDE_PREREG_20261202.md sections 3 / 4 / 10. Same definitions as the research script
scripts/stat_model/next_tests/t5a_break_inside.py (part of the event BAR; H / L / R from the part's bars with start <= bar_ts; distances
floored at one tick; ET-hour dummies of the decision; pred_model = the T5A log forecast). Never an order, never a gate.

Fail-closed reasons (p = None): no frozen model, calendar unavailable, outside RTH / Globex, under 2 h left in the part (SCHEDULED end from
server/services/marketCalendar.js via session_close_info.mjs), the part's bars start late (a roll evening), hour not in the model.
"""
import json
import math
import os
import subprocess

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FROZEN = os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 'forward', 'break_inside_frozen.json')
RESULT = os.path.join(ROOT, 'scratch', 'stat_model', 'next_tests', 't5a_break_inside.json')   # look 787 (hr-019: stats shown come from here)
LOG = os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 'live', 'NQ_t5a_break_log.jsonl')
TICK = 0.25
WIN_MIN = 120
GLOBEX_END_SMIN = 930            # 09:30 ET in minutes since the 18:00 ET session open
PART_START_TOL_MIN = 5           # the part's first bar must start within 5 minutes of the part start (18:00 / 09:30)
ET = 'America/New_York'


def part_of_min(etmin):
    if 570 <= etmin < 960:
        return 'RTH'
    if etmin >= 1080 or etmin < 570:
        return 'GLOBEX'
    return None


def session_close_info(d):
    r = subprocess.run(['node', os.path.join(HERE, 'session_close_info.mjs'), d], capture_output=True, text=True, cwd=ROOT, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return json.loads(r.stdout.strip().splitlines()[-1])


class BreakScorer:
    def __init__(self, d, frozen_path=FROZEN):
        self.d, self.reason, self.m, self.cal = d, None, None, None
        try:
            with open(frozen_path) as f:
                self.m = json.load(f)
        except Exception as e:
            self.reason = f'no frozen model ({e.__class__.__name__})'
            return
        try:
            self.cal = session_close_info(d)
        except Exception as e:
            self.reason = f'calendar unavailable ({e})'
            return
        try:
            with open(RESULT) as f:
                self.dir = json.load(f)['NQ']['direction_descriptive']
        except Exception:
            self.dir = {}
        cme = self.cal.get('cmeCloseEtMin')
        self.rth_end_smin = None if cme is None else (min(960, cme) - 1080) % 1440

    def _p(self, k, x):
        mm = self.m['models'][k]
        z = (np.array([x[c] for c in mm['cols']], float) - np.array(mm['mean'])) / np.array(mm['scale'])
        return float(1.0 / (1.0 + math.exp(-(mm['intercept'] + float(np.dot(mm['coef'], z))))))

    def score(self, bar_ts, decision_ts, close, adr20, forecast_log, st_today):
        """Never raises: a failure here must not take down the 2h forecast it rides on."""
        try:
            return self._score(bar_ts, decision_ts, close, adr20, forecast_log, st_today)
        except Exception as e:
            return dict(p=None, reason=f'break error: {e.__class__.__name__}: {str(e)[:120]}')

    def _score(self, bar_ts, decision_ts, close, adr20, forecast_log, st_today):
        """st_today: today's 1-minute bars (start-stamped, tz-aware index, high / low columns)."""
        if self.reason:
            return dict(p=None, reason=self.reason)
        if forecast_log is None or not np.isfinite(forecast_log):
            return dict(p=None, reason='no 2h forecast')
        b_et = pd.Timestamp(bar_ts).tz_convert(ET)
        part = part_of_min(b_et.hour * 60 + b_et.minute)
        if part is None:
            return dict(p=None, reason='outside RTH / Globex')
        d_et = pd.Timestamp(decision_ts).tz_convert(ET)
        smin = (d_et.hour * 60 + d_et.minute - 1080) % 1440
        end = GLOBEX_END_SMIN if part == 'GLOBEX' else self.rth_end_smin
        if end is None:
            return dict(p=None, part=part, reason='no RTH session today')
        if smin + WIN_MIN > end:
            return dict(p=None, part=part, reason='under 2 h left in this part')
        idx = st_today.index.tz_convert(ET)
        em = np.asarray(idx.hour * 60 + idx.minute)
        in_part = np.array([part_of_min(int(v)) == part for v in em]) & np.asarray(st_today.index <= pd.Timestamp(bar_ts))
        bars = st_today[in_part]
        if not len(bars):
            return dict(p=None, part=part, reason='no bars in this part yet')
        first = bars.index.min().tz_convert(ET)
        start_min = 1080 if part == 'GLOBEX' else 570
        if ((first.hour * 60 + first.minute - start_min) % 1440) > PART_START_TOL_MIN:
            return dict(p=None, part=part, reason='part bars incomplete (late first bar)')
        H, L = float(bars.high.max()), float(bars.low.min())
        if not all(np.isfinite(v) for v in (H, L, close, adr20)) or adr20 <= 0:
            return dict(p=None, part=part, reason='non-finite input')      # a NaN would reach the phone file as bare NaN (J195)
        R = H - L
        dH, dL = max(H - close, TICK), max(close - L, TICK)
        hr = d_et.hour
        if hr != 0 and hr not in self.m['hour_levels']:
            return dict(p=None, part=part, reason=f'hour {hr} not in the model')
        x = dict(ldH=math.log(dH / adr20), ldL=math.log(dL / adr20), rth=float(part == 'RTH'), lR=math.log(max(R, TICK) / adr20),
                 pred_model=float(forecast_log))
        for h in self.m['hour_levels']:
            x[f'h_{h}'] = float(hr == h)
        pB, pA = self._p('B', x), self._p('A', x)
        if not (math.isfinite(pB) and math.isfinite(pA)):
            return dict(p=None, part=part, reason='non-finite probability')
        return dict(p=pB, pA=pA, part=part, base=self.m['base_rate'][part], high=H, low=L,
                    to_high=round(dH, 2), to_low=round(dL, 2), nearer='HIGH' if dH < dL else 'LOW',
                    nearer_first=(self.dir.get(part) or {}).get('nearer_edge_first'), both_share=(self.dir.get(part) or {}).get('both_share'),
                    reason=None)


class BreakLog:
    """Append-only forward log (prereg section 10), one JSON line per T5A point with a probability; key = decision_ts (restart-safe)."""
    def __init__(self, path=LOG):
        self.path, self.seen = path, set()
        if os.path.exists(path):
            with open(path) as f:
                for line in f:
                    try:
                        self.seen.add(json.loads(line)['decision_ts'])
                    except Exception:
                        continue

    def append(self, trade_date, events, fit_through):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        now = pd.Timestamp.now(tz=ET).isoformat(timespec='seconds')
        lead = ''
        if os.path.exists(self.path) and os.path.getsize(self.path) > 0:
            with open(self.path, 'rb') as fb:
                fb.seek(-1, os.SEEK_END)
                if fb.read(1) != b'\n':
                    lead = '\n'                        # a crash left a partial last line: never glue the next record onto it (J195)
        with open(self.path, 'a') as f:
            f.write(lead)
            for ev in events:
                b = ev.get('break') or {}
                pv = b.get('p')
                if not (isinstance(pv, (int, float)) and math.isfinite(pv)) or ev['decision_ts'] in self.seen:
                    continue
                f.write(json.dumps(dict(decision_ts=ev['decision_ts'], trade_date=trade_date, logged_at=now, part=b['part'], p=b['p'],
                                        pA=b['pA'], forecast_log=ev.get('forecast_log'), high=b['high'], low=b['low'],
                                        to_high=b['to_high'], to_low=b['to_low'], fit_through=fit_through)) + '\n')
                self.seen.add(ev['decision_ts'])
