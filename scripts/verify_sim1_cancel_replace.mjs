#!/usr/bin/env node
/**
 * One-order Sim1 verification of DTC CANCEL_REPLACE_ORDER (Type 204) before enabling
 * OVN_PROFIT_LOCK_USE_CANCEL_REPLACE=true (JOB J146, R1 / hr-027).
 *
 * DO NOT run automatically in tests or CI. Run manually by Claude/user at deploy with
 * Sim1 active and the market open:
 *   set -a; . config/dtc-accounts/sim1.env; set +a
 *   node scripts/verify_sim1_cancel_replace.mjs --confirm [--symbol MNQZ6.CME] [--price 10000]
 *
 * What it does:
 *   1. Connects an isolated DtcClient using DTC_HOST/DTC_PORT/DTC_USERNAME/DTC_PASSWORD/DTC_TRADE_ACCOUNT.
 *      (Attaches client.on('error', ...) per docs/SIERRA_CHART_NOTES.md so Type=600 doesn't throw.)
 *   2. Submits ONE harmless far-away BUY LIMIT order (default price far below market, e.g. 10000.00, qty=1, DAY).
 *   3. Waits for ORDER_UPDATE OPEN + ServerOrderID.
 *   4. Calls dtcClient.cancelReplaceOrder() to move Price1 up by +1.00 pt (still far below market).
 *   5. Logs the raw ORDER_UPDATE responses (OrderUpdateReason=7 COMPLETE or 10 REJECTED, OrderStatus, Price1).
 *   6. Immediately cancels the test order and verifies terminal CANCELED before disconnecting.
 */
import dotenv from 'dotenv';
import pool, { query } from '../server/db.js';
import { DtcClient, ORDER_STATUS, ORDER_UPDATE_REASON } from '../server/services/sierraChart/dtcClient.js';
import { resolveMnqFrontMonthSymbolFromEnv } from '../server/services/sierraChart/contractSymbol.js';
import { fetchLastTrade } from '../server/services/entryDriftGuard.js';

dotenv.config();

export const MIN_NON_MARKETABLE_DISTANCE_PTS = 2000;

export function validateVerifyPrice({ price1, lastPrice, minDistance = MIN_NON_MARKETABLE_DISTANCE_PTS }) {
  if (!Number.isFinite(price1) || price1 <= 0) {
    throw new Error(`Invalid --price ${price1}`);
  }
  if (!Number.isFinite(lastPrice) || lastPrice <= 0) {
    throw new Error(`Refusing --confirm: last trade price unavailable (${lastPrice}); cannot verify --price is >= ${minDistance} pt away from market.`);
  }
  const distInitial = lastPrice - price1;
  const distModified = lastPrice - (price1 + 1.0);
  if (distInitial < minDistance || distModified < minDistance) {
    throw new Error(
      `Refusing marketable/near-market BUY LIMIT --price ${price1} (modify ${price1 + 1.0}): last trade is ${lastPrice} (distance=${distModified.toFixed(2)}pt < required ${minDistance}pt below market).`
    );
  }
  return { ok: true, distInitial, distModified };
}

async function resolveLastTradePrice() {
  const health = await fetchLastTrade().catch(() => null);
  if (health?.state === 'LIVE' && Number.isFinite(Number(health.lastPrice)) && Number(health.lastPrice) > 0) {
    return Number(health.lastPrice);
  }
  try {
    const r = await query(`SELECT close::float AS close FROM price_bars_primary WHERE symbol = 'NQ' ORDER BY ts DESC LIMIT 1`);
    const c = r.rows[0]?.close;
    if (Number.isFinite(c) && c > 0) return c;
  } finally {
    await pool.end().catch(() => {});
  }
  return null;
}

function arg(name, fallback = null) {
  const idx = process.argv.indexOf(name);
  return idx > 0 && process.argv[idx + 1] ? process.argv[idx + 1] : fallback;
}

async function main() {
  if (!process.argv.includes('--confirm')) {
    console.log('Dry guard: pass --confirm to send ONE harmless far-away BUY LIMIT order on Sim1, cancel-replace +1.00pt, and cancel.');
    console.log('Required env: DTC_HOST, DTC_PORT, DTC_TRADE_ACCOUNT (load config/dtc-accounts/sim1.env).');
    process.exit(0);
  }
  const host = process.env.DTC_HOST;
  const port = process.env.DTC_PORT ? parseInt(process.env.DTC_PORT, 10) : null;
  const tradeAccount = process.env.DTC_TRADE_ACCOUNT || '';
  if (!host || !port || !tradeAccount) {
    throw new Error('DTC_HOST, DTC_PORT, and DTC_TRADE_ACCOUNT must be set (e.g. source config/dtc-accounts/sim1.env).');
  }
  const today = new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' });
  const symbol = arg('--symbol', resolveMnqFrontMonthSymbolFromEnv(today).orderSymbol);
  const price1 = Number(arg('--price', '10000'));
  if (!Number.isFinite(price1) || price1 <= 0) throw new Error('Invalid --price');
  const lastPrice = await resolveLastTradePrice();
  validateVerifyPrice({ price1, lastPrice });

  const client = new DtcClient({
    host,
    port,
    username: process.env.DTC_USERNAME || '',
    password: process.env.DTC_PASSWORD || '',
    tradeAccount,
    clientName: 'j146-cancel-replace-verify',
  });
  client.on('error', (err) => {
    if (/Type=600/.test(err.message)) return;
    console.error('[dtcClient error]', err.message);
  });

  const cid = `VERIFY-CR-${Date.now()}`;
  const updates = [];
  let serverOrderId = null;
  let orderTerminal = false;
  let stage = 'WAIT_OPEN';
  let cleanupPromise = null;

  const waitUntil = (pred, timeoutMs, label) => new Promise((resolve, reject) => {
    const t = setTimeout(() => {
      client.off('orderUpdate', onUpd);
      reject(new Error(`Timeout waiting for ${label}`));
    }, timeoutMs);
    const onUpd = (m) => {
      if (m.ClientOrderID !== cid) return;
      updates.push(m);
      console.log('[ORDER_UPDATE]', JSON.stringify({
        stage,
        ClientOrderID: m.ClientOrderID,
        ServerOrderID: m.ServerOrderID,
        OrderStatus: m.OrderStatus,
        OrderUpdateReason: m.OrderUpdateReason,
        Price1: m.Price1,
        InfoText: m.InfoText,
      }));
      if (m.ServerOrderID) serverOrderId = m.ServerOrderID;
      if (m.OrderStatus === ORDER_STATUS.CANCELED || m.OrderStatus === ORDER_STATUS.REJECTED || m.OrderStatus === ORDER_STATUS.FILLED) {
        orderTerminal = true;
      }
      if (pred(m)) {
        clearTimeout(t);
        client.off('orderUpdate', onUpd);
        resolve(m);
      }
    };
    client.on('orderUpdate', onUpd);
  });

  const cleanup = async (why) => {
    if (cleanupPromise) return cleanupPromise;
    cleanupPromise = (async () => {
      if (serverOrderId && !orderTerminal && client.isLoggedOn) {
        stage = `WAIT_CANCEL_${why}`;
        const cancelWait = waitUntil(
          (m) => m.OrderStatus === ORDER_STATUS.CANCELED || m.OrderStatus === ORDER_STATUS.REJECTED,
          10000,
          'CANCELED'
        ).catch(() => null);
        try { client.cancelOrder({ serverOrderId, clientOrderId: cid }); } catch (_) {}
        await cancelWait;
      }
      try { client.disconnect(`verify ${why}`); } catch (_) {}
    })();
    return cleanupPromise;
  };

  const onSig = (sig) => {
    console.error(`[verify_sim1_cancel_replace] caught ${sig}, cleaning up...`);
    cleanup(sig).finally(() => process.exit(1));
  };
  process.once('SIGINT', onSig);
  process.once('SIGTERM', onSig);

  await client.connect();
  await new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('Logon timeout')), 10000);
    client.once('logon', (m) => {
      clearTimeout(t);
      if (m.Result !== 1) reject(new Error(`Logon failed: ${m.ResultText}`));
      else resolve(m);
    });
  });

  try {
    console.log(`Submitting BUY LIMIT ${symbol} @ ${price1} (lastTrade=${lastPrice}) on ${tradeAccount} cid=${cid}`);
    const openWait = waitUntil((m) => m.OrderStatus === ORDER_STATUS.OPEN && !!m.ServerOrderID, 10000, 'OPEN');
    client.submitOrder({
      symbol,
      exchange: '',
      side: 'BUY',
      orderType: 'LIMIT',
      quantity: 1,
      price1,
      timeInForce: 'DAY',
      clientOrderId: cid,
      tradeAccount,
      freeFormText: 'J146 CR VERIFY',
    });
    await openWait;

    stage = 'WAIT_CANCEL_REPLACE';
    const newPrice = price1 + 1.0;
    console.log(`Sending cancelReplaceOrder -> Price1=${newPrice} ServerOrderID=${serverOrderId}`);
    const crWait = waitUntil(
      (m) => m.OrderUpdateReason === ORDER_UPDATE_REASON.ORDER_CANCEL_REPLACE_COMPLETE
        || m.OrderUpdateReason === ORDER_UPDATE_REASON.ORDER_CANCEL_REPLACE_REJECTED,
      10000,
      'CANCEL_REPLACE result'
    );
    client.cancelReplaceOrder({
      serverOrderId,
      clientOrderId: cid,
      price1: newPrice,
      quantity: 0,
      tradeAccount,
    });
    const crRes = await crWait;
    console.log('CancelReplace verdict:', crRes.OrderUpdateReason === 7 ? 'COMPLETE (7)' : `REJECTED (${crRes.OrderUpdateReason})`);
  } finally {
    process.off('SIGINT', onSig);
    process.off('SIGTERM', onSig);
    await cleanup('complete');
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((err) => { console.error(err); process.exit(1); });
}
