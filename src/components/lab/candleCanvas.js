// Canvas drawing for the Research Lab Data Browser (P3). Index-based x axis (weekends compressed); a jump of more than 20 days between bars
// gets a fixed-width gap slot, drawn hatched and labelled (the SEALED year is never loaded, so it always shows as such a gap).
// Pure drawing: takes prepared arrays, never fetches.

export const GAP_DAYS = 20;
const DAY = 86400000;

// bars: [{t (ms), o, h, l, c, win}] sorted -> slots: [{kind:'bar', i} | {kind:'gap', from, to, g}]; rangeFrom (ms) adds a leading gap.
// A gap takes max(1, 2.5% of the bars) slots so it stays visible on a 16-year chart; `g` numbers the gap its slots belong to.
export function buildSlots(bars, rangeFrom = null) {
  const slots = [];
  const w = Math.max(1, Math.ceil(bars.length * 0.025));
  let g = 0;
  const gap = (from, to) => { for (let j = 0; j < w; j += 1) slots.push({ kind: 'gap', from, to, g }); g += 1; };
  // a requested range that starts well before the first bar (e.g. inside the sealed year) shows a leading gap, not silence
  if (bars.length && rangeFrom != null && bars[0].t - rangeFrom > GAP_DAYS * DAY) gap(rangeFrom, bars[0].t);
  for (let i = 0; i < bars.length; i += 1) {
    if (i > 0 && bars[i].t - bars[i - 1].t > GAP_DAYS * DAY) gap(bars[i - 1].t, bars[i].t);
    slots.push({ kind: 'bar', i });
  }
  return slots;
}

// contiguous runs of slots matching pred -> [[startK, endKExclusive], ...]
function runsOf(slots, pred) {
  const out = []; let s = -1;
  for (let k = 0; k <= slots.length; k += 1) {
    const on = k < slots.length && pred(slots[k], k);
    if (on && s < 0) s = k;
    if (!on && s >= 0) { out.push([s, k]); s = -1; }
  }
  return out;
}

// Last index j with times[j] <= t (binary search); -1 if none.
export function asofIndex(times, t) {
  let lo = 0, hi = times.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (times[mid] <= t) { ans = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return ans;
}

const fmtDate = (t) => new Date(t).toISOString().slice(0, 10);

export function draw(ctx, { width, height, bars, slots, va, lower, hover, colors }) {
  const padL = 8, padR = 62, priceH = Math.round(height * (lower ? 0.72 : 1)) - 22, lowerTop = priceH + 26, lowerH = height - lowerTop - 18;
  ctx.clearRect(0, 0, width, height);
  if (!bars.length) return null;
  const n = slots.length, slotW = (width - padL - padR) / n;
  const xOf = (k) => padL + (k + 0.5) * slotW;
  let lo = Infinity, hi = -Infinity;
  for (const b of bars) { if (b.l < lo) lo = b.l; if (b.h > hi) hi = b.h; }
  if (va) for (const v of va.points) { if (v.val < lo) lo = v.val; if (v.vah > hi) hi = v.vah; }
  const pad = (hi - lo) * 0.04 || 1; lo -= pad; hi += pad;
  const yOf = (p) => 6 + (hi - p) / (hi - lo) * (priceH - 6);

  // window shading (vault tint, one rect per contiguous run so a translucent fill never stacks to opaque) + gap hatching
  ctx.fillStyle = colors.vaultBg;
  for (const [a, b] of runsOf(slots, (s) => s.kind === 'bar' && bars[s.i].win === 'VAULT')) ctx.fillRect(padL + a * slotW, 0, (b - a) * slotW, priceH);
  const gapRuns = runsOf(slots, (s) => s.kind === 'gap');   // two gaps are never adjacent (a bar always separates them)
  for (const [a, b] of gapRuns) {
    const x0 = padL + a * slotW, gw = Math.max(2, (b - a) * slotW), gh = height - 16;
    ctx.save(); ctx.fillStyle = colors.gapBg; ctx.fillRect(x0, 0, gw, gh);
    ctx.beginPath(); ctx.rect(x0, 0, gw, gh); ctx.clip();
    ctx.strokeStyle = colors.gapLine; ctx.lineWidth = 1; ctx.beginPath();
    for (let y = -gw; y < gh; y += 8) { ctx.moveTo(x0, y); ctx.lineTo(x0 + gw, y + gw); }
    ctx.stroke(); ctx.restore();
  }

  // value-area band + POC (4h blocks; drawn on every bar whose time falls in a block)
  if (va) {
    ctx.fillStyle = colors.vaBand;
    slots.forEach((s, k) => {
      if (s.kind !== 'bar') return;
      const v = va.at(bars[s.i].t); if (!v) return;
      const x0 = padL + k * slotW; ctx.fillRect(x0, yOf(v.vah), Math.max(1, slotW), Math.max(1, yOf(v.val) - yOf(v.vah)));
    });
    ctx.fillStyle = colors.poc;
    slots.forEach((s, k) => {
      if (s.kind !== 'bar') return;
      const v = va.at(bars[s.i].t); if (!v) return;
      ctx.fillRect(padL + k * slotW, yOf(v.poc) - 1, Math.max(1, slotW), 2);
    });
  }

  // candles (or a close line when too dense)
  const dense = slotW < 2.2;
  if (dense) {
    ctx.strokeStyle = colors.line; ctx.lineWidth = 1.2; ctx.beginPath(); let started = false;
    slots.forEach((s, k) => { if (s.kind !== 'bar') { started = false; return; } const x = xOf(k), y = yOf(bars[s.i].c); if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y); });
    ctx.stroke();
  } else {
    const bw = Math.max(1, Math.min(9, slotW * 0.7));
    slots.forEach((s, k) => {
      if (s.kind !== 'bar') return;
      const b = bars[s.i], x = xOf(k), up = b.c >= b.o;
      ctx.strokeStyle = up ? colors.up : colors.down; ctx.fillStyle = ctx.strokeStyle;
      ctx.beginPath(); ctx.moveTo(x, yOf(b.h)); ctx.lineTo(x, yOf(b.l)); ctx.stroke();
      const y0 = yOf(Math.max(b.o, b.c)), y1 = yOf(Math.min(b.o, b.c));
      ctx.fillRect(x - bw / 2, y0, bw, Math.max(1, y1 - y0));
    });
  }

  // price axis
  ctx.fillStyle = colors.axis; ctx.font = '11px system-ui, sans-serif'; ctx.textAlign = 'left';
  for (let i = 0; i <= 4; i += 1) {
    const p = lo + (hi - lo) * (i / 4), y = yOf(p);
    ctx.fillText(p >= 1000 ? Math.round(p).toLocaleString() : p.toFixed(p >= 10 ? 2 : 4), width - padR + 4, y + 4);
    ctx.strokeStyle = colors.grid; ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(width - padR, y); ctx.stroke();
  }
  // date axis (5 labels)
  ctx.textAlign = 'center';
  for (let i = 0; i < 5; i += 1) {
    const k = Math.min(n - 1, Math.round((n - 1) * (i / 4)));
    const s = slots[k]; const t = s.kind === 'bar' ? bars[s.i].t : s.to;
    ctx.fillText(fmtDate(t), Math.min(width - padR - 30, Math.max(36, xOf(k))), height - 3);
  }
  // gap labels
  for (const [a, b] of gapRuns) {
    const s = slots[a];
    ctx.save(); ctx.translate(padL + ((a + b) / 2) * slotW, priceH / 2); ctx.rotate(-Math.PI / 2); ctx.fillStyle = colors.gapText; ctx.textAlign = 'center';
    ctx.fillText(`not loaded ${fmtDate(s.from)} .. ${fmtDate(s.to)}`, 0, 4); ctx.restore();
  }

  // lower pane
  if (lower && lower.values.some((v) => v != null)) {
    let a = Infinity, z = -Infinity;
    for (const v of lower.values) if (v != null) { if (v < a) a = v; if (v > z) z = v; }
    if (lower.zeroLine) { a = Math.min(a, 0); z = Math.max(z, 0); }
    const pd = (z - a) * 0.06 || 1; a -= pd; z += pd;
    const yL = (v) => lowerTop + (z - v) / (z - a) * lowerH;
    ctx.strokeStyle = colors.grid; ctx.strokeRect(padL, lowerTop, width - padL - padR, lowerH);
    if (lower.zeroLine) { ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(padL, yL(0)); ctx.lineTo(width - padR, yL(0)); ctx.stroke(); ctx.setLineDash([]); }
    ctx.strokeStyle = colors.lower; ctx.lineWidth = 1.4; ctx.beginPath(); let st = false;
    slots.forEach((s, k) => { const v = s.kind === 'bar' ? lower.values[s.i] : null; if (v == null) { st = false; return; } const x = xOf(k), y = yL(v); if (!st) { ctx.moveTo(x, y); st = true; } else ctx.lineTo(x, y); });
    ctx.stroke(); ctx.lineWidth = 1;
    ctx.fillStyle = colors.axis; ctx.textAlign = 'left';
    ctx.fillText(z.toFixed(1), width - padR + 4, lowerTop + 10); ctx.fillText(a.toFixed(1), width - padR + 4, lowerTop + lowerH);
    ctx.fillText(lower.label, padL + 4, lowerTop + 12);
  }

  // hover crosshair
  if (hover != null && hover >= 0 && hover < n) {
    ctx.strokeStyle = colors.cross; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(xOf(hover), 0); ctx.lineTo(xOf(hover), height - 16); ctx.stroke(); ctx.setLineDash([]);
  }
  return { slotW, padL, padR };
}
