// In-process fake DTC client + broker book for order-path tests (Fable audit, 2026-11-10; docs/FABLE_AUDIT_REVIEW_20261110.md).
// It implements the DtcClient surface the order path uses (submitOrder / cancelOrder / requestOpenOrders / requestCurrentPositions /
// requestSecurityDefinition, on/off/emit, isLive/isLoggedOn/tradeAccount) over an in-memory book, so reconciliation.js, protection.js and
// orderSweep.js run for real against it. NOT a TCP server: the wire encoding in dtcClient.js is not exercised here (that needs Sierra
// Chart). Every order_update it emits has the field shapes of the recorded real messages (see the 2026-11-09 cancel-reject message).
import { EventEmitter } from 'node:events';

export const STATUS = {
  ORDER_SENT: 1,
  PENDING_OPEN: 2,
  PENDING_CHILD: 3,
  OPEN: 4,
  PENDING_CANCEL_REPLACE: 5,
  PENDING_CANCEL: 6,
  FILLED: 7,
  CANCELED: 8,
  REJECTED: 9,
  PARTIALLY_FILLED: 10,
};
const TYPE = { 1: 'MARKET', 2: 'LIMIT', 3: 'STOP' };

function _bareSym(symbol) {
  if (typeof symbol !== 'string') return symbol;
  const dot = symbol.lastIndexOf('.');
  return dot === -1 ? symbol : symbol.slice(0, dot);
}

export class FakeDtc extends EventEmitter {
  constructor({ account = 'TEST-ACCT', bareSymbol = 'MNQZ26', multiplier = 1 } = {}) {
    super();
    this.setMaxListeners(50);
    this.tradeAccount = account; this.bareSymbol = bareSymbol; this.multiplier = multiplier;
    this.isLoggedOn = true; this.isConnected = true; this._live = true;
    this.book = new Map();            // clientOrderId -> working order
    this.sent = [];                   // every submitOrder call, in order
    this.cancels = [];                // every cancelOrder call
    this.cancelReplaces = [];         // every cancelReplaceOrder call
    this.positions = new Map([[bareSymbol, 0]]); // bareSymbol -> signed net, per this single account
    this.lastPrices = new Map();      // bareSymbol -> last fill price
    this.nextServerId = 1000;
    this.rejectNext = [];             // predicates: (p) => 'REJECT' | 'THROW' | ... | undefined, consumed in order of match
    this.behaviours = [];             // persistent predicates, same contract
    this.silentFills = false;         // when true, market orders fill at the broker but emit NO update (a dropped fill message)
    this.requestsOpenOrders = 0; this.requestsPositions = 0;
  }
  get position() { return this.positions.get(this.bareSymbol) || 0; }
  set position(v) { this.positions.set(this.bareSymbol, v); }
  getPosition(symbol = this.bareSymbol) { return this.positions.get(_bareSym(symbol)) || 0; }
  isLive() { return this._live; }
  setLive(v) { this._live = v; }

  _msg(order, status, extra = {}) {
    return {
      Type: 301, TradeAccount: this.tradeAccount, Symbol: order.symbol || this.bareSymbol, Exchange: '', ClientOrderID: order.clientOrderId, ServerOrderID: order.serverId,
      OrderStatus: status, OrderUpdateReason: 3, BuySell: order.side === 'BUY' ? 1 : 2, OrderType: order.typeNum, OrderQuantity: order.quantity,
      Price1: order.price1 ?? 0,
      FilledQuantity: order.filled || 0, RemainingQuantity: order.quantity - (order.filled || 0), AverageFillPrice: order.avgFill ?? 1.7976931348623157e308,
      LatestTransactionDateTime: this._clock = (this._clock || 1794240000) + 1, InfoText: '', ...extra,
    };
  }
  _emitSoon(msg) { setImmediate(() => this.emit('orderUpdate', msg)); }

  submitOrder(p) {
    this.sent.push({ ...p });
    const rule = this._consumeRule(p);
    if (rule === 'THROW') throw new Error('fake: submit failed (not logged on)');
    const typeNum = p.orderType === 'MARKET' ? 1 : p.orderType === 'LIMIT' ? 2 : 3;
    const sym = _bareSym(p.symbol) || this.bareSymbol;
    if (!this.positions.has(sym)) this.positions.set(sym, 0);
    const order = { clientOrderId: p.clientOrderId, serverId: String(this.nextServerId++), symbol: sym, side: p.side, orderType: p.orderType, typeNum, quantity: p.quantity, price1: p.price1, filled: 0, avgFill: null, purpose: undefined };
    if (rule === 'REJECT') { this._emitSoon(this._msg(order, STATUS.REJECTED, { InfoText: 'fake: rejected' })); return; }
    if (p.orderType === 'MARKET') { this._fill(order, p.price1 || this.lastPrices.get(sym) || this.lastPrice || 100, !this.silentFills); return; }
    this.book.set(order.clientOrderId, order);
    this._emitSoon(this._msg(order, STATUS.OPEN));
  }
  _consumeRule(p) {
    for (let i = 0; i < this.rejectNext.length; i++) { const r = this.rejectNext[i](p); if (r) { this.rejectNext.splice(i, 1); return r; } }
    for (const b of this.behaviours) { const r = b(p); if (r) return r; }
    return undefined;
  }
  cancelOrder({ serverOrderId, clientOrderId }) {
    this.cancels.push({ serverOrderId, clientOrderId });
    const o = [...this.book.values()].find((x) => x.serverId === String(serverOrderId) || x.clientOrderId === clientOrderId);
    if (!o) return;
    const rule = this._consumeRule({ action: 'CANCEL', ...o });
    if (rule === 'THROW') throw new Error('fake: cancel failed');
    if (rule === 'DELAY_CANCEL') return; // leaves order open at broker until test triggers confirmCancel/fillWorking
    if (rule === 'FILL_ON_CANCEL') {
      this._fill(o, o.price1, false);
      this._emitSoon(this._msg(o, STATUS.CANCELED, { OrderUpdateReason: 9, InfoText: 'fake: cancel rejected, order already filled' }));
      return;
    }
    this.book.delete(o.clientOrderId);
    this._emitSoon(this._msg(o, STATUS.CANCELED, { OrderUpdateReason: 6 }));
  }
  confirmCancel(clientOrderId) {
    const o = this.book.get(clientOrderId);
    if (!o) throw new Error(`fake: no working order ${clientOrderId} to confirmCancel`);
    this.book.delete(o.clientOrderId);
    this._emitSoon(this._msg(o, STATUS.CANCELED, { OrderUpdateReason: 6 }));
  }
  cancelReplaceOrder({ serverOrderId, clientOrderId, price1, price2 = 0, quantity = 0, tradeAccount }) {
    this.cancelReplaces.push({ serverOrderId, clientOrderId, price1, price2, quantity, tradeAccount });
    const o = [...this.book.values()].find((x) => x.serverId === String(serverOrderId) || x.clientOrderId === clientOrderId);
    const rule = this._consumeRule({ action: 'CANCEL_REPLACE', orderType: o?.orderType, serverOrderId, clientOrderId, price1, price2, quantity });
    if (rule === 'THROW') throw new Error('fake: cancelReplace failed');
    if (!o) {
      this._emitSoon({
        Type: 301, TradeAccount: this.tradeAccount, Symbol: this.bareSymbol, Exchange: '',
        ClientOrderID: clientOrderId, ServerOrderID: String(serverOrderId || ''),
        OrderStatus: STATUS.REJECTED, OrderUpdateReason: 10, InfoText: 'fake: Order with ServerOrderID does not exist',
        LatestTransactionDateTime: this._clock = (this._clock || 1794240000) + 1,
      });
      return;
    }
    if (rule === 'REJECT' || rule === 'REJECT_KEEP_OPEN') {
      // Broker rejects modify with OrderStatus=9 and OrderUpdateReason=10 while old order stays working in book
      this._emitSoon(this._msg(o, STATUS.REJECTED, { OrderUpdateReason: 10, InfoText: 'fake: cancel-replace rejected' }));
      return;
    }
    if (rule === 'REJECT_OPEN_STATUS') {
      this._emitSoon(this._msg(o, STATUS.OPEN, { OrderUpdateReason: 10, InfoText: 'fake: cancel-replace rejected (still open)' }));
      return;
    }
    o.price1 = price1;
    if (quantity > 0) o.quantity = quantity;
    if (rule === 'COMPLETE_RAW_SCALED') {
      this._emitSoon(this._msg(o, STATUS.OPEN, { OrderUpdateReason: 7, Price1: Math.round(o.price1 * 100) }));
      return;
    }
    if (rule === 'COMPLETE_ZERO_PRICE') {
      this._emitSoon(this._msg(o, STATUS.OPEN, { OrderUpdateReason: 7, Price1: 0 }));
      return;
    }
    this._emitSoon(this._msg(o, STATUS.OPEN, { OrderUpdateReason: 7, Price1: o.price1 }));
  }
  // Fill an order at the broker (updates the position) and optionally tell the app.
  _fill(order, price, emit = true) {
    order.filled = order.quantity; order.avgFill = price;
    const sym = order.symbol || this.bareSymbol;
    this.positions.set(sym, (this.positions.get(sym) || 0) + (order.side === 'BUY' ? 1 : -1) * order.quantity);
    this.lastPrices.set(sym, price);
    if (sym === this.bareSymbol) this.lastPrice = price;
    this.book.delete(order.clientOrderId);
    if (emit) this._emitSoon(this._msg(order, STATUS.FILLED, { LastFillPrice: price, LastFillQuantity: order.quantity }));
  }
  // Test controls --------------------------------------------------------------------------------------------------------------------
  fillWorking(clientOrderId, price, emit = true) { const o = this.book.get(clientOrderId); if (!o) throw new Error(`fake: no working order ${clientOrderId}`); this._fill(o, price, emit); return o; }
  vanish(clientOrderId) { this.book.delete(clientOrderId); }             // the broker silently loses a working order
  rejectWorking(clientOrderId) { const o = this.book.get(clientOrderId); this.book.delete(clientOrderId); this._emitSoon(this._msg(o, STATUS.REJECTED, { InfoText: 'fake: rejected' })); }
  setPosition(n, symbol = this.bareSymbol) { this.positions.set(_bareSym(symbol), n); }
  workingOrders() { return [...this.book.values()]; }
  workingStops(side, symbol = null) {
    const bare = symbol ? _bareSym(symbol) : null;
    return this.workingOrders().filter((o) => o.orderType === 'STOP' && (!side || o.side === side) && (!bare || (o.symbol || this.bareSymbol) === bare));
  }

  requestOpenOrders() {
    this.requestsOpenOrders++;
    setImmediate(() => {
      for (const o of this.book.values()) this.emit('orderUpdate', this._msg(o, STATUS.OPEN, { OrderUpdateReason: 1 }));
      this.emit('orderUpdate', { Type: 301, OrderUpdateReason: 1, ServerOrderID: '', ClientOrderID: '', NoOrders: 1, OrderStatus: 0 });
    });
  }
  requestCurrentPositions() {
    this.requestsPositions++;
    setImmediate(() => {
      for (const [sym, qty] of this.positions.entries()) {
        this.emit('positionUpdate', { Symbol: sym, TradeAccount: this.tradeAccount, Quantity: qty, AveragePrice: this.lastPrices.get(sym) || this.lastPrice || 0, NoPositions: qty === 0 ? 1 : 0 });
      }
    });
  }
  requestSecurityDefinition(symbol) { setImmediate(() => this.emit('securityDefinition', { Symbol: symbol, DisplayPriceMultiplier: this.multiplier })); }
}

/** The one assertion every scenario ends with (designs 3.3): per symbol, a non-zero broker position has exactly one working stop of the same size on the other side. */
export function protectionInvariant(fake, symbol = null) {
  const syms = symbol
    ? [_bareSym(symbol)]
    : [...new Set([...fake.positions.keys(), ...fake.workingOrders().map((o) => o.symbol || fake.bareSymbol)])];
  const summary = [];
  for (const sym of syms) {
    const pos = fake.getPosition(sym);
    const allSymStops = fake.workingStops(undefined, sym);
    if (pos === 0) {
      if (allSymStops.length !== 0) return { ok: false, why: `${sym}: flat but ${allSymStops.length} resting stop(s) (naked orders)` };
      summary.push(`${sym}=0`);
      continue;
    }
    const need = pos > 0 ? 'SELL' : 'BUY';
    const stops = fake.workingStops(need, sym);
    const wrongStops = allSymStops.filter((s) => s.side !== need);
    const qty = stops.reduce((a, o) => a + o.quantity, 0);
    if (wrongStops.length > 0 || stops.length !== 1 || qty !== Math.abs(pos)) {
      return { ok: false, why: `${sym}: position ${pos}, working ${need} stops: ${stops.length} (qty ${qty}), wrong-side stops: ${wrongStops.length}` };
    }
    summary.push(`${sym}=${pos}`);
  }
  return { ok: true, why: summary.join(', ') || 'flat, no stops' };
}
