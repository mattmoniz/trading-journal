"""Blind reliability audit clips (docs/CLIP_AUDIT_PREREG_20261116.md; Hydrogen High design 2026-11-16): 20 unique price / date / symbol-stripped 500V chart clips from the EXPLORE bars (<= 2025-05-16), 10 vertically mirrored copies, 5 duplicates, all with shuffled UUID names.
Each clip shows the session so far UP TO the capture time only (bars that CLOSED at or before it), the session's volume-at-price profile with POC / VAH / VAL, the prior day's POC / VAH / VAL (dashed), the RTH open (dotted), and a strip of seconds-per-bar; the y axis is points relative to the last close, never a price; no date, symbol or clock.
Outputs under scratch/clip_audit_20261116/: clips/<uuid>.png (35), key.json (uuid -> date, slot, flip, duplicate_of; NEVER shown to a reader), baseline.json (60-minute range rank per original, the frozen 3-number-baseline input), user_sheet.pdf (the 20 originals, shuffled, numbered 1-20).
Usage: python3 scripts/clip_audit/make_clips.py"""
import os, sys, json, uuid, random, datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.ticker
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = os.path.join(ROOT, 'scratch', 'volbars500_full_20261028')
OUT = os.path.join(ROOT, 'scratch', 'clip_audit_20261116'); CL = os.path.join(OUT, 'clips'); os.makedirs(CL, exist_ok=True)
SLOTS = [19, 20, 0, 3, 7, 10, 13]                      # ET hours of the seven fixed capture clocks
sec_of = lambda h: ((h - 18) % 24) * 3600               # seconds after 18:00 ET of the previous calendar day
dates = sorted(f[:10] for f in os.listdir(SRC) if f.endswith('.bars.tsv') and '2023-06-01' <= f[:10] <= '2025-05-16')
rng = random.Random(20261116)

def load(d):
    b = np.loadtxt(os.path.join(SRC, d + '.bars.tsv'), delimiter='\t', usecols=(0, 1, 2, 3, 4, 5, 6), ndmin=2)    # idx start end o h l c
    v = np.loadtxt(os.path.join(SRC, d + '.vap.tsv'), delimiter='\t', usecols=(0, 1, 2), ndmin=2)                 # bar idx, price, vol
    return b, v

def profile(v, idx_max):
    m = v[v[:, 0] <= idx_max]; px, inv = np.unique(m[:, 1], return_inverse=True); vol = np.bincount(inv, weights=m[:, 2]); return px, vol

def value_area(px, vol):
    if len(px) == 0: return None
    poc = int(np.argmax(vol)); lo = hi = poc; acc = vol[poc]; tot = vol.sum()
    while acc < 0.7 * tot and (lo > 0 or hi < len(px) - 1):
        up = vol[hi + 1] if hi + 1 < len(px) else -1; dn = vol[lo - 1] if lo - 1 >= 0 else -1
        if up == dn: hi += 1; lo -= 1; acc += max(up, 0) + max(dn, 0)
        elif up > dn: hi += 1; acc += up
        else: lo -= 1; acc += dn
        lo = max(lo, 0); hi = min(hi, len(px) - 1)
    return float(px[poc]), float(px[hi]), float(px[lo])      # POC, VAH, VAL

def render(path, b, v, cut_sec, prior, flip):
    done = b[b[:, 2] <= cut_sec]
    if len(done) < 8: return False
    idx_max = int(done[-1, 0]); px, vol = profile(v, idx_max); va = value_area(px, vol)
    s = -1.0 if flip else 1.0                                  # vertical mirror: negate every price
    last = s * done[-1, 6]; sh = done[-300:]                    # show the last 300 bars of the session so far
    O, H, L, C = s * sh[:, 3] - last, (s * sh[:, 4] if not flip else -sh[:, 5]) - last, (s * sh[:, 5] if not flip else -sh[:, 4]) - last, s * sh[:, 6] - last
    dur = np.maximum(sh[:, 2] - sh[:, 1], 0.5)
    fig = plt.figure(figsize=(6.4, 6.2), dpi=100); gs = fig.add_gridspec(3, 2, width_ratios=[5, 1.3], height_ratios=[2.6, 4, 1], hspace=0.12, wspace=0.03)
    ah = fig.add_subplot(gs[0, 0]); ax = fig.add_subplot(gs[1, 0]); ap = fig.add_subplot(gs[1, 1], sharey=ax); ad = fig.add_subplot(gs[2, 0], sharex=ax)
    x = np.arange(len(sh))
    for i in x:
        up = C[i] >= O[i]; col = '#16a34a' if up else '#dc2626'; ax.plot([i, i], [L[i], H[i]], color=col, lw=0.8); ax.plot([i, i], [O[i], C[i]], color=col, lw=2.4)
    pxs = s * px - last; ap.barh(pxs, vol, height=0.25, color='#64748b')
    if va:
        for val, ls, lw in ((va[0], '-', 1.2), (va[1], '-', 0.9), (va[2], '-', 0.9)):
            y = s * val - last; ax.axhline(y, color='#2563eb', ls=ls, lw=lw, alpha=0.85); ap.axhline(y, color='#2563eb', ls=ls, lw=lw, alpha=0.85)
    lo_y, hi_y = float(L.min()), float(H.max()); pad = max(0.12 * (hi_y - lo_y), 4.0); lo_y -= pad; hi_y += pad; ax.set_ylim(lo_y, hi_y)
    if prior and prior['lv']:
        for n_val, val in enumerate(prior['lv']):
            y = s * val - last
            if lo_y <= y <= hi_y: ax.axhline(y, color='#a855f7', ls='--', lw=0.9, alpha=0.8)
            elif n_val == 0: ax.text(len(sh) * 0.02, hi_y - pad * 0.4 if y > hi_y else lo_y + pad * 0.4, ('prior day value %+.0f pts' % y), fontsize=6, color='#a855f7', va='top' if y > hi_y else 'bottom')   # a prior-day level outside the view is only noted, never drawn
    rth = np.where(sh[:, 2] >= 55800)[0]
    if len(rth) and sh[0, 2] < 55800 <= sh[-1, 2]: ax.axvline(rth[0], color='#f59e0b', ls=':', lw=1.2)
    hb = []                                              # 4-hour bars anchored at 18:00 ET: the previous sessions in full, the current one only with bars that had closed
    for pb_ in prior['hist']:
        for k in range(6):
            m = pb_[(pb_[:, 1] // 14400) == k]
            if len(m): hb.append((m[0, 3], m[:, 4].max(), m[:, 5].min(), m[-1, 6]))
    for k in range(6):
        m = done[(done[:, 1] // 14400) == k]
        if len(m): hb.append((m[0, 3], m[:, 4].max(), m[:, 5].min(), m[-1, 6]))
    hb = np.array(hb[-30:]); hO, hH, hL, hC = s * hb[:, 0] - last, (s * hb[:, 1] if not flip else -hb[:, 2]) - last, (s * hb[:, 2] if not flip else -hb[:, 1]) - last, s * hb[:, 3] - last
    for i in range(len(hb)):
        col = '#16a34a' if hC[i] >= hO[i] else '#dc2626'; ah.plot([i, i], [hL[i], hH[i]], color=col, lw=0.9); ah.plot([i, i], [hO[i], hC[i]], color=col, lw=3.2)
    ah.axhline(0, color='#64748b', ls=':', lw=0.8); ah.set_xlim(-1, len(hb) + 3); ah.tick_params(labelbottom=False, labelsize=7); ah.set_ylabel('4-hour bars, points from last close', fontsize=6.5); ah.grid(alpha=0.15)
    LV = [(prior['pdh'], 'PDH'), (prior['pdl'], 'PDL'), (prior['h5'], '5D H'), (prior['l5'], '5D L'), (float(done[:, 4].max()), 'SESS H'), (float(done[:, 5].min()), 'SESS L')]   # levels known at the capture time, nothing from the future
    if cut_sec >= 55800: on = b[b[:, 2] <= 55800]; LV += [(float(on[:, 4].max()), 'ON H'), (float(on[:, 5].min()), 'ON L')] if len(on) else []
    up_n, dn_n, inv, invh = [], [], [], []
    for val, tag in LV:
        v2, t2 = (-val, {'PDH': 'PDL', 'PDL': 'PDH', '5D H': '5D L', '5D L': '5D H', 'SESS H': 'SESS L', 'SESS L': 'SESS H', 'ON H': 'ON L', 'ON L': 'ON H'}[tag]) if flip else (val, tag)
        y = v2 - last
        if lo_y <= y <= hi_y: ax.axhline(y, color='#6b7280', ls='-.', lw=0.6, alpha=0.8); inv.append((y, t2))
        elif y > hi_y: up_n.append('%s +%.0f' % (t2, y))
        else: dn_n.append('%s %.0f' % (t2, y))
        hlo, hhi = float(hL.min()), float(hH.max())
        if hlo <= y <= hhi: ah.axhline(y, color='#6b7280', ls='-.', lw=0.6, alpha=0.7); invh.append((y, t2))
    for k, (y, t) in enumerate(sorted(inv)): ax.text(2 + (k % 6) * (len(sh) / 7.0), y, t, fontsize=5.5, va='bottom', color='#374151', bbox=dict(fc='white', ec='none', alpha=0.7, pad=0.4))   # tags staggered along x so nearby levels never overlap
    for k, (y, t) in enumerate(sorted(invh)): ah.text(0.5 + (k % 6) * (len(hb) / 7.0), y, t, fontsize=5.5, va='bottom', color='#374151', bbox=dict(fc='white', ec='none', alpha=0.7, pad=0.4))
    if up_n: ax.text(len(sh) + 1.2, hi_y, 'above view:\n' + '\n'.join(up_n), fontsize=5.5, va='top', color='#374151')
    if dn_n: ax.text(len(sh) + 1.2, lo_y, 'below view:\n' + '\n'.join(dn_n), fontsize=5.5, va='bottom', color='#374151')
    ad.bar(x, dur, color='#94a3b8', width=0.9); ad.set_yscale('log'); ad.yaxis.set_major_formatter(matplotlib.ticker.ScalarFormatter()); ad.tick_params(axis='y', which='minor', labelleft=False)
    ax.set_xlim(-1, len(sh) + 9); ax.tick_params(labelbottom=False, labelsize=7); ap.tick_params(labelleft=False, labelbottom=False); ad.tick_params(labelsize=6)
    ax.set_ylabel('points from the last close', fontsize=7); ad.set_ylabel('sec / bar', fontsize=6)
    for a in (ax, ap, ad): a.grid(alpha=0.15)
    fig.savefig(path, facecolor='white'); plt.close(fig); return True

def r60(b, cut_sec):
    w = b[(b[:, 2] <= cut_sec) & (b[:, 2] > cut_sec - 3600)]; return float(w[:, 4].max() - w[:, 5].min()) if len(w) >= 5 else None

def midrank(v, arr): a = np.asarray(arr); return float(((a < v).sum() + 0.5 * (a == v).sum()) / len(a))

picked, used = [], set()
for k in range(20):
    h = SLOTS[k % 7]
    while True:
        d = rng.choice(dates)
        if d in used: continue
        i = dates.index(d)
        if i < 62: continue
        b, v = load(d); cut = sec_of(h)
        if len(b[b[:, 2] <= cut]) >= 30: used.add(d); picked.append((d, h, i, b, v, cut)); break
orig = []; key = {}; baseline = {}
for d, h, i, b, v, cut in picked:
    pb, pv = load(dates[i - 1]); ppx, pvol = profile(pv, int(pb[-1, 0])); hist = [load(dates[j])[0] for j in range(i - 6, i)]; prior = {'lv': value_area(ppx, pvol), 'hist': hist, 'pdh': float(pb[:, 4].max()), 'pdl': float(pb[:, 5].min()), 'h5': float(max(h_[:, 4].max() for h_ in hist[-5:])), 'l5': float(min(h_[:, 5].min() for h_ in hist[-5:]))}
    u = uuid.uuid4().hex[:12]; path = os.path.join(CL, u + '.png')
    if not render(path, b, v, cut, prior, False): raise SystemExit('render failed ' + d)
    ref = [r60(load(dates[j])[0], cut) for j in range(i - 60, i)]; ref = [r for r in ref if r is not None]; me = r60(b, cut)
    key[u] = {'date': d, 'slot_et_hour': h, 'flip': False, 'duplicate_of': None}; baseline[u] = {'range60': me, 'range60_rank': midrank(me, ref) if me is not None and len(ref) >= 20 else None}
    orig.append((u, d, h, i, b, v, cut, prior))
for u, d, h, i, b, v, cut, prior in rng.sample(orig, 10):      # 10 vertical mirror flips
    f = uuid.uuid4().hex[:12]; render(os.path.join(CL, f + '.png'), b, v, cut, prior, True); key[f] = {'date': d, 'slot_et_hour': h, 'flip': True, 'duplicate_of': u}
for u, d, h, i, b, v, cut, prior in rng.sample(orig, 5):       # 5 identical duplicates under new names
    f = uuid.uuid4().hex[:12]; render(os.path.join(CL, f + '.png'), b, v, cut, prior, False); key[f] = {'date': d, 'slot_et_hour': h, 'flip': False, 'duplicate_of': u}
json.dump(key, open(os.path.join(OUT, 'key.json'), 'w'), indent=1); json.dump(baseline, open(os.path.join(OUT, 'baseline.json'), 'w'), indent=1)
order = [o[0] for o in orig]; rng.shuffle(order); json.dump({str(n + 1): u for n, u in enumerate(order)}, open(os.path.join(OUT, 'user_sheet_order.json'), 'w'), indent=1)
with PdfPages(os.path.join(OUT, 'user_sheet.pdf')) as pdf:
    for n, u in enumerate(order):
        fig = plt.figure(figsize=(6.4, 4.5), dpi=100); fig.text(0.5, 0.965, f'Clip {n + 1} of 20', ha='center', fontsize=13, weight='bold'); img = plt.imread(os.path.join(CL, u + '.png')); ax = fig.add_axes([0, 0, 1, 0.93]); ax.imshow(img); ax.axis('off'); pdf.savefig(fig); plt.close(fig)
print('clips', len(os.listdir(CL)), '| originals 20, flips 10, duplicates 5 | sheet order saved')
