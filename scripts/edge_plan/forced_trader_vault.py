"""Row 404, Amendment 2: ONE vault look (2010-03-11..2016-09-08) for forced-trader ideas 1 (vol-control buy-back), 3 (buyback blackout), 5 (bounce after a big down close).
The user 2026-12-08 about 18:55 ET: "Do them". Prereg docs/FORCED_TRADER_FIVE_PREREG_20261208.md (Amendment 2). Holm over 3, one-sided.
Stages: check (the same code path on 2016-09-09..2025-05-16, outcomes already read by looks 1104 / 1101; writes this file's hash) | vault --user-go "<words>" (ONCE).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/forced_trader_vault.py check|vault --user-go "Do them" """
import hashlib, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402   load(root, lo, hi, vault)
import forced_trader_five as F  # noqa: E402   win, q_pairs, episodes, turn, opexq, p1, boot_q
import margin_call_morning as MCM  # noqa: E402   daily(B, lo): the row-403 trigger
VC, H, MP = F.VC, F.H, F.MP
OUT = F.OUT; FAMILY = 'forced_trader_five_20261208'
WIN = dict(check=('2016-09-09', '2025-05-16'), vault=('2010-03-11', '2016-09-08'))
CAL = dict(check='earnings_calendar.json', vault='earnings_calendar_vault.json')


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]


def load(which):
    a, b = WIN[which]; v = which == 'vault'
    Bn = L.load('NQ', a, b, vault=v); Be = L.load('ES', a, b, vault=v)
    for B in (Bn, Be):
        B['clock'] = B.et + 1
    return Bn, Be


def blackout(days, calfile):
    E = json.load(open(os.path.join(OUT, calfile))); nb = np.zeros(len(days), int)
    for co, qs in E.items():
        inb = np.zeros(len(days), bool)
        for q in qs:
            a = pd.Timestamp(q['period_end']) - pd.Timedelta(days=14); j = days.searchsorted(pd.Timestamp(q['earnings']), 'right')
            inb |= (days >= a) & (days <= days[min(j, len(days) - 1)])
        nb += inb
    return pd.Series(nb, index=days)


def analyse(which):
    Bn, Be = load(which); lo = pd.Timestamp(WIN[which][0]); A = MP.adr20_table(Bn); rng = np.random.default_rng(VC.SEED)
    T = pd.DataFrame({nm: F.win(Bn, A, a, b) for nm, a, b in (('h15', 900, 959), ('h1500', 900, 949), ('last10', 950, 959), ('rth', 570, 959), ('open30', 570, 599))})
    T['adr'] = T.index.map(A).astype(float); T = T[np.isfinite(T.adr)]; days = T.index; half = days[len(days) // 2]; res = dict(window=WIN[which], sessions=len(T))
    # Idea 1: shocks from the row-400 code on this window's ES closes; buy-back days s+21..s+23
    E = VC.es_table(H.es_daily(Be), lo=lo); E.index = pd.to_datetime(E.trade_date); sh = E.trig.reindex(days).fillna(False).astype(bool).to_numpy(); epi = E.episode.reindex(days).fillna(0).to_numpy().astype(int)
    bb = np.zeros(len(T), bool); bep = np.zeros(len(T), int)
    for i in np.flatnonzero(sh):
        bb[i + 21:i + 24] = True; bep[i + 21:i + 24] = epi[i]
    x = T.h15.to_numpy(); m = np.isfinite(x); ev, base = x[bb & m], x[~bb & m]; obs = ev.mean() - base.mean(); bd = VC.boot_diff(ev, bep[bb & m], base, rng)
    res['idea1'] = dict(shocks=int(sh.sum()), days=int((bb & m).sum()), buyback=round(float(ev.mean()), 4), other=round(float(base.mean()), 4), diff=round(float(obs), 4), usd=F.USD(obs), p=F.p1(bd, obs, 1),
                        ci90=[round(float(np.percentile(bd, 5)), 4), round(float(np.percentile(bd, 95)), 4)],
                        halves=[round(float(x[bb & m & (days < half)].mean() - x[~bb & m & (days < half)].mean()), 4), round(float(x[bb & m & (days >= half)].mean() - x[~bb & m & (days >= half)].mean()), 4)],
                        described={w: [round(float(np.nanmean(T[w][bb])), 4), round(float(np.nanmean(T[w][~bb])), 4)] for w in ('h1500', 'last10')})
    # Idea 3: real earnings dates; HIGH 4+ names in blackout vs LOW 0-1, paired within quarter
    T['nb'] = blackout(days, CAL[which]); T['month_turn'] = F.turn(days); T['opex_q'] = F.opexq(days)

    def i3(TT):
        qp = F.q_pairs(TT); v = np.array([p[1] for p in qp]); bq = F.boot_q(v, rng)
        return dict(quarters=len(v), diff=round(float(v.mean()), 4), usd=F.USD(v.mean()), p=F.p1(bq, v.mean(), -1), ci90=[round(float(np.percentile(bq, 5)), 4), round(float(np.percentile(bq, 95)), 4)],
                    halves=[round(float(v[:len(v) // 2].mean()), 4), round(float(v[len(v) // 2:].mean()), 4)])
    res['idea3'] = dict(i3(T), days_by_n={int(k): int(v) for k, v in T.nb.value_counts().sort_index().items()}, excl_turn_opex=i3(T[~T.month_turn & ~T.opex_q]))
    # Idea 5: row-403 trigger, next session's 09:30-09:59
    g = MCM.daily(Bn, lo=lo); nxt = T.open30.reindex(g.index).shift(-1)  # next session in g's own order
    y = nxt.to_numpy(); t = g.trig.to_numpy() & np.isfinite(y); o = ~g.trig.to_numpy() & np.isfinite(y) & (g.index >= lo); ep = g.ep.to_numpy()
    obs5 = y[t].mean() - y[o].mean(); bd5 = VC.boot_diff(y[t], ep[t], y[o], rng); gi = g.index
    res['idea5'] = dict(triggers=int(t.sum()), episodes=int(len(np.unique(ep[t]))), trig=round(float(y[t].mean()), 4), other=round(float(y[o].mean()), 4), diff=round(float(obs5), 4), usd=F.USD(obs5), p=F.p1(bd5, obs5, 1),
                        ci90=[round(float(np.percentile(bd5, 5)), 4), round(float(np.percentile(bd5, 95)), 4)],
                        halves=[round(float(y[t & (gi < half)].mean() - y[o & (gi < half)].mean()), 4), round(float(y[t & (gi >= half)].mean() - y[o & (gi >= half)].mean()), 4)])
    o_ = sorted(((k, res[k]['p']) for k in ('idea1', 'idea3', 'idea5')), key=lambda z: z[1])
    for i, (k, p) in enumerate(o_):
        res[k]['p_holm'] = round(min(1.0, max(o_[j][1] * (3 - j) for j in range(i + 1))), 4)
    for k, sgn in (('idea1', 1), ('idea3', -1), ('idea5', 1)):
        r = res[k]; ok_h = all(h * sgn > 0 for h in r['halves'])
        r['verdict'] = 'HELD ON 2010-2016' if (r['p_holm'] < 0.05 and ok_h) else ('RIGHT WAY, NOT CLEAR' if r['diff'] * sgn > 0 else 'NOT SHOWN')
    return res


def check():
    mk = os.path.join(OUT, 'vault_check_look.txt')
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ/ES 1-min (already read by looks 1104 / 1101)', kind='EXPLORE', tests=0, script='scripts/edge_plan/forced_trader_vault.py',
                             prereg='docs/FORCED_TRADER_FIVE_PREREG_20261208.md (Amendment 2)', ref='forced trader vault check 20261208', label='Row 404 vault check (cv-111): the vault code path end to end on 2016-2025', notes={'in_sample': True}))
        assert lk is not None; open(mk, 'w').write(str(lk))
    res = analyse('check'); res['hash'] = file_hash(); res['look'] = open(mk).read().strip()
    json.dump(res, open(os.path.join(OUT, 'vault_check.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def vault(user_go):
    rp, lk, ck = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'vault_look.txt'), os.path.join(OUT, 'vault_check.json')
    if os.path.exists(rp):
        sys.exit('already spent: ' + rp)
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash():
        sys.exit('refused: run the check stage on this exact file first (cv-111)')
    if not os.path.exists(lk):
        look = L.log_look(dict(family=FAMILY, dataWindow='2010-03-11..2016-09-08 NQ/ES 1-min (vault)', kind='EXPLORE', tests=3, script='scripts/edge_plan/forced_trader_vault.py', prereg='docs/FORCED_TRADER_FIVE_PREREG_20261208.md (Amendment 2)',
                               ref='forced trader vault 20261208', label='Row 404: ideas 1, 3, 5 on the 2010-2016 vault, ONE look, Holm over 3', notes={'user_go': user_go, 'vault': True}, claimSlug='forced_trader_five_20261208'))
        assert look is not None; open(lk, 'w').write(str(look))
    print('look', open(lk).read().strip(), flush=True)
    res = analyse('vault'); res.update(look=open(lk).read().strip(), user_go=user_go); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    st = sys.argv[1]
    if st == 'vault':
        vault(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    else:
        check()
