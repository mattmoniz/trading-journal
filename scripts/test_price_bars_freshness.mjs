import assert from 'node:assert/strict';
import { etNaiveTimestampToMs } from '../server/services/acdShared.js';
import {
  computeRollingStaleThreshold,
  evaluatePriceBarsFreshness,
  isPriceFeedExpectedOpen,
} from '../server/services/feedFreshness.js';
import { checkFreshness } from './check_price_bars_freshness.mjs';

let passed = 0;
function check(name, fn) {
  fn();
  passed++;
  console.log(`PASS: ${name}`);
}

// 1. Real 20-min gap at 11:00 ET on a normal Wednesday -> ALERTS
check('real 20-min gap at 11:00 ET alerts', () => {
  const nowMs = etNaiveTimestampToMs('2026-11-25 11:00:00');
  const res = evaluatePriceBarsFreshness({ lastBarTs: '2026-11-25 10:40:00', nowMs });
  assert.equal(res.open, true);
  assert.equal(res.staleMinutes, 20);
  assert.equal(res.stale, true);
});

// 2. Normal 1-min gap at 11:00 ET -> does NOT alert
check('normal 1-min gap at 11:00 ET does not alert', () => {
  const nowMs = etNaiveTimestampToMs('2026-11-25 11:00:00');
  const res = evaluatePriceBarsFreshness({ lastBarTs: '2026-11-25 10:59:00', nowMs });
  assert.equal(res.open, true);
  assert.equal(res.staleMinutes, 1);
  assert.equal(res.stale, false);
});

// 3. CME daily break 17:05 ET -> does NOT alert
check('17:05 ET daily maintenance break does not alert', () => {
  const nowMs = etNaiveTimestampToMs('2026-11-25 17:05:00');
  const res = evaluatePriceBarsFreshness({ lastBarTs: '2026-11-25 16:59:00', nowMs });
  assert.equal(res.open, false);
  assert.equal(res.reason, 'DAILY_MAINTENANCE_BREAK');
  assert.equal(res.stale, false);
});

// 4. Globex reopen grace 18:05 ET -> does NOT alert
check('18:05 ET Globex reopen grace does not alert', () => {
  const nowMs = etNaiveTimestampToMs('2026-11-25 18:05:00');
  const res = evaluatePriceBarsFreshness({ lastBarTs: '2026-11-25 16:59:00', nowMs });
  assert.equal(res.open, false);
  assert.equal(res.reason, 'REOPEN_GRACE');
  assert.equal(res.stale, false);
});

// 5. Post-reopen genuine outage 18:15 ET (lastBar still 16:59) -> ALERTS
check('18:15 ET post-reopen genuine outage alerts', () => {
  const nowMs = etNaiveTimestampToMs('2026-11-25 18:15:00');
  const res = evaluatePriceBarsFreshness({ lastBarTs: '2026-11-25 16:59:00', nowMs });
  assert.equal(res.open, true);
  assert.equal(res.stale, true);
});

// 6. Weekends (Fri 17:05, Sat 12:00, Sun 17:30, Sun 18:05 reopen grace) -> does NOT alert
check('weekends and Sunday reopen grace do not alert', () => {
  for (const ts of ['2026-11-20 17:05:00', '2026-11-21 12:00:00', '2026-11-22 17:30:00', '2026-11-22 18:05:00']) {
    const res = evaluatePriceBarsFreshness({
      lastBarTs: '2026-11-20 16:59:00',
      nowMs: etNaiveTimestampToMs(ts),
    });
    assert.equal(res.open, false, `expected closed/grace at ${ts}`);
    assert.equal(res.stale, false, `expected no alert at ${ts}`);
  }
});

// 7. Holiday (Thu 2026-11-26 Thanksgiving) -> does NOT alert
check('Thanksgiving holiday Thu 2026-11-26 does not alert', () => {
  for (const ts of ['2026-11-26 14:00:00', '2026-11-26 18:05:00']) {
    const res = evaluatePriceBarsFreshness({
      lastBarTs: '2026-11-26 12:59:00',
      nowMs: etNaiveTimestampToMs(ts),
    });
    assert.equal(res.open, false);
    assert.equal(res.reason, 'HOLIDAY');
    assert.equal(res.stale, false);
  }
});

// 8. Early close (Fri 2026-11-27 day after Thanksgiving): 13:20 ET does NOT alert; 11:00 ET 20-min gap DOES alert
check('early close Fri 2026-11-27 suppresses after 13:15 ET but alerts on 11:00 ET gap', () => {
  const afterClose = evaluatePriceBarsFreshness({
    lastBarTs: '2026-11-27 13:14:00',
    nowMs: etNaiveTimestampToMs('2026-11-27 13:20:00'),
  });
  assert.equal(afterClose.open, false);
  assert.equal(afterClose.reason, 'EARLY_CLOSE');
  assert.equal(afterClose.stale, false);

  const morningGap = evaluatePriceBarsFreshness({
    lastBarTs: '2026-11-27 10:40:00',
    nowMs: etNaiveTimestampToMs('2026-11-27 11:00:00'),
  });
  assert.equal(morningGap.open, true);
  assert.equal(morningGap.stale, true);
});

// 9. Rolling threshold calculation
check('computeRollingStaleThreshold adapts to distribution and respects floor', () => {
  assert.equal(computeRollingStaleThreshold({ meanGap: 1, stdGap: 0, n: 1000 }), 10);
  assert.equal(computeRollingStaleThreshold({ meanGap: 4, stdGap: 3, n: 100 }), 13);
  assert.equal(computeRollingStaleThreshold({ meanGap: 50, stdGap: 10, n: 5 }), 10);
});

// 10. End-to-end checkFreshness() with mocked queryFn & logAlertFn
async function runAsyncTests() {
  const makeQuery = (lastBar) => async (sql) => {
    if (/MAX\(ts\)/i.test(sql)) return { rows: [{ last_bar: lastBar }] };
    if (/STDDEV_SAMP/i.test(sql)) return { rows: [{ n: 1000, mean_gap: 1.0, std_gap: 0.0 }] };
    return { rows: [] };
  };

  let alerts = [];
  await checkFreshness({
    queryFn: makeQuery('2026-11-25 10:40:00'),
    nowMs: etNaiveTimestampToMs('2026-11-25 11:00:00'),
    logAlertFn: (m) => alerts.push(m),
  });
  assert.equal(alerts.length, 1, 'expected 1 alert for 20-min gap at 11:00 ET');
  passed++;
  console.log('PASS: checkFreshness() logs alert for 20-min gap at 11:00 ET');

  alerts = [];
  for (const ts of ['2026-11-25 17:05:00', '2026-11-25 18:05:00']) {
    await checkFreshness({
      queryFn: makeQuery('2026-11-25 16:59:00'),
      nowMs: etNaiveTimestampToMs(ts),
      logAlertFn: (m) => alerts.push(m),
    });
  }
  assert.equal(alerts.length, 0, 'expected 0 alerts for 17:05-18:05 ET');
  passed++;
  console.log('PASS: checkFreshness() suppresses alerts at 17:05 and 18:05 ET');

  assert.equal(isPriceFeedExpectedOpen(etNaiveTimestampToMs('2026-11-25 18:10:00')).open, true);
  console.log(`\nALL ${passed} TESTS PASSED`);
}

runAsyncTests().catch((err) => {
  console.error(err);
  process.exit(1);
});
