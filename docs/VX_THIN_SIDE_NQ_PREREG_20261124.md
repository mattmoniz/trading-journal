# VIX liquidity drying up on one side -> where NQ goes (prereg, 2026-11-24)

Family: `vx_thin_side_nq_20261124`. Code: `scripts/vx_flow/vx_thin_side_explore.py` (trade proxy), `scripts/vx_flow/vx_book_features.py` (depth features).
Origin: user 2026-11-24: "i want to know if theres anything to be said for vix depth drying up in a certain direction and where the market goes".

## Part A: trade-based proxy (testable now, 12 months of VX ticks)
Directional price impact over VX 1-min bars [t-L-15, t-L-1]: up-impact = sum of positive trade-to-trade VX price changes / ask (buyer) volume; down-impact = sum of |negative changes| / bid (seller) volume (same contract, consecutive trades). THIN_ABOVE = log((up_impact + e) / (down_impact + e)), e = 1e-4. High = offers above VIX are thin (VIX moves up easily) = 'drying up above'.
Outcome: NQ points close[t-1] -> close[t+29]. OLS on z(THIN_ABOVE) + z(NQ past 15-min return) + z(VX 15-min change) + z(VX aggressor flow), decision points every 15 min, RTH (09:45..15:30) and Globex (18:30..09:00) separately, 90% day-block bootstrap, thirds.
Expected sign NEGATIVE (VIX can rise easily -> NQ down); tested two-sided.
Windows: explore 2026-06-15..2026-11-24; sealed 2026-01-27..2026-06-14 (one look for this family, frozen cell written first).
Tests: primary L15 RTH, L15 GLX (Holm 0.10); secondary L0 RTH, L0 GLX. Ledger tests 4.

## Part B: real VIX book (depth) - DESCRIPTIVE ONLY until >= 20 sessions
Book rebuilt from `MarketDepthData/VX*_FUT_CFE.*.depth` (exchange timestamps): per minute, bid size within 10 ticks (0.50) below the best bid and ask size within 10 ticks above the best ask; BOOK_THIN_ABOVE = change over 15 min of log(bid_depth / ask_depth) (asks thinning relative to bids -> positive). Features saved to `scratch/vx_book/vx_book_minutes.csv` and refreshed as files accrue.
Now (2026-11-24, ~5 sessions, 3 RTH): Spearman vs NQ 30-min forward is REPORTED, never a verdict (hr-008).
FROZEN for the real test at >= 20 sessions with >= 15 RTH: the same OLS as Part A with BOOK_THIN_ABOVE in place of THIN_ABOVE (plus THIN_ABOVE as a control), L15 and L0, RTH and Globex, Holm over the two L15 cells; forward data only (sessions after 2026-11-24 are the test; the 5 seen sessions are excluded).

## Next-step tree
- Part A passes (Holm, thirds agree) -> frozen sealed confirm; if confirmed, Part B becomes the live-measurable version and a SHADOW gate prereg follows.
- Part A fails -> Part B still runs at 20 sessions (the book can see pulled walls that trades cannot, J67 point 3).

## Amendment 1 (2026-11-24, after Hydrogen J68 section 3 and the merged program; still NO outcome read; supersedes Part A above)
Part A as run (`scripts/vx_flow/vx_thin_4b.py --part 5A`):
- Impact on 1-MINUTE VX closes (no trade-to-trade bounce): up = sum of positive 1-min close changes / ask volume, down = sum of |negative| changes / bid volume, over VX bars [t-L-15, t-L-1]. THIN_ABOVE = log((up + e) / (down + e)), e = half the trailing-20-session median of (up + down) per session type (no fixed constant, hr-003).
- Data floor: ask and bid volume each >= trailing-20-session P25 of that side's 15-min volume (data-derived) else the point is dropped.
- Controls (row 158 ctl2 from the start): NQ return over the VX window, NQ return since, VX 15-min change, VX aggressor flow.
- Outcome: NQ close[t-1] -> close[t+29] divided by the trailing-20-session median 30-min NQ close range (vol-normalised); raw points, thirds, top-5-days share alongside.
- Primaries (Holm 0.10 over 4): THIN_ABOVE main effect L15 RTH / Globex (expected NEGATIVE: VIX easy to push up -> NQ down), and the INTERACTION flow x THIN_ABOVE L15 RTH / Globex (user's heatmap story: VIX buying into thin offers = swept vs into thick offers = absorbed; expected NEGATIVE). Lag 0 secondary. Extra look logged for the 2 interaction tests.
- Sealed (2026-01-27..06-14) only through the program gatekeeper.
Part B unchanged except: directional verdict at >= 60 forward sessions; ~20 sessions = blind plumbing + collinearity only (J68); features per program door 5B (BOOK_IMBAL_Z primary, change secondary, total depth control, wall-pull, the user's Ratio + band on the VIX book).

## Part A result (looks 518, 529): NOT SHOWN
L15 RTH THIN_ABOVE +0.027 (CI90 -0.080..0.116, p 0.77), flow x THIN -0.025 (-0.061..0.010, p 0.25); Globex THIN +0.008, flow x THIN +0.003; lag 0 null. None Holm. Part B open (blind checks ~20 sessions, verdict >= 60). Note: a later fix in the shared script (zero-weight days in the day-FE path, inf guards) does not touch the 5A path (no FE; no inf occurred, the run completed).
