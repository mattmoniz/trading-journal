JOB J165 (Hydrogen Medium: UI check + small UI fix): click-matrix the Statistical Edge Model "Compare models" chart on the phone page and in the app, now that the v3 lines (v3_NQ, v3_ES) exist, and make each line's note visible. Worktree ../tj-hydrogen-J165 (branch hydrogen/J165-compare) from main. UI and presentation only: no order-path, detector, DB-write, cron or server-restart changes; no merge (Claude audits with Playwright, then merges). Under 90 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J165.md.

Where:
- Phone: server/public/quick-check.html, functions stmCompare / stmCmpToggle / statModelBox (Models tab, Statistical Edge Model box, "Compare" view).
- App: src/components/dashboard/StatModelSection.jsx, view 'CMP' (Learning Monitor page).
- Data: public/learning_monitor.json -> statModel.compare (written by scripts/stat_model/results_page.py compare_block). Each entry has id, name, status, n, meanUsd, totalUsd, note, weekly[], and sometimes disabled (a reason string).

1. FIX (both pages, same behaviour): each series' `note` is never shown today. Show it so a reader sees it without hovering:
   - For every ENABLED line that is switched ON, put its note as a small line under its chip. Use a minimum 11 px font and colour #94a3b8; no small dark greys (house rule).
   - Notes can be long. Wrap them; never truncate the cost note "ES lines include ES costs ...".
   - Keep chip behaviour otherwise unchanged. Disabled chips keep showing their reason.
2. CLICK-MATRIX with Playwright at 390x844 (phone) and 1280x800 (app):
   - Serve the worktree's quick-check.html with a static server pointed at the live API, or mock the JSON from a saved copy of public/learning_monitor.json. Do not restart the live server.
   - Run the app with the worktree's Vite dev server on a free port (not 3000).
   - For EVERY chip in the compare list:
     - Enabled chip: clicking it on and off visibly changes the chart. Compare the SVG path count or path data before and after.
     - Disabled chip: it does nothing and its reason is visible.
   - Specifically confirm that v3_NQ and v3_ES appear, can be toggled, and draw lines over 2019-12 .. 2026-11, and that the v3_ES note is visible when it is on.
   - All lines off: the "switched off" message appears.
   - Take screenshots of: the default view; v3_ES on with its note; and all lines off. Phone and app each.
   - Repeat with statModel.compare returning [] and with learning_monitor.json returning 500: a visible message must appear, never a blank (cv-103).
3. Before calling it done (hr-049): npm run lint:frontend and npm run build, with verbatim output.
4. Report:
   - First line DONE / PARTIAL / BLOCKED.
   - The branch.
   - The click-matrix as a table (chip, page, toggled?, changed chart?, note visible?).
   - Screenshot paths.
   - Verbatim lint and build output.
   - Questions for Claude.
