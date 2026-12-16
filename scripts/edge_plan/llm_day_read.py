"""Paper tournament entry T10 (Claude) & T11 (Gemini): LLM day read (register row 434).
FROZEN spec: docs/LLM_DAY_READ_PREREG_20261209.md. System prompt: scripts/edge_plan/llm_day_read_prompt.md.
Stages (argv[1]): selftest | snapshot | brief <morning|midday> | read <morning|midday> [--reader claude|gemini|both] [--test] | score | verdict.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/llm_day_read.py <stage>"""
import csv
import datetime
import email.utils
import fcntl
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET_XML
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402

STORE = os.path.join(REPO, 'scratch', 'edge_plan', 'llm_day_read')
HEADLINES_DIR = os.path.join(STORE, 'headlines')
READS_PATH = os.path.join(STORE, 'reads.jsonl')
BOARD_PATH = os.path.join(STORE, 'board.json')
AGY_CWD = os.path.join(STORE, 'agy_cwd')
PROMPT_PATH = os.path.join(REPO, 'scripts', 'edge_plan', 'llm_day_read_prompt.md')
FOMC_CSV = os.path.join(HERE, 'tracking_tournament_fomc_forward.csv')

ET = ZoneInfo('America/New_York')
UTC = datetime.timezone.utc
UA = {'User-Agent': 'rss-reader/1.0'}
CLAUDE_MODEL = 'claude-opus-5-5'
GEMINI_MODEL = 'Gemini 4 Hydrogen (Medium)'
AGY_BIN = '/home/mmoniz/.local/bin/agy'
SEED = 20261209
PERMS = 20000
MAX_PER_SOURCE = 40
MAX_TOTAL_HEADLINES = 250

ANSWER_SCHEMA = {
    'type': 'object',
    'properties': {
        'direction': {'type': 'string', 'enum': ['up', 'down', 'none']},
        'confidence': {'type': 'integer'},
        'day_size': {'type': 'string', 'enum': ['smaller', 'normal', 'larger']},
        'reason': {'type': 'string'},
        'drivers': {'type': 'array', 'items': {'type': 'string'}},
    },
    'required': ['direction', 'confidence', 'day_size', 'reason', 'drivers'],
    'additionalProperties': False,
}

HEADLINE_SOURCES = [
    ('Fed Press', 'https://www.federalreserve.gov/feeds/press_all.xml'),
    ('Fed Speeches', 'https://www.federalreserve.gov/feeds/speeches.xml'),
    ('BLS', 'https://www.bls.gov/feed/bls_latest.rss'),
    ('FinancialJuice', 'https://www.financialjuice.com/feed.ashx?xy=rss'),
    ('CNBC Top', 'https://www.cnbc.com/id/100003114/device/rss/rss.html'),
    ('CNBC Economy', 'https://www.cnbc.com/id/20910258/device/rss/rss.html'),
    ('CNBC Markets', 'https://www.cnbc.com/id/15839069/device/rss/rss.html'),
    ('CNBC Finance', 'https://www.cnbc.com/id/10000664/device/rss/rss.html'),
    ('MarketWatch', 'https://feeds.content.dowjones.io/public/rss/mw_topstories'),
    ('WSJ Markets', 'https://feeds.content.dowjones.io/public/rss/RSSMarketsMain'),
    ('investingLive', 'https://investinglive.com/feed/news'),
    ('Nasdaq', 'https://www.nasdaq.com/feed/rssoutbound?category=Markets'),
    ('Seeking Alpha', 'https://seekingalpha.com/market_currents.xml'),
    ('Investing.com', 'https://www.investing.com/rss/news_25.rss'),
    ('Google News', 'https://news.google.com/rss/search?q=stock+futures+when:1d&hl=en-US&gl=US&ceid=US:en'),
    ('BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'),
    ('NYT Business', 'https://rss.nytimes.com/services/xml/rss/nyt/Business.xml'),
]

CALENDAR_URLS = {
    'BLS': 'https://www.bls.gov/schedule/news_release/bls.ics',
    'BEA': 'https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics',
    'Census': 'https://www.census.gov/economic-indicators/calendar-listview.html',
    'Treasury': 'https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json',
}


def parse_dotenv():
    env = {}
    p = os.path.join(REPO, '.env')
    if not os.path.exists(p):
        return env
    with open(p, encoding='utf-8') as f:
        for line in f:
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.strip().split('=', 1)
                env[k] = v.strip().strip('"').strip("'")
    return env


def db_connect():
    import psycopg2
    env = parse_dotenv()
    return psycopg2.connect(
        host=env.get('DB_HOST', 'localhost'),
        port=env.get('DB_PORT', 5432),
        user=env['DB_USER'],
        password=env['DB_PASSWORD'],
        dbname=env['DB_NAME'],
    )


def load_prompt():
    with open(PROMPT_PATH, 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8'), hashlib.sha256(raw).hexdigest()


def fetch_url(url, timeout=15):
    last_err = None
    for _ in range(2):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            if r.status_code < 500:
                return r.status_code, r.content.decode('utf-8-sig', errors='replace'), None
            last_err = f'HTTP {r.status_code}'
        except Exception as exc:
            last_err = type(exc).__name__
    return None, '', last_err


def parse_pub_time(raw, naive_utc=False):
    if not raw:
        return None
    s = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(ET)
    except Exception:
        pass
    try:
        dt = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC if naive_utc else ET)
        return dt.astimezone(ET)
    except Exception:
        return None


def parse_feed(source, xml_text):
    items = []
    if not xml_text or not xml_text.strip():
        return items
    root = ET_XML.fromstring(xml_text.strip())
    naive_utc = (source == 'Investing.com')
    rss_items = root.findall('.//{*}item')
    if rss_items:
        for el in rss_items:
            t_el = el.find('{*}title')
            l_el = el.find('{*}link')
            d_el = el.find('{*}pubDate')
            if d_el is None:
                d_el = el.find('{*}date')
            title = html.unescape((t_el.text or '').strip()) if t_el is not None else ''
            if source == 'FinancialJuice' and title.startswith('FinancialJuice: '):
                title = title[len('FinancialJuice: '):]
            link = (l_el.text or '').strip() if l_el is not None else ''
            pub = parse_pub_time(d_el.text if d_el is not None else '', naive_utc=naive_utc)
            if title:
                items.append({'source': source, 'title': title, 'link': link, 'published_et': pub.isoformat() if pub else None})
        return items
    for el in root.findall('.//{*}entry'):
        t_el = el.find('{*}title')
        l_el = el.find('{*}link')
        d_el = el.find('{*}updated')
        if d_el is None:
            d_el = el.find('{*}published')
        title = html.unescape((t_el.text or '').strip()) if t_el is not None else ''
        link = l_el.attrib.get('href', '').strip() if l_el is not None else ''
        if not link and l_el is not None and l_el.text:
            link = l_el.text.strip()
        pub = parse_pub_time(d_el.text if d_el is not None else '', naive_utc=naive_utc)
        if title:
            items.append({'source': source, 'title': title, 'link': link, 'published_et': pub.isoformat() if pub else None})
    return items


def norm_title(title):
    return re.sub(r'\W+', ' ', (title or '').lower()).strip()


def prev_weekday(d):
    delta = {0: 3, 6: 2, 5: 1}.get(d.weekday(), 1)
    return d - datetime.timedelta(days=delta)


def parse_ics_events(text, source, target_date, utc=False):
    unfolded = re.sub(r'\r?\n[ \t]', '', text or '')
    events = []
    in_ev, dt_val, summary = False, None, ''
    for line in unfolded.splitlines():
        if line == 'BEGIN:VEVENT':
            in_ev, dt_val, summary = True, None, ''
        elif line == 'END:VEVENT':
            if in_ev and dt_val and summary:
                if dt_val.date() == target_date:
                    events.append((dt_val.strftime('%H:%M'), source, summary.replace('\\,', ',')))
            in_ev = False
        elif in_ev:
            if line.startswith('DTSTART'):
                val = line.split(':', 1)[1].strip()
                if len(val) >= 15:
                    dt = datetime.datetime.strptime(val[:15], '%Y%m%dT%H%M%S')
                    dt_val = dt.replace(tzinfo=UTC).astimezone(ET) if (utc or val.endswith('Z')) else dt.replace(tzinfo=ET)
            elif line.startswith('SUMMARY:'):
                summary = line.split(':', 1)[1].strip()
    return events


def parse_census_events(text, target_date):
    rows = re.findall(r'<td[^>]*>\s*<a[^>]*>([^<]+)</a>\s*</td>\s*<td[^>]*sorttable_customkey="(\d{12})"', text or '', re.S)
    if not rows:
        return [], 'Census'
    dates = [datetime.datetime.strptime(k[:8], '%Y%m%d').date() for _, k in rows]
    earliest = min(dates)
    if target_date < earliest:
        return [], f'Census (starts {earliest.isoformat()})'
    evs = []
    for name, key in rows:
        dt = datetime.datetime.strptime(key, '%Y%m%d%H%M').replace(tzinfo=ET)
        if dt.date() == target_date:
            evs.append((dt.strftime('%H:%M'), 'Census', ' '.join(html.unescape(name).split())))
    return evs, None


def parse_treasury_events(text, target_date):
    data = json.loads(text or '[]')
    evs = []
    for row in data:
        d_str = (row.get('competitiveAuctionCloseDate') or '')[:10]
        if d_str != target_date.isoformat():
            continue
        t_raw = (row.get('competitiveAuctionCloseTime') or '').strip()
        if t_raw:
            try:
                t_hm = datetime.datetime.strptime(t_raw, '%I:%M %p').strftime('%H:%M')
            except ValueError:
                t_hm = t_raw
        else:
            t_hm = 'TBA'
        term = (row.get('securityTerm') or '').strip()
        stype = (row.get('securityType') or '').strip()
        amt_raw = (row.get('offeringAmount') or '').strip()
        amt_str = ''
        if amt_raw.isdigit():
            val = int(amt_raw)
            amt_str = f', ${val // 1_000_000_000}bn' if val >= 1_000_000_000 else f', ${val // 1_000_000}m'
        desc = f'auction: {term} {stype}{amt_str}'.strip()
        evs.append((t_hm, 'Treasury', desc))
    return evs


def load_fomc_events(target_date, csv_path=FOMC_CSV):
    evs = []
    if not os.path.exists(csv_path):
        return evs
    with open(csv_path, encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row.get('event_date') == target_date.isoformat():
                evs.append((row.get('release_et', '14:00'), 'FOMC', 'FOMC rate decision'))
    return evs


def snapshot(now, store_dir=STORE, fetcher=None, print_table=True):
    hdir = os.path.join(store_dir, 'headlines')
    os.makedirs(hdir, exist_ok=True)
    day_file = os.path.join(hdir, f'{now.date().isoformat()}.jsonl')
    seen_links, seen_titles = set(), set()
    if os.path.exists(day_file):
        with open(day_file, encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                obj = json.loads(line)
                if obj.get('link'):
                    seen_links.add(obj['link'])
                seen_titles.add(norm_title(obj.get('title', '')))

    fetch_fn = fetcher or fetch_url

    def _one(src_url):
        src, url = src_url
        code, body, err = fetch_fn(url)
        if code != 200:
            return src, code, [], err or f'HTTP {code}'
        try:
            items = parse_feed(src, body)
            return src, code, items, None
        except Exception as exc:
            return src, code, [], type(exc).__name__

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(_one, HEADLINE_SOURCES))

    first_seen = now.isoformat()
    to_append = []
    rows_summary = []
    ok_sources, failed_sources = [], []
    for src, code, items, err in results:
        new_cnt = 0
        newest = None
        for it in items:
            if it['published_et']:
                t = datetime.datetime.fromisoformat(it['published_et'])
                if newest is None or t > newest:
                    newest = t
            lk = it.get('link', '')
            nt = norm_title(it.get('title', ''))
            if (lk and lk in seen_links) or nt in seen_titles:
                continue
            if lk:
                seen_links.add(lk)
            seen_titles.add(nt)
            rec = {**it, 'first_seen_et': first_seen}
            to_append.append(rec)
            new_cnt += 1
        if err is None and len(items) > 0:
            ok_sources.append(src)
        else:
            failed_sources.append(src)
        rows_summary.append((src, code if code is not None else 'ERR', len(items), newest.strftime('%m-%d %H:%M') if newest else 'n/a', new_cnt))

    if to_append:
        with open(day_file, 'a', encoding='utf-8') as f:
            for rec in to_append:
                f.write(json.dumps(rec) + '\n')

    if print_table:
        print(f"{'Source':<16} {'HTTP':>5} {'Parsed':>7} {'Newest (ET)':>13} {'New':>5}")
        for src, code, n_p, n_t, n_new in rows_summary:
            print(f'{src:<16} {str(code):>5} {n_p:>7} {n_t:>13} {n_new:>5}')
    return {'ok': ok_sources, 'failed': failed_sources, 'rows': rows_summary}


def collect_headlines_window(now, store_dir=STORE):
    hdir = os.path.join(store_dir, 'headlines')
    start_dt = datetime.datetime.combine(prev_weekday(now.date()), datetime.time(16, 0), tzinfo=ET)
    dates = []
    cur = start_dt.date()
    while cur <= now.date():
        dates.append(cur)
        cur += datetime.timedelta(days=1)
    raw_items = []
    for d in dates:
        p = os.path.join(hdir, f'{d.isoformat()}.jsonl')
        if not os.path.exists(p):
            continue
        with open(p, encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    raw_items.append(json.loads(line))
    in_win = []
    for it in raw_items:
        t_str = it.get('published_et') or it.get('first_seen_et')
        if not t_str:
            continue
        t = datetime.datetime.fromisoformat(t_str).astimezone(ET)
        if start_dt < t < now:
            in_win.append((t, it))
    in_win.sort(key=lambda x: x[0], reverse=True)
    seen_l, seen_t, deduped = set(), set(), []
    for t, it in in_win:
        lk = it.get('link', '')
        nt = norm_title(it.get('title', ''))
        if (lk and lk in seen_l) or nt in seen_t:
            continue
        if lk:
            seen_l.add(lk)
        seen_t.add(nt)
        deduped.append((t, it))
    src_cnt, shown = {}, []
    for t, it in deduped:
        s = it['source']
        if src_cnt.get(s, 0) >= MAX_PER_SOURCE:
            continue
        src_cnt[s] = src_cnt.get(s, 0) + 1
        shown.append((t, it))
        if len(shown) >= MAX_TOTAL_HEADLINES:
            break
    return shown, len(deduped), start_dt


def fetch_calendar_today(now, fetcher=None, fomc_csv=FOMC_CSV):
    fetch_fn = fetcher or fetch_url
    target = now.date()
    events = list(load_fomc_events(target, fomc_csv))
    missing = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(fetch_fn, u) for k, u in CALENDAR_URLS.items()}
    for name, fut in futs.items():
        code, body, _ = fut.result()
        if code != 200 or not body:
            missing.append(name)
            continue
        try:
            if name == 'BLS':
                events.extend(parse_ics_events(body, 'BLS', target, utc=False))
            elif name == 'BEA':
                events.extend(parse_ics_events(body, 'BEA', target, utc=True))
            elif name == 'Census':
                evs, miss_note = parse_census_events(body, target)
                events.extend(evs)
                if miss_note:
                    missing.append(miss_note)
            elif name == 'Treasury':
                events.extend(parse_treasury_events(body, target))
        except Exception:
            missing.append(name)
    events.sort(key=lambda x: ('99:99' if x[0] == 'TBA' else x[0], x[1], x[2]))
    return events, missing


def load_nq_bars(now, days_back=400):
    lo = (now - datetime.timedelta(days=days_back)).strftime('%Y-%m-%d %H:%M:%S')
    hi = now.strftime('%Y-%m-%d %H:%M:%S')
    conn = db_connect()
    try:
        df = pd.read_sql(
            'SELECT ts, contract, open::float AS open, high::float AS high, low::float AS low, close::float AS close '
            'FROM price_bars_primary WHERE symbol = %s AND ts >= %s AND ts <= %s ORDER BY ts',
            conn,
            params=('NQ', lo, hi),
        )
    finally:
        conn.close()
    return df


def summarize_sessions(bars_df):
    """Return list of dicts for full sessions (>=380 cash bars on dominant contract), sorted ascending by date."""
    if bars_df is None or len(bars_df) == 0:
        return []
    df = bars_df.copy()
    ts = pd.to_datetime(df['ts'])
    df['date'] = ts.dt.date
    hhmm = ts.dt.hour * 60 + ts.dt.minute
    cash = df[(hhmm >= 570) & (hhmm < 960)]
    if len(cash) == 0:
        return []
    sessions = []
    for d, g in cash.groupby('date', sort=True):
        dom = g['contract'].value_counts().idxmax()
        gd = g[g['contract'] == dom].sort_values('ts')
        if len(gd) < 380:
            continue
        ts_d = pd.to_datetime(gd['ts'])
        hm = ts_d.dt.hour * 60 + ts_d.dt.minute
        b0930 = gd[hm == 570]
        b1300 = gd[hm == 780]
        b1559 = gd[hm == 959]
        o = float(gd['open'].iloc[0])
        h = float(gd['high'].max())
        l = float(gd['low'].min())
        c = float(gd['close'].iloc[-1])
        sessions.append({
            'date': d,
            'contract': dom,
            'open': o,
            'high': h,
            'low': l,
            'close': c,
            'range': h - l,
            'open_0930': float(b0930['open'].iloc[0]) if len(b0930) else None,
            'open_1300': float(b1300['open'].iloc[0]) if len(b1300) else None,
            'close_1559': float(b1559['close'].iloc[-1]) if len(b1559) else None,
        })
    return sessions


def compute_price_block(bars_df, slot, now):
    """Compute price lines, base rates, flags, and adr20 from bars_df (naive ET ts)."""
    now_naive = now.astimezone(ET).replace(tzinfo=None, second=0, microsecond=0)
    usable_cut = now_naive - datetime.timedelta(minutes=2)
    df = bars_df.copy() if bars_df is not None else pd.DataFrame(columns=['ts', 'contract', 'open', 'high', 'low', 'close'])
    df['ts'] = pd.to_datetime(df['ts'])
    usable = df[df['ts'] <= usable_cut].sort_values('ts')

    all_full = summarize_sessions(usable)
    past_full = [s for s in all_full if s['date'] < now.date()]
    adr20 = float(np.mean([s['range'] for s in past_full[-20:]])) if len(past_full) >= 1 else None

    base_250 = past_full[-250:]
    up_cnt = sum(1 for s in base_250 if s['close'] > s['open'])
    base_lines = []
    if base_250:
        base_lines.append(f'The cash session closed above its 09:30 open on {round(100 * up_cnt / len(base_250))}% of the last {len(base_250)} full sessions.')
    else:
        base_lines.append('The cash session closed above its 09:30 open on n/a of the last 0 full sessions.')
    if slot == 'midday':
        pm_valid = [s for s in base_250 if s['open_1300'] is not None and s['close_1559'] is not None]
        if pm_valid:
            pm_up = sum(1 for s in pm_valid if s['close_1559'] > s['open_1300'])
            base_lines.append(f'The 16:00 close was above the 13:00 price on {round(100 * pm_up / len(pm_valid))}% of the last {len(pm_valid)} full sessions.')
        else:
            base_lines.append('The 16:00 close was above the 13:00 price on n/a of the last 0 full sessions.')

    if len(usable) == 0 or (now_naive - usable['ts'].iloc[-1]).total_seconds() > 360:
        return ['Prices unavailable (feed stale).'], base_lines, ['prices_stale'], adr20, usable_cut

    last_row = usable.iloc[-1]
    last_px = float(last_row['close'])
    last_ts = last_row['ts']
    last_con = last_row['contract']
    lines = [f"Last price: {last_px:.2f} at {last_ts.strftime('%H:%M')} ET ({last_con})"]

    prev = past_full[-1] if past_full else None
    rolled = prev is not None and prev['contract'] != last_con
    if prev:
        pos = 100.0 * (prev['close'] - prev['low']) / prev['range'] if prev['range'] > 0 else 50.0
        lines.append(
            f"Previous cash session ({prev['date'].isoformat()}): open {prev['open']:.2f}, high {prev['high']:.2f}, "
            f"low {prev['low']:.2f}, close {prev['close']:.2f}, range {prev['range']:.2f} (closed at {pos:.0f}% of range)"
        )
        if rolled:
            lines.append('Change from prev close: n/a (contract roll)')
        else:
            chg = last_px - prev['close']
            pct = 100.0 * chg / prev['close'] if prev['close'] else 0.0
            adr_u = f'{chg / adr20:+.2f} ADR20' if adr20 else 'n/a ADR20'
            lines.append(f'Change from prev close: {chg:+.2f} ({pct:+.2f}%, {adr_u})')
    else:
        lines.append('Previous cash session: n/a')
        lines.append('Change from prev close: n/a')

    # Overnight: from most recent 18:00 <= last_ts (on last_con)
    on_start = datetime.datetime.combine(last_ts.date(), datetime.time(18, 0))
    if last_ts < on_start:
        on_start -= datetime.timedelta(days=1)
    on_bars = usable[(usable['ts'] >= on_start) & (usable['contract'] == last_con)]
    if len(on_bars):
        oh, ol = float(on_bars['high'].max()), float(on_bars['low'].min())
        orng = oh - ol
        opos = 100.0 * (last_px - ol) / orng if orng > 0 else 50.0
        oadr = f'{100.0 * orng / adr20:.0f}% of ADR20' if adr20 else 'n/a ADR20'
        lines.append(f'Overnight (since 18:00 ET): high {oh:.2f}, low {ol:.2f}, range {orng:.2f} ({oadr}; last at {opos:.0f}% of range)')
    else:
        lines.append('Overnight (since 18:00 ET): n/a')

    if prev:
        if rolled:
            lines.append('Last vs prev cash H/L: n/a (contract roll)')
        else:
            lines.append(f"Last vs prev cash H/L: {last_px - prev['high']:+.2f} vs high, {last_px - prev['low']:+.2f} vs low")
    else:
        lines.append('Last vs prev cash H/L: n/a')

    lines.append(f'ADR20 (last {min(20, len(past_full))} full sessions): {adr20:.2f}' if adr20 else 'ADR20: n/a')
    last5 = past_full[-5:]
    if last5:
        s5 = '; '.join(f"{s['date'].strftime('%m-%d')} {s['close'] - s['open']:+.2f} (rng {s['range']:.2f})" for s in last5)
        lines.append(f'Last 5 full sessions (open->close, range): {s5}')

    if slot == 'midday':
        t0930 = datetime.datetime.combine(now.date(), datetime.time(9, 30))
        tod = usable[(usable['ts'] >= t0930) & (usable['contract'] == last_con)]
        if len(tod):
            to, th, tl = float(tod['open'].iloc[0]), float(tod['high'].max()), float(tod['low'].min())
            tr = th - tl
            tpos = 100.0 * (last_px - tl) / tr if tr > 0 else 50.0
            tadr = f'{100.0 * tr / adr20:.0f}% of ADR20' if adr20 else 'n/a ADR20'
            lines.append(f'Today cash (since 09:30 ET): open {to:.2f}, high {th:.2f}, low {tl:.2f}, last {last_px:.2f}, range {tr:.2f} ({tadr}; last at {tpos:.0f}% of range)')
        else:
            lines.append('Today cash (since 09:30 ET): n/a')

    return lines, base_lines, [], adr20, usable_cut


def build_briefing(slot, now, cal_events, cal_missing, price_lines, usable_cut, base_lines, shown_hl, found_hl, start_hl, failed_hl):
    window_str = '09:30 to 16:00 ET' if slot == 'morning' else '13:00 to 16:00 ET'
    head = f"Read: {slot}, {now.strftime('%A %Y-%m-%d, %H:%M')} ET. Scored window: {window_str}."
    out = [head, '', 'SCHEDULED TODAY (ET)']
    if cal_events:
        now_hm = now.strftime('%H:%M')
        for hm, src, desc in cal_events:
            tag = '  (already out)' if (hm != 'TBA' and hm <= now_hm) else ''
            out.append(f'{hm:<5}  {src}  {desc}{tag}')
    else:
        out.append('(none listed)')
    if cal_missing:
        out.append(f"Calendar sources missing: {', '.join(cal_missing)}")

    out.extend(['', f"PRICE NUMBERS (NQ futures, through {usable_cut.strftime('%H:%M')} ET)"])
    out.extend(price_lines)
    out.extend(['', 'BASE RATES'])
    out.extend(base_lines)

    miss_hl = ', '.join(failed_hl) if failed_hl else 'none'
    since_str = start_hl.strftime('%A %H:%M ET')
    out.extend(['', f'HEADLINES since {since_str}, newest first ({len(shown_hl)} shown of {found_hl} found; sources missing: {miss_hl})'])
    for t, it in shown_hl:
        out.append(f"{t.strftime('%m-%d %H:%M')}  {it['source']}  {it['title']}")
    return '\n'.join(out)


def validate_answer(obj):
    if not isinstance(obj, dict):
        return 'invalid_json', None
    req = {'direction', 'confidence', 'day_size', 'reason', 'drivers'}
    if set(obj.keys()) != req:
        return 'invalid_json', None
    if obj['direction'] not in ('up', 'down', 'none'):
        return 'invalid_json', None
    if obj['day_size'] not in ('smaller', 'normal', 'larger'):
        return 'invalid_json', None
    conf = obj['confidence']
    if not isinstance(conf, int) or isinstance(conf, bool):
        return 'invalid_json', None
    if not isinstance(obj['reason'], str) or not isinstance(obj['drivers'], list) or not all(isinstance(x, str) for x in obj['drivers']):
        return 'invalid_json', None
    if not (50 <= conf <= 100):
        return 'out_of_range', obj
    return 'ok', obj


def is_on_time(slot, now):
    if now.weekday() >= 5:
        return False
    t = now.astimezone(ET).time().replace(microsecond=0)
    if slot == 'morning':
        return datetime.time(8, 55, 0) <= t <= datetime.time(9, 29, 0)
    if slot == 'midday':
        return datetime.time(12, 25, 0) <= t <= datetime.time(12, 59, 0)
    return False


def call_claude(sys_prompt, user_msg, client=None):
    import anthropic
    if client is None:
        if not os.environ.get('ANTHROPIC_API_KEY'):
            val = parse_dotenv().get('ANTHROPIC_API_KEY', '')
            if val:
                os.environ['ANTHROPIC_API_KEY'] = val
        client = anthropic.Anthropic(timeout=240.0, max_retries=1)
    try:
        resp = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=16000,
            system=sys_prompt,
            messages=[{'role': 'user', 'content': user_msg}],
            output_config={'effort': 'high', 'format': {'type': 'json_schema', 'schema': ANSWER_SCHEMA}},
        )
    except anthropic.APITimeoutError as exc:
        return {'status': 'timeout', 'error': type(exc).__name__, 'raw': '', 'parsed': None, 'model_returned': None, 'usage': None, 'request_id': None}
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
        sc = getattr(exc, 'status_code', None)
        err = f'{type(exc).__name__}:{sc}' if sc is not None else type(exc).__name__
        msg = str(getattr(exc, 'message', '') or '')[:200]   # 2026-12-14: keep the reason (six reads failed as a bare 400; it was 'credit balance is too low')
        if msg:
            err = f'{err} {msg}'
        return {'status': 'api_error', 'error': err, 'raw': '', 'parsed': None, 'model_returned': None, 'usage': None, 'request_id': None}

    sr = getattr(resp, 'stop_reason', None)
    text = next((b.text for b in getattr(resp, 'content', []) if getattr(b, 'type', None) == 'text'), '')
    usage = None
    if getattr(resp, 'usage', None) is not None:
        usage = {'input_tokens': resp.usage.input_tokens, 'output_tokens': resp.usage.output_tokens}
    base = {'raw': text, 'model_returned': getattr(resp, 'model', None), 'usage': usage, 'request_id': getattr(resp, '_request_id', None)}
    if sr == 'refusal':
        return {**base, 'status': 'refusal', 'error': 'refusal', 'parsed': None}
    if sr != 'end_turn':
        return {**base, 'status': f'stop_{sr}', 'error': f'stop_{sr}', 'parsed': None}
    try:
        obj = json.loads(text)
    except Exception:
        return {**base, 'status': 'invalid_json', 'error': 'json_decode', 'parsed': None}
    st, parsed = validate_answer(obj)
    return {**base, 'status': st, 'error': None if st == 'ok' else st, 'parsed': parsed}


def extract_last_json(stdout):
    dec = json.JSONDecoder()
    last_ok = None
    for i, ch in enumerate(stdout or ''):
        if ch == '{':
            try:
                obj, _ = dec.raw_decode(stdout[i:])
                st, parsed = validate_answer(obj)
                if st in ('ok', 'out_of_range'):
                    last_ok = (st, parsed, obj)
            except Exception:
                continue
    return last_ok


def call_gemini(sys_prompt, user_msg, runner=None, agy_cwd=AGY_CWD):
    os.makedirs(agy_cwd, exist_ok=True)
    prompt = sys_prompt + '\n\n---\n\n' + user_msg + '\nAnswer with the JSON object only, no other text.'
    cmd = [AGY_BIN, '--add-dir', agy_cwd, '--model', GEMINI_MODEL, '--print', prompt, '--print-timeout', '4m']
    try:
        res = (runner or subprocess.run)(cmd, cwd=agy_cwd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        return {'status': 'timeout', 'error': type(exc).__name__, 'raw': '', 'parsed': None, 'model_returned': GEMINI_MODEL, 'usage': None, 'request_id': None}
    except Exception as exc:
        return {'status': 'api_error', 'error': type(exc).__name__, 'raw': '', 'parsed': None, 'model_returned': GEMINI_MODEL, 'usage': None, 'request_id': None}

    out = getattr(res, 'stdout', '') or ''
    if getattr(res, 'returncode', 1) != 0 and not out.strip():
        return {'status': 'api_error', 'error': f'rc_{res.returncode}', 'raw': out, 'parsed': None, 'model_returned': GEMINI_MODEL, 'usage': None, 'request_id': None}
    found = extract_last_json(out)
    if not found:
        return {'status': 'invalid_json', 'error': 'no_valid_json', 'raw': out, 'parsed': None, 'model_returned': GEMINI_MODEL, 'usage': None, 'request_id': None}
    st, parsed, _ = found
    return {'status': st, 'error': None if st == 'ok' else st, 'raw': out, 'parsed': parsed, 'model_returned': GEMINI_MODEL, 'usage': None, 'request_id': None}


def check_read_eligibility(reads_path, date_s, slot, reader, now, test):
    if test:
        return True, 1, None
    if now.weekday() >= 5:
        return False, 0, 'refused: weekend'
    if not is_on_time(slot, now):
        return False, 0, f'refused: outside {slot} on-time window'
    attempts = 0
    if os.path.exists(reads_path):
        with open(reads_path, encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get('date') == date_s and r.get('slot') == slot and r.get('reader') == reader and not r.get('test'):
                    if r.get('status') == 'ok' and r.get('on_time'):
                        return False, attempts, 'refused: already have valid on-time read'
                    attempts += 1
    if attempts >= 2:
        return False, attempts, 'refused: max 2 attempts reached'
    return True, attempts + 1, None


def append_read_record(reads_path, record):
    os.makedirs(os.path.dirname(reads_path), exist_ok=True)
    line = (json.dumps(record) + '\n').encode('utf-8')
    fd = os.open(reads_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, line)
        os.fsync(fd)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def dir_permutation_test(day_calls, day_moves, n_perm=PERMS, seed=SEED):
    """day_calls: Nx2 array in {-1, 0, 1}; day_moves: Nx2 array of (am_pts, pm_pts).
    Shuffles day_moves rows against day_calls rows; one-sided p on mean net_usd ($4 RT)."""
    calls = np.asarray(day_calls, dtype=float)
    moves = np.asarray(day_moves, dtype=float)
    active = calls != 0
    n_calls = int(active.sum())
    if len(calls) == 0 or n_calls == 0:
        return None, None
    obs_pts = calls[active] * moves[active]
    obs_mean = float(np.mean(LA.net_usd(obs_pts, 1, LA.SLIP_BASE)))
    rng = np.random.default_rng(seed)
    ge = 0
    for _ in range(n_perm):
        perm = moves[rng.permutation(len(moves))]
        pts = calls[active] * perm[active]
        m = float(np.mean(LA.net_usd(pts, 1, LA.SLIP_BASE)))
        if m >= obs_mean - 1e-12:
            ge += 1
    return obs_mean, (1.0 + ge) / (1.0 + n_perm)


def size_permutation_test(labels, ratios, n_perm=PERMS, seed=SEED):
    """labels: list of 'larger'/'smaller'; ratios: list of range/ADR20. Needs >=10 in each class."""
    lbl = np.array([1 if x == 'larger' else 0 for x in labels], dtype=int)
    vals = np.asarray(ratios, dtype=float)
    n1, n0 = int((lbl == 1).sum()), int((lbl == 0).sum())
    if n1 < 10 or n0 < 10:
        return None, None
    obs = float(vals[lbl == 1].mean() - vals[lbl == 0].mean())
    rng = np.random.default_rng(seed)
    ge = 0
    for _ in range(n_perm):
        p = rng.permutation(lbl)
        diff = float(vals[p == 1].mean() - vals[p == 0].mean())
        if diff >= obs - 1e-12:
            ge += 1
    return obs, (1.0 + ge) / (1.0 + n_perm)


def holm_adjust(pvals_dict, alpha=0.05):
    """Holm step-down across non-None p-values in pvals_dict. Returns {name: (p, passed)}."""
    valid = [(k, p) for k, p in pvals_dict.items() if p is not None]
    valid.sort(key=lambda x: x[1])
    m = len(valid)
    out = {k: (p, False) for k, p in pvals_dict.items()}
    for i, (k, p) in enumerate(valid):
        thresh = alpha / (m - i)
        if p <= thresh:
            out[k] = (p, True)
        else:
            break
    return out


def score_reads(reads, bars_df, now, through_date=None):
    """Pure scoring engine over reads list + bars DataFrame. Returns board dict."""
    sessions = summarize_sessions(bars_df)
    sess_map = {s['date'].isoformat(): s for s in sessions}
    df = bars_df.copy() if bars_df is not None else pd.DataFrame(columns=['ts', 'contract', 'open', 'high', 'low', 'close'])
    df['ts'] = pd.to_datetime(df['ts'])

    # Map morning adr20 by date for size scoring
    morning_adr = {}
    for r in reads:
        if r.get('slot') == 'morning' and not r.get('test') and r.get('on_time') and r.get('status') == 'ok' and r.get('adr20'):
            morning_adr[r['date']] = float(r['adr20'])

    trades = []
    reader_meta = {'claude': ('T10', 'Claude', CLAUDE_MODEL), 'gemini': ('T11', 'Gemini', GEMINI_MODEL)}
    readers_out = {}

    # Pre-index cash bars per date & dominant contract for MAE
    cash_bars = {}
    for d_str, s in sess_map.items():
        d_obj = datetime.date.fromisoformat(d_str)
        t0 = datetime.datetime.combine(d_obj, datetime.time(9, 30))
        t1 = datetime.datetime.combine(d_obj, datetime.time(15, 59))
        sub = df[(df['ts'] >= t0) & (df['ts'] <= t1) & (df['contract'] == s['contract'])].sort_values('ts')
        cash_bars[d_str] = sub

    today_str = now.date().isoformat()
    all_scored_dates = set()
    pers_prev = {}
    sorted_dates = sorted(sess_map.keys())
    for i, d_str in enumerate(sorted_dates):
        if i > 0 and d_str in morning_adr and sorted_dates[i - 1] in morning_adr:
            prev_r = sess_map[sorted_dates[i - 1]]['range'] / morning_adr[sorted_dates[i - 1]]
            pers_prev[d_str] = 'larger' if prev_r >= 1.2 else ('smaller' if prev_r <= 0.8 else 'normal')

    for rname, (tid, disp, mod) in reader_meta.items():
        my_reads = [r for r in reads if r.get('reader') == rname and not r.get('test')]
        if through_date:
            my_reads = [r for r in my_reads if r.get('date', '') <= through_date.isoformat()]
        late_cnt = sum(1 for r in my_reads if not r.get('on_time'))
        invalid_cnt = sum(1 for r in my_reads if r.get('on_time') and r.get('status') != 'ok')
        degraded_cnt = sum(1 for r in my_reads if r.get('on_time') and r.get('status') == 'ok' and (r.get('sources_failed') or r.get('flags')))
        valid_ontime = [r for r in my_reads if r.get('on_time') and r.get('status') == 'ok']
        none_cnt = sum(1 for r in valid_ontime if r.get('direction') == 'none')

        today_info = {'morning': None, 'midday': None}
        for r in valid_ontime:
            if r.get('date') == today_str and r.get('slot') in today_info:
                today_info[r['slot']] = {k: r.get(k) for k in ('direction', 'confidence', 'day_size', 'reason', 'drivers', 'status', 't_answer_et')}

        my_trades = []
        day_calls_map = {}
        size_labels, size_ratios, size_pers = [], [], []
        dropped_cnt = 0

        for r in valid_ontime:
            d_str = r['date']
            slot = r['slot']
            s = sess_map.get(d_str)
            if slot == 'morning' and s and d_str in morning_adr and r.get('day_size') in ('larger', 'smaller'):
                size_labels.append(r['day_size'])
                size_ratios.append(s['range'] / morning_adr[d_str])
                if d_str in pers_prev:
                    size_pers.append((pers_prev[d_str], s['range'] / morning_adr[d_str]))

            if r.get('direction') == 'none':
                continue
            if not s or s['open_0930'] is None or s['close_1559'] is None or (slot == 'midday' and s['open_1300'] is None):
                dropped_cnt += 1
                continue
            entry = s['open_0930'] if slot == 'morning' else s['open_1300']
            exit_p = s['close_1559']
            side = 'long' if r['direction'] == 'up' else 'short'
            gross = (exit_p - entry) if side == 'long' else (entry - exit_p)
            sub = cash_bars[d_str]
            t_cut = datetime.datetime.combine(datetime.date.fromisoformat(d_str), datetime.time(9, 30) if slot == 'morning' else datetime.time(13, 0))
            win_bars = sub[sub['ts'] >= t_cut]
            # AMBIG: mae_pts stored as non-negative adverse points from entry
            mae = float(max(0.0, entry - win_bars['low'].min())) if side == 'long' else float(max(0.0, win_bars['high'].max() - entry))
            n_base = float(LA.net_usd(gross, 1, LA.SLIP_BASE))
            n_stress = float(LA.net_usd(gross, 1, LA.SLIP_STRESS))
            r_adr = float(s['range'] / morning_adr[d_str]) if d_str in morning_adr else None
            tr = {
                'date': d_str, 'slot': slot, 'reader': rname, 'side': side,
                'entry': entry, 'exit': exit_p, 'gross_pts': gross,
                'net_usd': n_base, 'net_usd_stress': n_stress, 'mae_pts': mae,
                'confidence': r.get('confidence'), 'day_size': r.get('day_size'), 'range_adr': r_adr,
            }
            my_trades.append(tr)
            trades.append(tr)
            all_scored_dates.add(d_str)
            day_calls_map.setdefault(d_str, [0, 0])[0 if slot == 'morning' else 1] = (1 if side == 'long' else -1)

        # Build day-block arrays for permutation
        dc, dm = [], []
        for d_str, pair in sorted(day_calls_map.items()):
            s = sess_map[d_str]
            m_am = (s['close_1559'] - s['open_0930']) if s['open_0930'] is not None else 0.0
            m_pm = (s['close_1559'] - s['open_1300']) if s['open_1300'] is not None else 0.0
            dc.append(pair)
            dm.append([m_am, m_pm])
        _, p_dir = dir_permutation_test(dc, dm)
        s_diff, p_size = size_permutation_test(size_labels, size_ratios)

        n_tr = len(my_trades)
        hits = sum(1 for t in my_trades if t['gross_pts'] > 0)
        ups = sum(1 for t in my_trades if t['side'] == 'long')
        al_nets = [float(LA.net_usd((sess_map[t['date']]['close_1559'] - (sess_map[t['date']]['open_0930'] if t['slot'] == 'morning' else sess_map[t['date']]['open_1300'])), 1, LA.SLIP_BASE)) for t in my_trades]

        by_slot = {}
        for sl in ('morning', 'midday'):
            st = [t for t in my_trades if t['slot'] == sl]
            by_slot[sl] = {
                'scored': len(st),
                'hit_rate': (sum(1 for t in st if t['gross_pts'] > 0) / len(st)) if st else None,
                'mean_net': float(np.mean([t['net_usd'] for t in st])) if st else None,
            }
        buckets = {}
        for bname, lo, hi in (('50-59', 50, 59), ('60-69', 60, 69), ('70+', 70, 100)):
            bt = [t for t in my_trades if t['confidence'] is not None and lo <= t['confidence'] <= hi]
            buckets[bname] = {'n': len(bt), 'hit_rate': (sum(1 for t in bt if t['gross_pts'] > 0) / len(bt)) if bt else None}

        # Missed: distinct scored dates (across both readers) * 2 - valid_ontime? Or dates where other reader/session had read
        readers_out[rname] = {
            'id': tid, 'name': disp, 'model': mod, 'today': today_info,
            'calls': len(valid_ontime), 'none': none_cnt, 'scored': n_tr,
            'hit_rate': (hits / n_tr) if n_tr else None,
            'up_share': (ups / n_tr) if n_tr else None,
            'mean_net': float(np.mean([t['net_usd'] for t in my_trades])) if n_tr else None,
            'total_net': float(np.sum([t['net_usd'] for t in my_trades])) if n_tr else 0.0,
            'mean_net_stress': float(np.mean([t['net_usd_stress'] for t in my_trades])) if n_tr else None,
            'always_long_mean_net': float(np.mean(al_nets)) if al_nets else None,
            'by_slot': by_slot, 'confidence_buckets': buckets,
            'size': {'n_larger': size_labels.count('larger'), 'n_smaller': size_labels.count('smaller'), 'diff': s_diff, 'p': p_size},
            'p_dir': p_dir, 'missed': 0, 'late': late_cnt, 'invalid': invalid_cnt, 'degraded': degraded_cnt, 'dropped': dropped_cnt,
        }

    # Missed count: full sessions between first_scored_day and today (exclusive of today if before close) where slot was not ok+on_time
    first_day = min(all_scored_dates) if all_scored_dates else None
    if first_day:
        elig_days = [d for d in sorted_dates if first_day <= d <= today_str]
        for rname in reader_meta:
            ok_pairs = {(r['date'], r['slot']) for r in reads if r.get('reader') == rname and not r.get('test') and r.get('on_time') and r.get('status') == 'ok'}
            readers_out[rname]['missed'] = sum(1 for d in elig_days for sl in ('morning', 'midday') if (d, sl) not in ok_pairs)

    # Agree: (date, slot) where both readers scored the same side
    t_map = {(t['date'], t['slot'], t['reader']): t for t in trades}
    agree_nets = []
    for d_str, sl in {(t['date'], t['slot']) for t in trades}:
        tc, tg = t_map.get((d_str, sl, 'claude')), t_map.get((d_str, sl, 'gemini'))
        if tc and tg and tc['side'] == tg['side']:
            agree_nets.append(tc['net_usd'])

    r1_due = (datetime.date.fromisoformat(first_day) + datetime.timedelta(weeks=26)).isoformat() if first_day else None
    r2_due = (datetime.date.fromisoformat(first_day) + datetime.timedelta(weeks=52)).isoformat() if first_day else None
    _, p_sha = load_prompt()
    return {
        'updated_et': now.astimezone(ET).isoformat(),
        'first_scored_day': first_day,
        'read1_due': r1_due,
        'read2_due': r2_due,
        'prompt_sha256': p_sha,
        'readers': readers_out,
        'agree': {'days': len({(t['date'], t['slot'])[0] for t in trades if (t['date'], t['slot'], 'claude') in t_map and (t['date'], t['slot'], 'gemini') in t_map and t_map[(t['date'], t['slot'], 'claude')]['side'] == t_map[(t['date'], t['slot'], 'gemini')]['side']}), 'calls': len(agree_nets), 'mean_net': float(np.mean(agree_nets)) if agree_nets else None},
        'trades': trades,
    }


def load_reads(reads_path=READS_PATH):
    if not os.path.exists(reads_path):
        return []
    with open(reads_path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def stage_brief(slot, now):
    snap = snapshot(now, print_table=False)
    cal_evs, cal_miss = fetch_calendar_today(now)
    bars = load_nq_bars(now)
    p_lines, b_lines, _, _, usable_cut = compute_price_block(bars, slot, now)
    shown_hl, found_hl, start_hl = collect_headlines_window(now)
    text = build_briefing(slot, now, cal_evs, cal_miss, p_lines, usable_cut, b_lines, shown_hl, found_hl, start_hl, snap['failed'])
    print(text)


def stage_read(slot, reader_arg, test_flag, now):
    targets = ['claude', 'gemini'] if reader_arg == 'both' else [reader_arg]
    eligible = {}
    for r in targets:
        ok, att, msg = check_read_eligibility(READS_PATH, now.date().isoformat(), slot, r, now, test_flag)
        if ok:
            eligible[r] = att
        else:
            print(f'{r}: {msg}')
    if not eligible:
        return

    snap = snapshot(now, print_table=False)
    cal_evs, cal_miss = fetch_calendar_today(now)
    bars = load_nq_bars(now)
    p_lines, b_lines, flags, adr20, usable_cut = compute_price_block(bars, slot, now)
    shown_hl, found_hl, start_hl = collect_headlines_window(now)
    briefing = build_briefing(slot, now, cal_evs, cal_miss, p_lines, usable_cut, b_lines, shown_hl, found_hl, start_hl, snap['failed'])
    user_msg = briefing + '\nGive your forecast for the scored window as the JSON object described.'
    sys_prompt, p_sha = load_prompt()
    t_fetch = now.isoformat()

    def _run(rname):
        # Each reader's line is written the moment ITS answer arrives (Claude audit 2026-12-10: waiting for both made a fast reader's
        # on-time stamp depend on the slow one).
        res = call_claude(sys_prompt, user_msg) if rname == 'claude' else call_gemini(sys_prompt, user_msg)
        t_ans = datetime.datetime.now(ET)
        parsed = res['parsed'] or {}
        rec = {
            'date': now.date().isoformat(), 'slot': slot, 'reader': rname,
            'model_requested': CLAUDE_MODEL if rname == 'claude' else GEMINI_MODEL,
            'model_returned': res['model_returned'],
            't_fetch_et': t_fetch, 't_answer_et': t_ans.isoformat(),
            'on_time': is_on_time(slot, t_ans), 'test': test_flag, 'attempt': eligible[rname],
            'status': res['status'], 'error': res['error'], 'prompt_sha256': p_sha,
            'briefing': briefing, 'sources_ok': snap['ok'], 'sources_failed': snap['failed'],
            'flags': flags, 'raw': res['raw'],
            'direction': parsed.get('direction'), 'confidence': parsed.get('confidence'),
            'day_size': parsed.get('day_size'), 'reason': parsed.get('reason'), 'drivers': parsed.get('drivers'),
            'adr20': adr20, 'usage': res['usage'], 'request_id': res['request_id'],
        }
        append_read_record(READS_PATH, rec)
        return (f"{rname}: status={rec['status']} dir={rec['direction']} conf={rec['confidence']} size={rec['day_size']} on_time={rec['on_time']}"
                f" usage={rec['usage']} error={rec['error']}")

    with ThreadPoolExecutor(max_workers=2) as ex:
        for line in ex.map(_run, list(eligible.keys())):
            print(line)


def stage_score(now):
    reads = load_reads()
    bars = load_nq_bars(now, days_back=450)
    board = score_reads(reads, bars, now)
    os.makedirs(STORE, exist_ok=True)
    with open(BOARD_PATH, 'w', encoding='utf-8') as f:
        json.dump(board, f, indent=2)
    for rname, r in board['readers'].items():
        print(f"{rname} ({r['id']}): scored={r['scored']} none={r['none']} hit={r['hit_rate']} mean_net={r['mean_net']} total_net={r['total_net']}")


def stage_verdict(now):
    reads = load_reads()
    scored_dates = sorted({r['date'] for r in reads if not r.get('test') and r.get('on_time') and r.get('status') == 'ok' and r.get('direction') in ('up', 'down')})
    if not scored_dates:
        print('Read 1 due: n/a\nRead 2 due: n/a\nnot due')
        return
    d0 = datetime.date.fromisoformat(scored_dates[0])
    r1, r2 = d0 + datetime.timedelta(weeks=26), d0 + datetime.timedelta(weeks=52)
    print(f'Read 1 due: {r1.isoformat()}\nRead 2 due: {r2.isoformat()}')
    if now.date() < r1:
        print('not due')
        return
    due = r2 if now.date() >= r2 else r1
    bars = load_nq_bars(now, days_back=450)
    board = score_reads(reads, bars, now, through_date=due)
    pvals = {
        'D-C': board['readers']['claude']['p_dir'], 'D-G': board['readers']['gemini']['p_dir'],
        'S-C': board['readers']['claude']['size']['p'], 'S-G': board['readers']['gemini']['size']['p'],
    }
    holm = holm_adjust(pvals, alpha=0.05)
    for k, (pv, passed) in holm.items():
        rkey = 'claude' if k.endswith('C') else 'gemini'
        if k.startswith('D-'):
            mn, ms = board['readers'][rkey]['mean_net'], board['readers'][rkey]['mean_net_stress']
            ver = 'CONFIRMED' if (passed and mn and mn > 0 and ms and ms > 0) else ('A LEAN' if (mn and mn > 0 and pv is not None and pv < 0.10) else 'NOT SHOWN')
        else:
            sd = board['readers'][rkey]['size']['diff']
            ver = 'CONFIRMED' if (passed and sd and sd > 0) else ('A LEAN' if (sd and sd > 0 and pv is not None and pv < 0.10) else 'NOT SHOWN')
        print(f'{k}: p={pv} holm={passed} -> {ver}')


def _make_synth_bars(dates_contracts, base_px=20000.0, step_per_day=10.0, n_mins=390):
    """Build synthetic 1m bars for selftest."""
    rows = []
    for i, (d_str, con, count) in enumerate(dates_contracts):
        d = datetime.date.fromisoformat(d_str)
        p0 = base_px + i * step_per_day
        for m in range(count):
            ts = datetime.datetime.combine(d, datetime.time(9, 30)) + datetime.timedelta(minutes=m)
            o = p0 + m * 0.1
            c = o + 0.05
            rows.append({'ts': ts, 'contract': con, 'open': o, 'high': o + 2.0, 'low': o - 1.0, 'close': c})
    return pd.DataFrame(rows)


def run_selftest():
    checks = []

    def chk(name, cond, detail=''):
        checks.append((name, bool(cond)))
        print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f' ({detail})' if detail and not cond else ''))

    # 1. Parsers
    fed_xml = '<rss><channel><item><title><![CDATA[Fed Statement]]></title><link>https://fed/1</link><pubDate>Thu, 10 Dec 2026 02:51:00 GMT</pubDate></item></channel></rss>'
    cnbc_xml = '<rss><channel><item><title>CNBC Item</title><link>https://cnbc/1</link><pubDate>Thu, 10 Dec 2026 02:51 GMT</pubDate></item></channel></rss>'
    inv_xml = '<rss><channel><item><title>Inv Item</title><link>https://inv/1</link><pubDate>2026-12-10 02:36:38</pubDate></item></channel></rss>'
    fj_xml = '<rss><channel><item><title>FinancialJuice: CPI Hot</title><link>https://fj/1</link><pubDate>Thu, 10 Dec 2026 13:30:00 GMT</pubDate></item></channel></rss>'
    f1 = parse_feed('Fed Press', fed_xml)
    f2 = parse_feed('CNBC Top', cnbc_xml)
    f3 = parse_feed('Investing.com', inv_xml)
    f4 = parse_feed('FinancialJuice', fj_xml)
    chk('parse_rss_cdata_cnbc_naive_utc_fj', f1[0]['title'] == 'Fed Statement' and '2026-12-09T21:51:00-05:00' == f2[0]['published_et'] and '2026-12-09T21:36:38-05:00' == f3[0]['published_et'] and f4[0]['title'] == 'CPI Hot')

    bls_ics = 'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;TZID=US-Eastern:20261210T083000\r\nSUMMARY:Consumer Price\r\n Index\r\nEND:VEVENT\r\nEND:VCALENDAR'
    bea_ics = 'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;VALUE=DATE-TIME:20261210T133000Z\nSUMMARY:Trade\\, Goods\nEND:VEVENT\nEND:VCALENDAR'
    chk('parse_ics_folding_and_bea_utc', parse_ics_events(bls_ics, 'BLS', datetime.date(2026, 12, 10)) == [('08:30', 'BLS', 'Consumer PriceIndex')] and parse_ics_events(bea_ics, 'BEA', datetime.date(2026, 12, 10), utc=True) == [('08:30', 'BEA', 'Trade, Goods')])

    cen_html = '<tr><td><a href="/x">Retail Sales</a></td><td sorttable_customkey="202701041000">Jan 4</td></tr>'
    c_evs, c_miss = parse_census_events(cen_html, datetime.date(2026, 12, 10))
    c_evs2, c_miss2 = parse_census_events(cen_html, datetime.date(2027, 1, 4))
    chk('parse_census_rows_and_future_note', c_evs == [] and c_miss == 'Census (starts 2027-01-04)' and c_evs2 == [('10:00', 'Census', 'Retail Sales')] and c_miss2 is None)

    tr_json = json.dumps([
        {'competitiveAuctionCloseDate': '2026-12-10T00:00:00', 'competitiveAuctionCloseTime': '01:00 PM', 'securityTerm': '29-Year 11-Month', 'securityType': 'Bond', 'offeringAmount': '22000000000'},
        {'competitiveAuctionCloseDate': '2026-12-10T00:00:00', 'competitiveAuctionCloseTime': '', 'securityTerm': '4-Week', 'securityType': 'Bill', 'offeringAmount': ''},
    ])
    tr_evs = parse_treasury_events(tr_json, datetime.date(2026, 12, 10))
    chk('parse_treasury_fields', tr_evs == [('13:00', 'Treasury', 'auction: 29-Year 11-Month Bond, $22bn'), ('TBA', 'Treasury', 'auction: 4-Week Bill')])

    # 2. Headline window, dedup, caps, second snapshot adds nothing
    with tempfile.TemporaryDirectory() as td:
        now = datetime.datetime(2026, 12, 10, 9, 0, tzinfo=ET)
        xml_50 = '<rss><channel>' + ''.join(
            f'<item><title>Item {i}</title><link>https://x/{i}</link><pubDate>Thu, 10 Dec 2026 12:{i%60:02d}:00 GMT</pubDate></item>' for i in range(45)
        ) + '<item><title>Item 0!</title><link>https://x/dup</link><pubDate>Thu, 10 Dec 2026 12:00:00 GMT</pubDate></item>'
        xml_50 += '<item><title>Too Old</title><link>https://x/old</link><pubDate>Wed, 09 Dec 2026 20:59:00 GMT</pubDate></item></channel></rss>'
        s1 = snapshot(now, store_dir=td, fetcher=lambda u: (200, xml_50, None), print_table=False)
        s2 = snapshot(now, store_dir=td, fetcher=lambda u: (200, xml_50, None), print_table=False)
        shown, found, _ = collect_headlines_window(now, store_dir=td)
        # Across 17 sources, same links/titles deduped in collect_headlines_window; verify cap & second snapshot=0 new
        s2_new = sum(r[4] for r in s2['rows'])
        chk('snapshot_dedup_second_run_zero', sum(r[4] for r in s1['rows']) > 0 and s2_new == 0 and len(shown) <= MAX_TOTAL_HEADLINES)

        # Per-source cap 40 and newest-first
        xml_big = '<rss><channel>' + ''.join(
            f'<item><title>Unique {i}</title><link>https://u/{i}</link><pubDate>Thu, 10 Dec 2026 13:{i%60:02d}:00 GMT</pubDate></item>' for i in range(45)
        ) + '</channel></rss>'
        td2 = os.path.join(td, 's2')
        os.makedirs(os.path.join(td2, 'headlines'), exist_ok=True)
        with open(os.path.join(td2, 'headlines', '2026-12-10.jsonl'), 'w') as f:
            for i in range(45):
                t = (datetime.datetime(2026, 12, 10, 8, 0, tzinfo=ET) + datetime.timedelta(minutes=i)).isoformat()
                f.write(json.dumps({'source': 'BLS', 'title': f'Unique {i}', 'link': f'https://u/{i}', 'published_et': t, 'first_seen_et': t}) + '\n')
        sh2, fnd2, _ = collect_headlines_window(now, store_dir=td2)
        chk('headline_window_caps_newest_first', fnd2 == 45 and len(sh2) == 40 and sh2[0][1]['title'] == 'Unique 44')

    # 3. Price numbers on synthetic bars
    d_list = [(f'2026-12-{d:02d}', 'NQZ26', 390) for d in range(1, 5)] + [('2026-12-07', 'NQZ26', 200), ('2026-12-08', 'NQZ26', 390), ('2026-12-09', 'NQZ26', 390)]
    bdf = _make_synth_bars(d_list)
    # Add overnight and morning bars on 2026-12-10 up to 08:59 (08:59 excluded by now-2min cut at 09:00)
    extra = [
        {'ts': datetime.datetime(2026, 12, 9, 18, 0), 'contract': 'NQZ26', 'open': 20100.0, 'high': 20120.0, 'low': 20090.0, 'close': 20110.0},
        {'ts': datetime.datetime(2026, 12, 10, 8, 58), 'contract': 'NQZ26', 'open': 20110.0, 'high': 20115.0, 'low': 20105.0, 'close': 20112.0},
        {'ts': datetime.datetime(2026, 12, 10, 8, 59), 'contract': 'NQZ26', 'open': 20112.0, 'high': 20999.0, 'low': 20110.0, 'close': 20999.0},
    ]
    bdf2 = pd.concat([bdf, pd.DataFrame(extra)], ignore_index=True)
    t_0900 = datetime.datetime(2026, 12, 10, 9, 0, tzinfo=ET)
    pl, bl, fl, adr, _ = compute_price_block(bdf2, 'morning', t_0900)
    chk('price_now_minus_2min_and_overnight', '20112.00 at 08:58 ET' in pl[0] and not fl and any('Overnight (since 18:00 ET): high 20120.00' in x for x in pl))

    # Stale at 09:05 when newest usable is 08:58 (7 min old > 6 min)
    t_0905 = datetime.datetime(2026, 12, 10, 9, 5, tzinfo=ET)
    pl_st, _, fl_st, _, _ = compute_price_block(bdf2[bdf2['ts'] <= datetime.datetime(2026, 12, 10, 8, 58)], 'morning', t_0905)
    chk('price_stale_flag_gt_6min', pl_st == ['Prices unavailable (feed stale).'] and fl_st == ['prices_stale'])

    # Contract roll case & dominant contract
    bdf_roll = bdf2.copy()
    bdf_roll.loc[bdf_roll['ts'] >= datetime.datetime(2026, 12, 9, 18, 0), 'contract'] = 'NQH27'
    pl_rl, _, _, _, _ = compute_price_block(bdf_roll, 'morning', t_0900)
    chk('price_contract_roll_na', any('Change from prev close: n/a (contract roll)' in x for x in pl_rl) and any('Last vs prev cash H/L: n/a (contract roll)' in x for x in pl_rl))

    # 4. Golden briefings (morning & midday)
    g_morn = build_briefing('morning', t_0900, [('08:30', 'BLS', 'CPI'), ('13:00', 'Treasury', 'auction: 30Y, $22bn')], ['Census (starts 2027-01-04)'], pl, datetime.datetime(2026, 12, 10, 8, 58), bl, [(t_0900 - datetime.timedelta(minutes=19), {'source': 'FinancialJuice', 'title': 'CPI Hot'})], 1, datetime.datetime(2026, 12, 9, 16, 0, tzinfo=ET), [])
    g_mid = build_briefing('midday', datetime.datetime(2026, 12, 10, 12, 30, tzinfo=ET), [('13:00', 'Treasury', 'auction: 30Y, $22bn')], [], pl, datetime.datetime(2026, 12, 10, 12, 28), bl, [], 0, datetime.datetime(2026, 12, 9, 16, 0, tzinfo=ET), ['CNBC Top'])
    chk('golden_briefing_morning_midday', '08:30  BLS  CPI  (already out)' in g_morn and 'Scored window: 09:30 to 16:00 ET.' in g_morn and 'Scored window: 13:00 to 16:00 ET.' in g_mid and 'sources missing: CNBC Top' in g_mid)

    # 5 & 7. Claude stub: exact kwargs, no forbidden keys, all statuses
    import anthropic
    seen_kw = {}

    class _FakeContent:
        def __init__(self, text):
            self.type, self.text = 'text', text

    class _FakeResp:
        def __init__(self, sr, text):
            self.stop_reason, self.content, self.model, self._request_id = sr, [_FakeContent(text)], CLAUDE_MODEL, 'req_1'
            self.usage = type('U', (), {'input_tokens': 100, 'output_tokens': 20})()

    class _StubClient:
        def __init__(self, fn):
            self.messages = type('M', (), {'create': lambda _s, **kw: fn(**kw)})()

    good_json = json.dumps({'direction': 'up', 'confidence': 62, 'day_size': 'normal', 'reason': 'Test', 'drivers': ['CPI']})
    def _ok_fn(**kw):
        seen_kw.update(kw)
        return _FakeResp('end_turn', good_json)

    r_ok = call_claude('SYS', 'USR', client=_StubClient(_ok_fn))
    forb = {'thinking', 'temperature', 'top_p', 'top_k', 'betas', 'fallbacks'}
    chk('claude_stub_exact_kwargs', r_ok['status'] == 'ok' and set(seen_kw.keys()) == {'model', 'max_tokens', 'system', 'messages', 'output_config'} and not (forb & set(seen_kw.keys())))
    r_ref = call_claude('SYS', 'USR', client=_StubClient(lambda **kw: _FakeResp('refusal', '')))
    r_stop = call_claude('SYS', 'USR', client=_StubClient(lambda **kw: _FakeResp('max_tokens', '')))
    r_inv = call_claude('SYS', 'USR', client=_StubClient(lambda **kw: _FakeResp('end_turn', '{bad')))
    r_oor = call_claude('SYS', 'USR', client=_StubClient(lambda **kw: _FakeResp('end_turn', json.dumps({'direction': 'up', 'confidence': 49, 'day_size': 'normal', 'reason': 'x', 'drivers': []}))))
    def _to(**kw):
        raise anthropic.APITimeoutError(request=None)
    def _api(**kw):
        raise anthropic.APIConnectionError(request=None)
    r_to = call_claude('SYS', 'USR', client=_StubClient(_to))
    r_api = call_claude('SYS', 'USR', client=_StubClient(_api))
    chk('all_answer_statuses', [r_ok['status'], r_ref['status'], r_stop['status'], r_inv['status'], r_oor['status'], r_to['status'], r_api['status']] == ['ok', 'refusal', 'stop_max_tokens', 'invalid_json', 'out_of_range', 'timeout', 'api_error'])

    # 8. Gemini stub: argv, cwd, last-valid-JSON extraction
    with tempfile.TemporaryDirectory() as td:
        cap = {}
        def _gem_run(cmd, cwd=None, **kw):
            cap['cmd'], cap['cwd'] = cmd, cwd
            noisy = 'thinking...\n{"bad": 1}\n' + json.dumps({'direction': 'down', 'confidence': 55, 'day_size': 'smaller', 'reason': 'ok', 'drivers': ['a']}) + '\ndone.'
            return type('R', (), {'returncode': 0, 'stdout': noisy})()
        rg = call_gemini('SYS', 'USR', runner=_gem_run, agy_cwd=td)
        chk('gemini_stub_argv_cwd_last_json', rg['status'] == 'ok' and rg['parsed']['direction'] == 'down' and cap['cwd'] == td and cap['cmd'][0] == AGY_BIN and '--model' in cap['cmd'])

    # 6. On-time boundaries, weekend, one-read, two-attempt, --test
    bounds = [
        (datetime.datetime(2026, 12, 10, 8, 54, 59, tzinfo=ET), 'morning', False),
        (datetime.datetime(2026, 12, 10, 8, 55, 0, tzinfo=ET), 'morning', True),
        (datetime.datetime(2026, 12, 10, 9, 29, 0, tzinfo=ET), 'morning', True),
        (datetime.datetime(2026, 12, 10, 9, 29, 1, tzinfo=ET), 'morning', False),
        (datetime.datetime(2026, 12, 10, 12, 24, 59, tzinfo=ET), 'midday', False),
        (datetime.datetime(2026, 12, 10, 12, 25, 0, tzinfo=ET), 'midday', True),
        (datetime.datetime(2026, 12, 10, 12, 59, 0, tzinfo=ET), 'midday', True),
        (datetime.datetime(2026, 12, 10, 12, 59, 1, tzinfo=ET), 'midday', False),
        (datetime.datetime(2026, 12, 12, 9, 0, 0, tzinfo=ET), 'morning', False),
    ]
    chk('ontime_boundaries_and_weekend', all(is_on_time(sl, dt) == exp for dt, sl, exp in bounds))

    with tempfile.TemporaryDirectory() as td:
        rp = os.path.join(td, 'reads.jsonl')
        t_m = datetime.datetime(2026, 12, 10, 9, 0, tzinfo=ET)
        append_read_record(rp, {'date': '2026-12-10', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'timeout'})
        ok2, att2, _ = check_read_eligibility(rp, '2026-12-10', 'morning', 'claude', t_m, False)
        append_read_record(rp, {'date': '2026-12-10', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'api_error'})
        ok3, _, _ = check_read_eligibility(rp, '2026-12-10', 'morning', 'claude', t_m, False)
        append_read_record(rp, {'date': '2026-12-10', 'slot': 'morning', 'reader': 'gemini', 'test': False, 'on_time': True, 'status': 'ok'})
        okg, _, _ = check_read_eligibility(rp, '2026-12-10', 'morning', 'gemini', t_m, False)
        ok_t, _, _ = check_read_eligibility(rp, '2026-12-10', 'morning', 'gemini', t_m, True)
        chk('read_rules_one_ok_two_attempts_test', ok2 and att2 == 2 and (not ok3) and (not okg) and ok_t)

    # 9. Scoring on synthetic bars
    sd_df = _make_synth_bars([('2026-12-07', 'NQZ26', 390), ('2026-12-08', 'NQZ26', 390), ('2026-12-09', 'NQZ26', 200)], base_px=20000.0)
    # Remove 13:00 bar on 2026-12-08 (still 389 bars -> full session, but missing 13:00!)
    sd_df = sd_df[~((sd_df['ts'] == datetime.datetime(2026, 12, 8, 13, 0)))]
    s_reads = [
        {'date': '2026-12-07', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'ok', 'direction': 'up', 'confidence': 60, 'day_size': 'normal', 'adr20': 50.0},
        {'date': '2026-12-07', 'slot': 'midday', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'ok', 'direction': 'down', 'confidence': 60, 'day_size': 'normal'},
        {'date': '2026-12-08', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'ok', 'direction': 'none', 'confidence': 50, 'day_size': 'normal', 'adr20': 50.0},
        {'date': '2026-12-08', 'slot': 'midday', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'ok', 'direction': 'up', 'confidence': 65, 'day_size': 'normal'},
        {'date': '2026-12-09', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': True, 'status': 'ok', 'direction': 'up', 'confidence': 65, 'day_size': 'normal', 'adr20': 50.0},
        {'date': '2026-12-07', 'slot': 'morning', 'reader': 'claude', 'test': True, 'on_time': True, 'status': 'ok', 'direction': 'up', 'confidence': 90, 'day_size': 'normal'},
        {'date': '2026-12-07', 'slot': 'morning', 'reader': 'claude', 'test': False, 'on_time': False, 'status': 'ok', 'direction': 'up', 'confidence': 90, 'day_size': 'normal'},
    ]
    b1 = score_reads(s_reads, sd_df, datetime.datetime(2026, 12, 10, 9, 0, tzinfo=ET))
    b2 = score_reads(s_reads, sd_df, datetime.datetime(2026, 12, 10, 9, 0, tzinfo=ET))
    ct = [t for t in b1['trades'] if t['reader'] == 'claude']
    t0_net_ok = abs(ct[0]['net_usd'] - LA.net_usd(ct[0]['gross_pts'], 1, LA.SLIP_BASE)) < 1e-9 and abs(ct[0]['net_usd_stress'] - LA.net_usd(ct[0]['gross_pts'], 1, LA.SLIP_STRESS)) < 1e-9
    chk('scoring_trades_drops_net_usd_idempotent', len(ct) == 2 and t0_net_ok and ct[0]['mae_pts'] >= 0 and b1['readers']['claude']['dropped'] == 2 and b1['readers']['claude']['none'] == 1 and b1['trades'] == b2['trades'])

    # 10. Permutation tests & Holm
    rng_t = np.random.default_rng(1)
    m_sk = rng_t.normal(0.0, 20.0, size=(40, 2))
    c_sk = np.where(m_sk >= 0, 1, -1)
    _, p_sk = dir_permutation_test(c_sk, m_sk, n_perm=1000)
    m_rise = np.full((40, 2), 20.0)
    c_al = np.ones((40, 2))
    _, p_al = dir_permutation_test(c_al, m_rise, n_perm=1000)
    _, p_sz = size_permutation_test(['larger'] * 12 + ['smaller'] * 12, [1.5] * 12 + [0.6] * 12, n_perm=1000)
    hm = holm_adjust({'a': 0.01, 'b': 0.03, 'c': 0.02, 'd': 0.5}, alpha=0.05)
    chk('permutation_skill_always_long_size_holm', p_sk < 0.01 and p_al > 0.5 and p_sz < 0.01 and hm['a'][1] and not hm['c'][1] and not hm['b'][1])

    passed = sum(1 for _, ok in checks if ok)
    print(f'selftest {passed}/{len(checks)}')
    return 0 if passed == len(checks) else 1


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: llm_day_read.py <selftest|snapshot|brief|read|score|verdict>')
    stage = sys.argv[1]
    now = datetime.datetime.now(ET)
    if stage == 'selftest':
        sys.exit(run_selftest())
    if stage == 'snapshot':
        snapshot(now)
    elif stage == 'brief':
        slot = sys.argv[2] if len(sys.argv) > 2 else 'morning'
        stage_brief(slot, now)
    elif stage == 'read':
        slot = sys.argv[2] if len(sys.argv) > 2 else 'morning'
        reader = 'both'
        test_flag = '--test' in sys.argv[3:]
        if '--reader' in sys.argv[3:]:
            idx = sys.argv.index('--reader')
            reader = sys.argv[idx + 1]
        stage_read(slot, reader, test_flag, now)
    elif stage == 'score':
        stage_score(now)
    elif stage == 'verdict':
        stage_verdict(now)
    else:
        sys.exit(f'unknown stage: {stage}')


if __name__ == '__main__':
    main()
