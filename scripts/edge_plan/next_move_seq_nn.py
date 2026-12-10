"""Row 429, learner B: a small sequence neural net (CPU PyTorch). FROZEN spec: docs/NEXT_MOVE_SEQUENCE_MODEL_PREREG_20261209.md (plan + addenda 1-3). Learner A, the data cache, labels, calibration,
tau, fires / one position at a time, trade walk, costs, day-block null, Holm and verdict are IMPORTED from next_move_seq.py (hr-022): only the learner is new here.
Input of a sample (bar t): the same 64 bars x 5 features as learner A (next_move_seq.windows()), each bar's NaN -> 0 (after fixed centering) plus a 0/1 missing mask per feature (10 channels), and the
time of day (sin / cos, 2 harmonics of the 23-hour session) and day of week of bar t. Output: 3-class logits (up first / down first / no move), cross-entropy.
ARCHITECTURE (fixed before any result; every size chosen small because the signal-to-noise is tiny; 25,183 parameters, < 50k): 3 residual dilated 1D conv blocks (32 channels, kernel 5, dilations
1 / 2 / 4, GroupNorm(1), GELU: a receptive field of 29 bars, the local pattern reader) -> learned position embedding -> ONE pre-norm transformer encoder layer (d 32, 2 heads, ff 64, no dropout inside it: CPU bernoulli on the 64x64 attention maps was 38% of the step time; weight decay + early stopping regularise:
lets any bar attend to any other of the 64) -> [mean pool over bars, the last bar's vector, time-of-day sin/cos, day-of-week embedding(4)] -> Linear 32 + GELU + dropout 0.1 -> Linear 3.
Reason: conv = cheap local shape detector, one attention layer = the 'next-token' flavour of the user's analogy, a pooled head = low capacity so it cannot memorise 300k noisy samples.
TRAINING: AdamW lr 1e-3, weight decay 1e-2, batch 512, <= 15 epochs, early stopping (patience 3 epochs, best-val-CE weights restored) on the SAME last-15%-of-training-days split learner A uses
(never on calibration or test), seed SEED set at the start of every fold, 8 CPU threads, deterministic algorithms.
Stages (argv[1]):  selftest | repro  (reruns learner A's 4h cell through the refactored code and compares with result_learner_A.json) | timing  (random labels, no outcome read) | run (logs a NEW look; DO NOT run without go).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/next_move_seq_nn.py <stage>"""
import copy
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import next_move_seq as A  # noqa: E402  (data cache, labels, calibration, fires, trades, null, Holm: ONE implementation, hr-022)
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
import torch.nn.functional as Fn  # noqa: E402
from torch.utils.data import BatchSampler, DataLoader, Dataset, RandomSampler, SequentialSampler  # noqa: E402

W, NF, SEED, OUTD = A.W, A.NF, A.SEED, A.OUTD
NIN, CH = 2 * NF, 32                                       # input channels: 5 features + 5 missing masks; conv / transformer width
BATCH, MAX_EPOCHS, PATIENCE, LR, WD, THREADS, CLIP = 512, 15, 3, 1e-3, 1e-2, 8, 6.0
CENTER = np.array([0.0, 1.0, 0.5, 0.0, 0.0], np.float32)  # fixed (not data-derived) centering: range / ATR ~ 1, close position ~ 0.5; then clipped to +-CLIP (AMBIG: heavy tails, see report)
SESSION_MIN = 1380.0                                       # 18:00 -> 17:00 ET, the phase of the time-of-day encoding
LOOK_LABEL = ('Row 429 learner B (small sequence net, 1D-CNN + 1 transformer layer) walk-forward 2017-2020: 5 timeframes (4h, 1h, 15m, 1m, 500V), 3-class next move, tau = top-5% calibration '
              'confidence, pooled test fires net $ > 0, Holm at 0.10 over the family of 10 (5 here)')
torch.set_num_threads(THREADS)


class SeqNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.convs = nn.ModuleList([nn.Conv1d(NIN if k == 0 else CH, CH, 5, dilation=d, padding=2 * d) for k, d in enumerate((1, 2, 4))]); self.norms = nn.ModuleList([nn.GroupNorm(1, CH) for _ in range(3)])
        self.pos = nn.Parameter(torch.randn(1, W, CH) * 0.02)
        self.enc = nn.TransformerEncoderLayer(CH, 2, 64, dropout=0.0, activation='gelu', batch_first=True, norm_first=True)
        self.dow = nn.Embedding(7, 4); self.head = nn.Sequential(nn.Linear(2 * CH + 4 + 4, 32), nn.GELU(), nn.Dropout(0.1), nn.Linear(32, 3))

    def trunk(self, x):
        """x [B, W, NIN] -> [B, 2 CH] (mean pool, last bar). Split out of forward (row 432 joins its context at the head); the arithmetic is unchanged."""
        h = x.transpose(1, 2)
        for k, (cv, nm) in enumerate(zip(self.convs, self.norms)):
            z = Fn.gelu(nm(cv(h))); h = z if k == 0 else h + z
        h = self.enc(h.transpose(1, 2) + self.pos)
        return torch.cat([h.mean(1), h[:, -1]], 1)

    def forward(self, x, tod, dow):
        """x [B, W, NIN] (oldest bar first), tod [B, 4], dow [B] long -> logits [B, 3]. Only the 64 past bars and bar t's clock enter."""
        return self.head(torch.cat([self.trunk(x), tod, self.dow(dow)], 1))


def n_params(m):
    return int(sum(p.numel() for p in m.parameters()))


def make_inputs(win, m_end, dm):
    """numpy window [n, W, NF] (NaN = missing) + bar-end minute (since the 18:00 open) + trade-date ordinal -> (x [n, W, NIN], tod [n, 4], dow [n]) tensors. Centering and clip are fixed constants."""
    nan = np.isnan(win); x = np.clip(np.where(nan, 0.0, win - CENTER), -CLIP, CLIP).astype(np.float32); x[nan] = 0.0
    ph = 2 * np.pi * np.asarray(m_end, np.float64) / SESSION_MIN; tod = np.stack([np.sin(ph), np.cos(ph), np.sin(2 * ph), np.cos(2 * ph)], 1).astype(np.float32)
    return torch.from_numpy(np.concatenate([x, nan.astype(np.float32)], 2)), torch.from_numpy(tod), torch.from_numpy(((np.asarray(dm, np.int64) + 3) % 7))


class WindowSet(Dataset):
    """Batches of samples built on the fly from the per-bar feature matrix F (never a materialised [n, 64, 6] tensor): __getitem__ takes a LIST of positions (BatchSampler, batch_size=None)."""
    def __init__(self, B, idx, y=None):
        self.F, self.m_end, self.dm, self.idx, self.y = B['F'], B['m_end'], B['dm'], np.asarray(idx), y; self.o = np.arange(-W + 1, 1)

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, pos):
        ii = self.idx[np.asarray(pos)]; x, tod, dow = make_inputs(self.F[ii[:, None] + self.o], self.m_end[ii], self.dm[ii])
        return (x, tod, dow) if self.y is None else (x, tod, dow, torch.from_numpy(np.asarray(self.y[np.asarray(pos)], np.int64)))


def loader(ds, shuffle, seed=0, bs=BATCH):
    smp = RandomSampler(ds, generator=torch.Generator().manual_seed(seed)) if shuffle else SequentialSampler(ds)
    return DataLoader(ds, sampler=BatchSampler(smp, bs, False), batch_size=None, num_workers=0)


@torch.no_grad()
def predict_logits(model, B, idx, bs=4096, ds_fn=None):
    model.eval(); out = [model(*b) for b in loader((ds_fn or WindowSet)(B, idx), False, bs=bs)]
    return torch.cat(out).double().numpy() if out else np.zeros((0, 3))


def softmax_np(z):
    z = z - z.max(1, keepdims=True); e = np.exp(z); return e / e.sum(1, keepdims=True)


def train_net(B, fit, es, yfit, yes, seed=SEED, max_epochs=MAX_EPOCHS, patience=PATIENCE, quiet=True, model_fn=None, ds_fn=None):
    """Fit on `fit`, early-stop on `es` (mean CE; weights of the best epoch restored). Returns (model in eval mode, info). Row 432: `model_fn` / `ds_fn` swap in a net / dataset with extra inputs
    (the dataset yields (*model inputs, y); defaults = row 429's SeqNet / WindowSet)."""
    torch.manual_seed(seed); np.random.seed(seed); model = (model_fn or SeqNet)(); ds_fn = ds_fn or WindowSet; opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD)
    best, best_state, best_ep, bad, hist, tms = np.inf, None, 0, 0, [], []
    for ep in range(1, max_epochs + 1):
        t0 = time.time(); model.train()
        for *inp, y in loader(ds_fn(B, fit, yfit), True, seed=seed * 1000 + ep):
            opt.zero_grad(set_to_none=True); loss = Fn.cross_entropy(model(*inp), y); loss.backward(); nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        v = float(Fn.cross_entropy(torch.from_numpy(predict_logits(model, B, es, ds_fn=ds_fn)), torch.from_numpy(np.asarray(yes, np.int64))).item()); hist.append(v); tms.append(time.time() - t0)
        if not quiet:
            print(f'    epoch {ep} val CE {v:.5f} ({tms[-1]:.1f}s)', flush=True)
        if v < best - 1e-9:
            best, best_ep, bad, best_state = v, ep, 0, copy.deepcopy(model.state_dict())
        else:
            bad += 1
            if bad >= patience:
                break
    model.load_state_dict(best_state); model.eval(); return model, dict(best_iter=best_ep, epochs_run=len(hist), val_ce=hist, best_val_ce=best, epoch_seconds=tms, params=n_params(model))


def nn_learner(B, fit, es, yv, ca, te):
    """Fold learner with learner A's signature (next_move_seq.lgb_learner): -> (P_calib, P_test, info). Probabilities are the softmax of the net; isotonic calibration happens in the shared run_fold."""
    torch.use_deterministic_algorithms(True); model, info = train_net(B, fit, es, yv(fit), yv(es)); return softmax_np(predict_logits(model, B, ca)), softmax_np(predict_logits(model, B, te)), info


# ------------------------------------------------------------------ stage run (a NEW look is logged first; labels of the cells were already written by learner A's run, look 1172)
def run_stage():
    rf = os.path.join(OUTD, 'look_B.json')
    if os.path.exists(rf):
        look = json.load(open(rf))['id']; print(f'reusing learner B look {look} (a rerun after an interruption is not a new look)')
    else:
        look = A.log_look(5, LOOK_LABEL, f'{A.START}..{A.LAST_OK}', script='scripts/edge_plan/next_move_seq_nn.py'); json.dump(dict(id=look), open(rf, 'w'))
    ra = json.load(open(os.path.join(OUTD, 'result_learner_A.json'))); M, S, _ = A.load_minutes(); fl = A.folds(); cells = []
    for name in A.CELLS:
        B = A.load_tf(name)
        if B is None:
            print(f'[{name}] no bars, skipped'); continue
        cells.append(A.run_cell(name, B, M, fl, A.N_PERM, learner=nn_learner)); json.dump(dict(look=look, cells=cells), open(os.path.join(OUTD, 'result_partial_B.json'), 'w'), indent=1, default=float)
    for c in cells:                                        # a cell with no fires / no fold still occupies one of the family's 10 slots (p = 1)
        if 'p_day_block' not in c:
            c['p_day_block'] = 1.0; c['p_imputed_1'] = True
    pa = [c.get('p_day_block', 1.0) for c in ra['cells']]; cells = A.holm_and_verdict(cells, pa)
    fam_all = A.V.holm(pa + [c['p_day_block'] for c in cells]); out = dict(look=look, family=A.FAMILY, learner='B (CNN + 1 transformer layer)', params=n_params(SeqNet()), learner_A_look=ra['look'],
        note='holm_p_over_cells_run = Holm over B\'s own 5; holm_p_family = Holm over the counted family of 10 (A\'s 5 p from result_learner_A.json + B\'s 5); PASS uses holm_p_family',
        family_holm_all_10=dict(zip([f'A_{c["cell"]}' for c in ra['cells']] + [f'B_{c["cell"]}' for c in cells], [float(x) for x in fam_all])), cells=cells)
    json.dump(out, open(os.path.join(OUTD, 'result_learner_B.json'), 'w'), indent=1, default=float); print(A.summary_table(cells)); print('family-of-10 Holm-adjusted p:', json.dumps(out['family_holm_all_10']))


# ------------------------------------------------------------------ stage repro: the refactored learner-A code must reproduce learner A's 4h cell exactly
def diff(a, b, path=''):
    """Exact structural comparison (floats compared with ==, NaN == NaN). Returns a list of differing paths."""
    if isinstance(a, dict) and isinstance(b, dict):
        return sum([diff(a[k], b[k], f'{path}/{k}') for k in sorted(set(a) & set(b))], []) + [f'{path}/{k}: only one side' for k in sorted(set(a) ^ set(b))]
    if isinstance(a, list) and isinstance(b, list):
        return [f'{path}: len {len(a)} vs {len(b)}'] if len(a) != len(b) else sum([diff(x, y, f'{path}[{i}]') for i, (x, y) in enumerate(zip(a, b))], [])
    same = (a == b) or (isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b))
    return [] if same else [f'{path}: {a!r} vs {b!r}']


def repro():
    ref = next(c for c in json.load(open(os.path.join(OUTD, 'result_learner_A.json')))['cells'] if c['cell'] == '4h'); B = A.load_tf('4h')
    c = json.loads(json.dumps(A.run_cell('4h', B, None, A.folds(), A.N_PERM), default=float))      # M = None: a label cache mismatch would crash instead of silently recomputing; no new look (same look 1172 data)
    for d in (c, ref):
        for k in ('seconds', 'holm_p_over_cells_run'):
            d.pop(k, None)
        for k in ('holm_lt_010', 'PASS'):
            d['verdict'].pop(k, None)
    bad = diff(c, ref); print(f'4h reproduction vs result_learner_A.json: {"IDENTICAL (every field, exact ==)" if not bad else "DIFFERENT"}; fields compared {len(json.dumps(ref))} chars; fires {c["fires"]} p {c["p_day_block"]}')
    print('\n'.join(bad[:20])); sys.exit(0 if not bad else 1)


# ------------------------------------------------------------------ stage timing: RANDOM labels, features only (no outcome is read)
def timing():
    B = A.load_tf('1m'); fc = A.folds()[2020]; st = A.stride_for(B); v = B['valid']; rank = np.cumsum(v) - 1; tr = A.split_idx(B, fc['train']); tr = tr[(rank[tr] % st) == 0]
    cut = np.quantile(B['dm'][tr], 1 - A.ES_TAIL); fit, es = tr[B['dm'][tr] < cut], tr[B['dm'][tr] >= cut]; te = A.split_idx(B, fc['test']); ca = A.split_idx(B, fc['calib'])
    rg = np.random.default_rng(0); yf, ye = rg.integers(0, 3, len(fit)), rg.integers(0, 3, len(es)); print(f'1m fold 2020 (features only, RANDOM labels): fit {len(fit):,} es {len(es):,} calib {len(ca):,} test {len(te):,} (learner A had fit 280,160 es 49,583 after dropping samples with no path)')
    torch.manual_seed(SEED); model = SeqNet(); opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD); model.train(); t0 = time.time(); nb = 0
    for x, tod, dow, y in loader(WindowSet(B, fit, yf), True, seed=1):
        opt.zero_grad(); Fn.cross_entropy(model(x, tod, dow), y).backward(); opt.step(); nb += 1
    t_train = time.time() - t0; t0 = time.time(); predict_logits(model, B, es); t_es = time.time() - t0; t0 = time.time(); predict_logits(model, B, te[:100_000]); t_inf = (time.time() - t0) / 100_000
    per_fit, per_es = t_train / len(fit), t_es / len(es); print(f'one training epoch {t_train:.1f} s ({nb} batches, {1000 * t_train / nb:.0f} ms/batch); es eval {t_es:.1f} s; inference {1e6 * t_inf:.0f} us/sample')
    ra = json.load(open(os.path.join(OUTD, 'result_learner_A.json')))['cells']; tot = {15: 0.0, 6: 0.0}
    print('\nestimate per cell (learner A fold sizes; epochs worst 15 / typical 6; + learner A\'s own non-learner time as a stand-in for fires / null / stats):')
    for c in ra:
        ns = [f['n'] for f in c['folds']]; row = {}
        for ep in (15, 6):
            row[ep] = sum(ep * (n['fit'] * per_fit + n['es'] * per_es) + (n['calib'] + n['test']) * t_inf for n in ns) + c['seconds']
            tot[ep] += row[ep]
        print(f'  {c["cell"]:>5}: folds {len(ns)}  15 epochs {row[15] / 60:5.1f} min   6 epochs {row[6] / 60:5.1f} min')
    print(f'  TOTAL: 15 epochs {tot[15] / 60:.0f} min, 6 epochs {tot[6] / 60:.0f} min (machine load changes this +-50%)')


# ------------------------------------------------------------------ stage selftest: synthetic only (no market data, no outcome)
def synth_B(n, seed, nan_frac=0.05):
    """A learner-input cache in the real layout (F [n, 5] with NaN in delta / volz, bar-end minute, trade-date ordinal) of pure random numbers."""
    rg = np.random.default_rng(seed); F = rg.normal(0, 1, (n, NF)).astype(np.float32); F[:, 1] = np.abs(F[:, 1]) + 0.5; F[:, 2] = rg.uniform(0, 1, n); F[:, 3] = rg.uniform(-1, 1, n)
    F[rg.random(n) < nan_frac, 3:] = np.nan; return dict(F=F, m_end=rg.uniform(60, 1379, n).astype(np.float32), dm=(14000 + rg.integers(0, 300, n)).astype(np.int32))


def planted(B, idx, noise, seed):
    """Planted pattern on bars t and t-3: up first if ret[t] + ret[t-3] > 1, down first if < -1, else none; `noise` of the labels replaced at random."""
    s = B['F'][idx, 0] + B['F'][idx - 3, 0]; y = np.where(s > 1.0, 0, np.where(s < -1.0, 1, 2)); rg = np.random.default_rng(seed); r = rg.random(len(y)) < noise
    return np.where(r, rg.integers(0, 3, len(y)), y).astype(np.int64)


def ce_of(P, y):
    return float(-np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1)).mean())


def selftest():
    res = []; t_all = time.time()

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    torch.manual_seed(0); m = SeqNet(); npar = n_params(m); chk(f'architecture: {npar:,} parameters (< 50,000); logits [B, 3] for x [B, {W}, {NIN}]', npar < 50_000 and m(torch.zeros(7, W, NIN), torch.zeros(7, 4), torch.zeros(7, dtype=torch.long)).shape == (7, 3))
    B = synth_B(3000, 1); idx = np.array([100, 500, 2999]); ds = WindowSet(B, idx); x, tod, dow = ds[[0, 1, 2]]; win = A.windows(B['F'], idx)
    ok_win = x.shape == (3, W, NIN) and np.array_equal(x[:, :, :NF].numpy(), np.clip(np.where(np.isnan(win), 0.0, win - CENTER), -CLIP, CLIP).astype(np.float32)) and np.array_equal(x[:, :, NF:].numpy(), np.isnan(win).astype(np.float32))
    chk('input = next_move_seq.windows(F, idx) (64 bars x 5, oldest first): NaN -> 0 plus a 0/1 missing mask per feature; no NaN reaches the net; tod (4) / dow shapes', ok_win and not torch.isnan(x).any() and tod.shape == (3, 4) and dow.shape == (3,) and x[:, :, NF:].sum() > 0)
    chk('day of week matches learner A (dm + 3) % 7 and time of day is a function of the bar-end minute only', list(dow.numpy()) == list(((B['dm'][idx].astype(np.int64) + 3) % 7)) and np.allclose(tod[:, 0].numpy(), np.sin(2 * np.pi * B['m_end'][idx] / SESSION_MIN), atol=1e-6))
    m.eval(); t = 1500; i1 = np.array([t]); B2 = {k: v.copy() for k, v in B.items()}; B2['F'][t + 1:] = B2['F'][t + 1:] * 3 + 7; B2['F'][:t - W + 1] = 99.0; z1, z2 = m(*WindowSet(B, i1)[[0]]), m(*WindowSet(B2, i1)[[0]])
    B3 = {k: v.copy() for k, v in B.items()}; B3['F'][t - 3, 0] += 1.0; z3 = m(*WindowSet(B3, i1)[[0]])
    chk('causality: changing every bar after t AND every bar older than the 64-bar window leaves the output of sample t bit-identical; changing bar t-3 changes it', torch.equal(z1, z2) and not torch.equal(z1, z3))
    o = torch.cat([b[0] for b in loader(WindowSet(B, np.arange(100, 1100)), False, bs=300)]); chk('DataLoader over indices (batches of 300 from F, no [n, 64, 6] tensor) keeps the order and covers every sample once', o.shape[0] == 1000 and torch.equal(o[:5], WindowSet(B, np.arange(100, 1100))[list(range(5))][0]))
    # determinism
    Bd = synth_B(2500, 2); ix = np.arange(100, 2500); yd = planted(Bd, ix, 0.1, 3); fit, es = ix[:1800], ix[1800:]
    ma, ia = train_net(Bd, fit, es, yd[:1800], yd[1800:], max_epochs=3); mb, ib = train_net(Bd, fit, es, yd[:1800], yd[1800:], max_epochs=3); mc, _ = train_net(Bd, fit, es, yd[:1800], yd[1800:], seed=SEED + 1, max_epochs=3)
    la, lb, lc = predict_logits(ma, Bd, es), predict_logits(mb, Bd, es), predict_logits(mc, Bd, es)
    chk('determinism: the same seed gives bit-identical weights / logits and training history twice; another seed differs', np.array_equal(la, lb) and ia['val_ce'] == ib['val_ce'] and not np.array_equal(la, lc))
    chk('early stopping returns the best epoch\'s weights: recomputed validation CE equals best_val_ce, best epoch <= epochs run', abs(ce_of(softmax_np(la), yd[1800:]) - ia['best_val_ce']) < 1e-5 and 1 <= ia['best_iter'] <= ia['epochs_run'])
    # learns a planted pattern and fails on noise (n = 26,000, class balance ~ .24 / .24 / .52)
    Bp = synth_B(26000, 4); ix = np.arange(100, 26000); yp = planted(Bp, ix, 0.10, 5); tr, va, te_ = slice(0, 20000), slice(20000, 22500), slice(22500, None)
    t0 = time.time(); mp, ip = train_net(Bp, ix[tr], ix[va], yp[tr], yp[va]); Pp = softmax_np(predict_logits(mp, Bp, ix[te_])); prior = np.bincount(yp[tr], minlength=3) / len(yp[tr]); ce_const = ce_of(np.tile(prior, (len(yp[te_]), 1)), yp[te_])
    acc = float((Pp.argmax(1) == yp[te_]).mean()); print(f'    planted: {ip["epochs_run"]} epochs (best {ip["best_iter"]}), {time.time() - t0:.0f} s; held-out accuracy {acc:.3f} (majority {max(prior):.3f}), CE {ce_of(Pp, yp[te_]):.4f} vs constant {ce_const:.4f}')
    chk('planted pattern (bars t and t-3, 10% label noise): held-out accuracy > 0.75 and CE at least 0.25 below the constant-prior CE', acc > 0.75 and ce_of(Pp, yp[te_]) < ce_const - 0.25)
    yn = np.random.default_rng(6).choice(3, len(ix), p=[0.4, 0.3, 0.3]); mn, inn = train_net(Bp, ix[tr], ix[va], yn[tr], yn[va]); Pn = softmax_np(predict_logits(mn, Bp, ix[te_])); prior = np.bincount(yn[tr], minlength=3) / len(yn[tr]); cn = ce_of(np.tile(prior, (len(yn[te_]), 1)), yn[te_])
    print(f'    noise: {inn["epochs_run"]} epochs (best {inn["best_iter"]}); held-out CE {ce_of(Pn, yn[te_]):.4f} vs constant {cn:.4f}; max predicted prob {Pn.max():.3f}')
    chk('pure noise labels: held-out CE no better than the constant prior by more than 0.01 (nothing to learn, early stopping halts it), accuracy within 0.03 of the majority class', ce_of(Pn, yn[te_]) > cn - 0.01 and abs(float((Pn.argmax(1) == yn[te_]).mean()) - float((yn[te_] == prior.argmax()).mean())) < 0.03)
    ok_smoke = A.smoke(quiet=True, learner=nn_learner); chk('shared pipeline end-to-end with learner B on synthetic minutes (isotonic, tau, fires, trade walk, p, null, reliability): runs, shapes consistent', ok_smoke)
    d = diff(dict(a=1.0, b=[1, float('nan')], c=dict(x=2)), dict(a=1.0, b=[1, float('nan')], c=dict(x=3))); chk('reproduction comparator: finds the one differing field, NaN == NaN', len(d) == 1 and d[0].startswith('/c/x'))
    print(f'{sum(res)}/{len(res)} checks passed in {time.time() - t_all:.0f} s'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': lambda: selftest(), 'repro': repro, 'timing': timing, 'run': run_stage}.get(stage, lambda: sys.exit('usage: next_move_seq_nn.py selftest | repro | timing | run'))()
