// Log an error at most once per ET calendar day per key (2026-11-23). Used by detectors whose top-level
// catch must never block a response, so that a real failure (schema drift, bad calibration row, DB error)
// is visible in the log instead of looking identical to "no signals today".
const _lastLogged = new Map();

export function logOncePerDay(key, message) {
  const today = new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' });
  if (_lastLogged.get(key) === today) return false;
  _lastLogged.set(key, today);
  console.error(message);
  return true;
}
