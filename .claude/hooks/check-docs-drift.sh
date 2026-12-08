#!/usr/bin/env bash
# Stop hook: four checks. Findings are handed to Claude (decision block, once per distinct set; see below), never shown raw to the user.
# 1) Structural files changed more recently than the last ARCHITECTURE.md/CLAUDE.md
#    update, by real commit-ordering (working tree AND unpushed commits, compared via
#    last-touch epoch timestamps, not just "was either touched somewhere in range" —
#    see the note above that section for the full reasoning and its own test history).
# 2) Hardcoded threshold anti-patterns A-E (whole-file) in acd.js/caseEngine.js/broadly.
# 3) (folded into #1's message) explicit persistence self-check — CLAUDE.md rules
#    and cross-session auto-memory, not just docs/OPEN_THREADS.md.
# 4) Patterns F/G (CumPL-diff violation, JS-toISOString date bug), diff-only across
#    server/scripts — see the note above that section for why this one is diff-only
#    while #2 is whole-file.

# 2026-12-08 (user: "check the stop checks yourself ... so that they just get auto resolved so I don't have to copy and paste them"): findings now go to
# CLAUDE, not the user's screen. Claude Code's Stop hook contract: {"decision":"block","reason":...} keeps the turn open and hands `reason` to Claude.
# Loop guards: (a) stop_hook_active=true (Claude is already continuing because of this hook) -> exit silently; (b) the exact same findings as the last
# hand-over -> exit silently (a standing finding is handed over once, not every turn). State file: STOP_HOOK_STATE (default .claude/logs/stop_hook_last.sha).
hook_input="$(cat 2>/dev/null)"
stop_active="$(printf '%s' "$hook_input" | jq -r '.stop_hook_active // false' 2>/dev/null)"

cd "$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0

warnings=()

# ── 1. Docs drift + persistence self-check ─────────────────────────────────────
# A working-tree-only diff goes silent the instant something is committed, even if
# that commit itself never touched docs. Found 2026-07-18: committed
# server/services/regimeClassificationService.js in isolation; the working tree went
# clean immediately after, so this check (as it existed then) had nothing left to
# see, and CLAUDE.md didn't get its matching rule until the user asked directly two
# turns later. Widened to also scan the unpushed commit range (git status alone
# can't see a change that's already committed but not yet pushed) so a commit that
# skips docs still gets flagged at the very next Stop, not just before the commit.
changed_files="$(git status --porcelain 2>/dev/null | awk '{ $1=""; print substr($0,2) }')"
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name @{u} 2>/dev/null)"
if [ -n "$upstream" ]; then
  unpushed_files="$(git diff --name-only "$upstream"...HEAD 2>/dev/null)"
else
  unpushed_files=""
fi
changed_files="$(printf '%s\n%s\n' "$changed_files" "$unpushed_files" | sed '/^$/d' | sort -u)"

# Real commit-ordering, not just presence-in-range (fixed 2026-07-18, was previously a
# known, flagged limitation): "was CLAUDE.md/ARCHITECTURE.md touched somewhere in the
# unpushed range" isn't the same claim as "docs are current for the LATEST structural
# change" -- a docs commit followed by more undocumented structural commits would have
# read as "covered" under the old check. Fixed by comparing actual last-touch points:
# for each changed structural file and for the docs files, find the epoch timestamp of
# whichever is more recent -- an uncommitted working-tree change (i.e. right now, always
# the latest possible point) or the most recent commit that touched it within the
# unpushed range. A structural file is flagged only if ITS last-touch point is strictly
# after the docs' collective last-touch point (the max across CLAUDE.md/ARCHITECTURE.md/
# docs/HARDCODED_CONSTANTS.md) -- so a docs update earlier in the same session no longer
# silently "covers" a structural change made after it.
last_touch_epoch() {
  local f="$1"
  if [ -n "$(git status --porcelain -- "$f" 2>/dev/null)" ]; then
    date +%s
    return
  fi
  if [ -n "$upstream" ]; then
    local t
    t="$(git log -1 --format=%ct "$upstream..HEAD" -- "$f" 2>/dev/null)"
    [ -n "$t" ] && { echo "$t"; return; }
  fi
  echo 0
}

if [ -n "$changed_files" ]; then
  structural_patterns='^server/routes/[^/]+\.js$|^server/services/[^/]+\.js$|^server/index\.js$|^server/schema\.sql$|^src/components/dashboard/[^/]+\.jsx$|^src/views/[^/]+\.jsx$|^src/App\.jsx$|^start\.sh$|^stop\.sh$'
  structural_changed="$(echo "$changed_files" | grep -E "$structural_patterns")"

  docs_epoch=0
  for d in ARCHITECTURE.md CLAUDE.md docs/HARDCODED_CONSTANTS.md; do
    e="$(last_touch_epoch "$d")"
    [ "$e" -gt "$docs_epoch" ] && docs_epoch="$e"
  done

  stale_files=()
  if [ -n "$structural_changed" ]; then
    while IFS= read -r f; do
      [ -z "$f" ] && continue
      fe="$(last_touch_epoch "$f")"
      [ "$fe" -gt "$docs_epoch" ] && stale_files+=("$f")
    done <<< "$structural_changed"
  fi

  if [ ${#stale_files[@]} -gt 0 ]; then
    file_list="$(printf '%s, ' "${stale_files[@]}")"
    file_list="${file_list%, }"
    warnings+=("PERSISTENCE SELF-CHECK — structural files changed more recently than the last ARCHITECTURE.md/CLAUDE.md update ($file_list). CLAUDE.md is an INDEX capped at 40 KB (commits that exceed it are blocked): add a rule ONLY as one line via scripts/claude_md_add_rule.py (full text goes to docs/CLAUDE_MD_ARCHIVE/); research results and incidents go to record_claim.mjs / flag_decision.mjs / docs/OPEN_THREADS.md, never a CLAUDE.md paragraph. Answer explicitly, don't skip: (1) Did anything this session turn out surprising, hard-to-find, or confirm/correct an approach? If yes, it needs a CLAUDE.md rule now — docs/OPEN_THREADS.md alone won't do, that file tracks unfinished work and a resolved lesson can quietly age out of it. (2) Does anything belong in the cross-session auto-memory system (/home/mmoniz/.claude/projects/-home-mmoniz-trading-journal/memory/) — a user preference, a workflow correction, a project fact? A 'no' to both is fine — but it has to be an answer, not a step that got skipped.")
  fi
fi

# ── 2. Hardcoded threshold anti-patterns ───────────────────────────────────────
# Scans acd.js and caseEngine.js for patterns that historically introduced
# hardcoded trading thresholds. None of these should appear without a _opt /
# _suppressedSetups / performance_audit reference on the same line.
# Pattern definitions shared with scripts/git-hooks/pre-commit — see that file for
# single-source-of-truth rationale.
source "$(git rev-parse --show-toplevel)/scripts/hardcoded-threshold-patterns.sh"

ACD="server/routes/acd.js"
CE="server/services/caseEngine.js"

hardcoded_hits=()

for f in "$ACD" "$CE"; do
  [ -f "$f" ] || continue

  hits=$(grep -nE "$PATTERN_A" "$f" 2>/dev/null | grep -v "$PATTERN_A_EXCLUDE")
  [ -n "$hits" ] && hardcoded_hits+=("$f — $PATTERN_A_LABEL: $hits")

  hits=$(grep -nE "$PATTERN_B" "$f" 2>/dev/null | grep -iE "$PATTERN_B_FILTER" | grep -v "$PATTERN_B_EXCLUDE")
  [ -n "$hits" ] && hardcoded_hits+=("$f — $PATTERN_B_LABEL: $hits")

  hits=$(grep -nE "$PATTERN_C" "$f" 2>/dev/null | grep -v "$PATTERN_C_EXCLUDE")
  [ -n "$hits" ] && hardcoded_hits+=("$f — $PATTERN_C_LABEL: $hits")

  hits=$(grep -nE "$PATTERN_D" "$f" 2>/dev/null | grep -v "$PATTERN_D_EXCLUDE")
  [ -n "$hits" ] && hardcoded_hits+=("$f — $PATTERN_D_LABEL: $hits")
done

# Pattern E scans broadly (not just acd.js/caseEngine.js) — found 2026-07-16 in a
# frontend modal and a table tooltip, neither of which the above file scope covers.
# server/config/instruments.js / src/constants/contract.js are the canonical definition
# files (SUPPOSED to contain "$20/pt") and excluded by path, same reasoning as pre-commit.
# See hardcoded-threshold-patterns.sh for why this one isn't scoped like the others.
while IFS= read -r -d '' f; do
  case "$f" in
    server/config/instruments.js|src/constants/contract.js) continue ;;
  esac
  hits=$(grep -nE "$PATTERN_E" "$f" 2>/dev/null | grep -v "$PATTERN_E_EXCLUDE")
  [ -n "$hits" ] && hardcoded_hits+=("$f — $PATTERN_E_LABEL: $hits")
done < <(find server src -type f \( -name '*.js' -o -name '*.jsx' \) -print0 2>/dev/null)

if [ ${#hardcoded_hits[@]} -gt 0 ]; then
  joined=$(printf ' | %s' "${hardcoded_hits[@]}")
  warnings+=("HARDCODED THRESHOLD ALERT — review before ending: ${joined:3}")
fi

# Patterns F/G (CumPL-diff violation, JS-toISOString trading-day-date bug) — added
# 2026-07-18 in a rule-prominence audit that found both had zero hook backing. Unlike
# A-E above, these scan the DIFF (unpushed commits + working tree, reusing $upstream
# from check 1), not the whole file — a whole-file scan found 15/20 pre-existing hits
# respectively, which would make this hook spam the same legacy findings every single
# session. Diff-only means only a genuinely NEW instance introduced this session/branch
# fires. Fixing/auditing the pre-existing hits is real, separate work (not done here).
fg_targets="$(printf '%s\n%s\n' \
  "$(git status --porcelain 2>/dev/null | awk '{ $1=""; print substr($0,2) }')" \
  "$([ -n "$upstream" ] && git diff --name-only "$upstream"...HEAD 2>/dev/null)" \
  | sed '/^$/d' | sort -u | grep -E '^(server|scripts)/.*\.(js|mjs)$')"

for f in $fg_targets; do
  [ -f "$f" ] || continue
  case "$f" in
    server/routes/dailyLogs.js|server/routes/stats.js|server/routes/dll.js) f_skip=1 ;;
    *) f_skip=0 ;;
  esac
  diff_added="$(git diff "$upstream"...HEAD -- "$f" 2>/dev/null | grep -E '^\+[^+]'; git diff HEAD -- "$f" 2>/dev/null | grep -E '^\+[^+]')"
  [ -z "$diff_added" ] && continue

  if [ "$f_skip" = 0 ]; then
    m=$(echo "$diff_added" | grep -E "$PATTERN_F" | grep -v "$PATTERN_F_EXCLUDE")
    [ -n "$m" ] && hardcoded_hits2+=("$f — new $PATTERN_F_LABEL: $m")
  fi

  case "$f" in
    scripts/archive/*) ;;
    *)
      m=$(echo "$diff_added" | grep -E "$PATTERN_G" | grep -v "$PATTERN_G_EXCLUDE")
      [ -n "$m" ] && hardcoded_hits2+=("$f — new $PATTERN_G_LABEL: $m")
      ;;
  esac

  # Pattern H: correct only for trades.entry_time/exit_time (genuinely UTC) — excluded here.
  case "$f" in
    scripts/archive/*|server/routes/backtest.js|scripts/daily_coaching.js) ;;
    *)
      m=$(echo "$diff_added" | grep -E "$PATTERN_H" | grep -v "$PATTERN_H_EXCLUDE")
      [ -n "$m" ] && hardcoded_hits2+=("$f — new $PATTERN_H_LABEL: $m")
      ;;
  esac
done

if [ ${#hardcoded_hits2[@]} -gt 0 ]; then
  joined2=$(printf ' | %s' "${hardcoded_hits2[@]}")
  warnings+=("NEW HARDCODED ANTI-PATTERN (this session) — review before ending: ${joined2:3}")
fi

# ── 5. Change-time performance guard (2026-10-19) ────────────────────────────
# The detection pass / shared-query files are where an innocent-looking change costs seconds per 15s poll (Postgres JIT, VIEW anchors, uncached
# per-pass lookups: see CLAUDE.md "Detection speed lessons"). Advisory only: it fires when one of the hot files changed (working tree or unpushed).
hot_re='^server/(routes/acd\.js|db\.js|index\.js|services/(queries|acdCandidateBuilder|touchQuality|levelProximityService|marketPulse)\.js)$'
# Fires only for a hot-file change that is NOT running yet: an uncommitted edit, or a commit newer than the live server's start. A change the running server
# already loaded is being watched by the in-server perf watch, so repeating this every turn (76 unpushed commits kept it firing forever, 2026-10-19) is noise.
hot_wt="$(git status --porcelain 2>/dev/null | awk '{ $1=""; print substr($0,2) }' | grep -E "$hot_re" | sort -u)"
hot_pending="$hot_wt"
srv_etimes="$(ps -eo etimes=,args= 2>/dev/null | awk '/node( .*)? server\/index\.js/ && !/grep/ {print $1; exit}')"
if [ -n "$srv_etimes" ] && [ -n "${upstream:-}" ]; then
  srv_start=$(( $(date +%s) - srv_etimes ))
  while IFS= read -r hf; do
    [ -z "$hf" ] && continue
    ct="$(git log -1 --format=%ct "$upstream"..HEAD -- "$hf" 2>/dev/null)"
    [ -n "$ct" ] && [ "$ct" -gt "$srv_start" ] && hot_pending="$(printf '%s\n%s' "$hot_pending" "$hf")"
  done < <(printf '%s\n' "${unpushed_files:-}" | grep -E "$hot_re" | sort -u)
else
  hot_pending="$(printf '%s\n%s' "$hot_pending" "$(printf '%s\n' "${unpushed_files:-}" | grep -E "$hot_re")")"   # no live server found: keep the old, conservative behaviour
fi
hot_changed="$(printf '%s\n' "$hot_pending" | sed '/^$/d' | sort -u | tr '\n' ' ')"
if [ -n "${hot_changed// /}" ]; then
  warnings+=("PERFORMANCE GUARD — hot-path file(s) changed: ${hot_changed}. After the restart the app watches this change itself until RTH and Globex have each been seen for an hour (perf_snapshots, compared with the previous sha's numbers). If the change is meant to make something faster, register that BEFORE restarting: node scripts/perf_expect.mjs <metric> down \"why\". Afterwards run 'node scripts/perf_report.mjs' (per-git-sha medians for DB busy %, detection pass ms, loop stalls, poll outages, row-to-order delay). Any new query on this path should be checked with 'node scripts/explain_check.mjs \"<sql>\"' (flags full scans of big tables and cast-wrapped filters), and a per-pass lookup that is stable for the day belongs in getCached(DAY_CACHE_TTL). The in-server watch raises the 'SLOWER SINCE LAST CHANGE' banner on its own if a metric leaves its pre-change range for 2+ snapshots, and writes a VERDICT when the watch ends.")
fi

# ── 5. Research organization (user, 2026-11-04: everything stays organized as tests are added) ──
# Fails when a new prereg/scope/design doc is missing from docs/RESEARCH_INDEX.md, a Monitor & Learning card has no next-step entry,
# a register row lacks a next test or retire rule, or a recent look has no claim. Fix: node scripts/build_research_index.mjs, then the item named.
org_out="$(timeout 30 node scripts/check_research_organized.mjs 2>&1 | grep -E '^(- |[0-9]+ PROBLEM)' | head -12)"
if [ -n "$org_out" ]; then
  warnings+=("RESEARCH ORGANIZATION CHECK (scripts/check_research_organized.mjs): ${org_out}")
fi

# ── Output ─────────────────────────────────────────────────────────────────────
[ ${#warnings[@]} -eq 0 ] && exit 0

# Found 2026-07-18 (while verifying this session's own additions): the hand-rolled sed
# escaping here (s/\\/\\\\/g; s/"/\\"/g; s/\n/\\n/g, dating to commit de3e407,
# 2026-07-09) has always mishandled warnings containing REAL embedded newlines (e.g. a
# multi-line grep hit spanning several source lines, which several Pattern E hits do) --
# sed processes line-by-line and can't collapse an actual newline inside a value with a
# plain s/\n/.../ substitution (that only works on a literal 2-char "\n" already in the
# text, not a real line break, without first N-joining lines). Produced invalid JSON
# (jq: "Invalid string: control characters...") whenever that happened, silently --
# nothing surfaces a Stop hook's own malformed output to anyone. jq -n --arg handles
# all of this correctly by construction (proper JSON string escaping, real newlines
# included), so build the message that way instead of by hand.
message="$(printf '%s\n' "${warnings[@]}")"
[ "$stop_active" = "true" ] && exit 0
state="${STOP_HOOK_STATE:-.claude/logs/stop_hook_last.sha}"
sha="$(printf '%s' "$message" | sha256sum | cut -c1-64)"
[ -f "$state" ] && [ "$(cat "$state" 2>/dev/null)" = "$sha" ] && exit 0
mkdir -p "$(dirname "$state")" 2>/dev/null; printf '%s' "$sha" > "$state"
jq -n --arg msg "STOP-HOOK CHECKS (handled by Claude; the user asked not to relay them, 2026-12-08). Resolve each item yourself (fix it, or record why no change is needed), then end with ONE short line to the user saying what you did; do not paste these back to them.
$message" '{decision: "block", reason: $msg}'
exit 0
