// TapeLens: four Sierra Chart studies that ask WHY price moved, built 2026-12-10.
// A new file next to ExecutionTapeState.cpp (that file is untouched). Rules mirror scripts/tape_state/states.py line by line, which replays them on our
// recorded .depth files so the colors can be checked on past days before use.
//
//   1. TapeLens: Who Moved It          (price graph) colors each bar by its cause and marks refill prices. The ENGINE: the other three read it.
//        TOOK UP / TOOK DN       big move, the book ahead was mostly traded through (aggressive orders did it)
//        PULLED UP / PULLED DN   big move, the book ahead was mostly cancelled (resting orders stepped away; little effort)
//        BUYERS ABSORBED         busy bar, heavy net buying, price did not follow (sellers held)
//        SELLERS ABSORBED        busy bar, heavy net selling, price did not follow (buyers held)
//        QUIET THIN              slow bar and a thin book (moves here are cheap and unreliable)
//        Refill marks (dashes)   a price where >= 3x the most size ever shown there traded in one bar, and that size is in the top 3% (hidden or reloading orders);
//                                carried forward while price has not traded through it. Orange-red = sellers refilling, cyan = buyers refilling.
//        Pull triangles          on every PULLED bar: small / medium / LARGE by contracts pulled vs the last 300 pulls (LARGE also needs >= 75% of the book cancelled)
//        Full color / line / metric explanations: each study's Description button in Sierra (sc.StudyDescription below).
//        Tested 2026-12-10 (register rows 439, 440): absorbed bars alone and large pulls alone did not predict direction in RTH; a reading aid, not a signal.
//   2. TapeLens: Book Fuel             (lower pane) resting size on K levels each side, and per bar whether bids/asks were added or pulled
//   3. TapeLens: Activity              (lower pane) how busy each bar is vs the same time of day; bar speed on volume charts, volume on time charts
//   4. TapeLens: Execution HUD         (price graph, optional) live spread and touch size vs their own last 30 minutes (not a fixed tick count)
//
// Baselines: a value is ranked (midrank percentile, ties count half) against the same 30-minute time-of-day slot over the previous N trading days plus
// today's earlier bars; with too few, against the last L bars. Load at least 11 days of data in the chart so the time-of-day baseline exists.
// Settings needed: chart time zone New York; Volume At Price Multiplier 1; market depth recording on (the study sets MaintainHistoricalMarketDepthData);
// Intraday Data Storage Time Unit = 1 Tick for exact bar times and bid/ask volume. A session's first bar (after the daily halt) gets no state.

#include "sierrachart.h"
#include <vector>
#include <deque>
#include <utility>
#include <climits>
#include <cmath>
#include <algorithm>

SCDLLName("TapeLens")

namespace TL
{
    enum
    {
        ST_NONE = 0, ST_TOOK_UP = 1, ST_TOOK_DN = -1, ST_PULL_UP = 2, ST_PULL_DN = -2,
        ST_BUYERS_ABSORBED = 3, ST_SELLERS_ABSORBED = -3, ST_QUIET = 4
    };

    // Engine subgraph indexes (read by the pane studies and the HUD through sc.GetStudyArrayUsingID)
    enum
    {
        SG_TOOK_UP = 0, SG_TOOK_DN, SG_PULL_UP, SG_PULL_DN, SG_BUY_ABS, SG_SELL_ABS, SG_QUIET,
        SG_REFILL_ASK, SG_REFILL_BID,
        SG_STATE, SG_ACT_PCT, SG_MOVE_PCT, SG_AGG_PCT, SG_DEPTH_PCT, SG_PULL_SHARE, SG_FLOW, SG_BID_K, SG_ASK_K, SG_REFILLED, SG_BAR_SECONDS, SG_DELTA_FRAC,
        SG_PULLED_N, SG_PULLTRI_UP_S, SG_PULLTRI_UP_M, SG_PULLTRI_UP_L, SG_PULLTRI_DN_S, SG_PULLTRI_DN_M, SG_PULLTRI_DN_L,   // appended 2026-12-10: indexes above are read by the pane studies, keep them fixed
        SG_COUNT
    };

    const int MIN_TAIL = 30;

    float MidRank(const std::vector<float>& Vals, float X)
    {
        if (Vals.empty()) return -1.0f;
        int Less = 0, Eq = 0;
        for (float v : Vals) { if (v < X) ++Less; else if (v == X) ++Eq; }
        return 100.0f * (Less + 0.5f * Eq) / static_cast<float>(Vals.size());
    }

    struct Baseline
    {
        std::vector<std::pair<int, float>> Slot[48];   // (trade date, value), dates ascending
        std::deque<float> Tail;
        int TailMax = 300;

        void Clear() { for (auto& s : Slot) s.clear(); Tail.clear(); }

        // Rank against slot values dated >= CutoffDate (previous N days + today); else the rolling tail; -1 = not enough history
        float Rank(int CutoffDate, int SlotIdx, float X, int MinSlot) const
        {
            std::vector<float> v;
            for (const auto& e : Slot[SlotIdx]) if (e.first >= CutoffDate) v.push_back(e.second);
            if (static_cast<int>(v.size()) >= MinSlot) return MidRank(v, X);
            if (static_cast<int>(Tail.size()) >= MIN_TAIL) return MidRank(std::vector<float>(Tail.begin(), Tail.end()), X);
            return -1.0f;
        }
        void Add(int Date, int SlotIdx, float X)
        {
            Slot[SlotIdx].push_back(std::make_pair(Date, X));
            Tail.push_back(X);
            while (static_cast<int>(Tail.size()) > TailMax) Tail.pop_front();
        }
        void Prune(int CutoffDate)
        {
            for (auto& s : Slot)
            {
                size_t n = 0;
                while (n < s.size() && s[n].first < CutoffDate) ++n;
                if (n > 0) s.erase(s.begin(), s.begin() + n);
            }
        }
    };

    struct Engine
    {
        Baseline Act, Move, Agg, Depth;
        std::deque<float> RefA, RefB;
        std::deque<float> Pulls;       // contracts pulled on recent PULLED bars (ranks the big-pull markers)
        std::vector<int> Dates;        // distinct trade dates seen, ascending
        int LastAdded = -1;            // last bar index whose values are in the baselines
        void Clear() { Act.Clear(); Move.Clear(); Agg.Clear(); Depth.Clear(); RefA.clear(); RefB.clear(); Pulls.clear(); Dates.clear(); LastAdded = -1; }
        void SetTail(int L) { Act.TailMax = Move.TailMax = Agg.TailMax = Depth.TailMax = L; }
    };

    struct Book { bool Ok = false; int BB = 0, BA = 0, BidK = 0, AskK = 0; };

    // The book at the END of a bar from Sierra's depth bars: best bid = highest tick with a Last bid size, best ask = lowest tick with a Last ask size.
    Book BookAt(c_ACSILDepthBars* d, int Bar, int K)
    {
        Book b;
        if (d == nullptr || Bar < 0 || !d->DepthDataExistsAt(Bar)) return b;
        int t = d->GetBarLowestPriceTickIndex(Bar), bb = INT_MIN, ba = INT_MAX, guard = 0;
        do
        {
            if (d->GetLastBidQuantity(Bar, t) > 0 && t > bb) bb = t;
            if (d->GetLastAskQuantity(Bar, t) > 0 && t < ba) ba = t;
        } while (++guard < 20000 && d->GetNextHigherPriceTickIndex(Bar, t));
        if (bb == INT_MIN || ba == INT_MAX) return b;
        b.Ok = true; b.BB = bb; b.BA = ba;
        for (int k = 0; k < K; ++k) { b.BidK += d->GetLastBidQuantity(Bar, bb - k); b.AskK += d->GetLastAskQuantity(Bar, ba + k); }
        return b;
    }

    // The engine's study ID: the input if set, else the first study on this chart named "TapeLens: Who Moved It" (0 = not found).
    // Without this, an unset input (0) silently reads the chart's own price data (study ID 0 is the base graph).
    int EngineID(SCStudyInterfaceRef sc, SCInputRef In)
    {
        int id = static_cast<int>(In.GetStudyID());
        if (id <= 0) id = sc.GetStudyIDByName(sc.ChartNumber, "TapeLens: Who Moved It", 0);
        return id > 0 ? id : 0;
    }

    int TradeDate(const SCDateTime& T, int SessionStartHour) { return T.GetDate() + (T.GetHour() >= SessionStartHour ? 1 : 0); }
    int SlotOf(const SCDateTime& T) { return T.GetHour() * 2 + T.GetMinute() / 30; }
}

/*============================================================================
    Study 1: TapeLens: Who Moved It (the engine)
----------------------------------------------------------------------------*/
SCSFExport scsf_TapeLensWhoMovedIt(SCStudyInterfaceRef sc)
{
    using namespace TL;
    SCInputRef In_K            = sc.Input[0];
    SCInputRef In_Days         = sc.Input[1];
    SCInputRef In_Lookback     = sc.Input[2];
    SCInputRef In_MinSlot      = sc.Input[3];
    SCInputRef In_SessionHour  = sc.Input[4];
    SCInputRef In_ActMode      = sc.Input[5];
    SCInputRef In_BigMove      = sc.Input[6];
    SCInputRef In_Eff          = sc.Input[7];
    SCInputRef In_PullShare    = sc.Input[8];
    SCInputRef In_WallAct      = sc.Input[9];
    SCInputRef In_WallAgg      = sc.Input[10];
    SCInputRef In_WallFollow   = sc.Input[11];
    SCInputRef In_QuietAct     = sc.Input[12];
    SCInputRef In_QuietDepth   = sc.Input[13];
    SCInputRef In_RefillX      = sc.Input[14];
    SCInputRef In_RefillRank   = sc.Input[15];
    SCInputRef In_ClosedOnly   = sc.Input[16];
    SCInputRef In_ShowRefill   = sc.Input[17];
    SCInputRef In_BigPull      = sc.Input[18];
    SCInputRef In_RefillCarry  = sc.Input[19];
    SCInputRef In_MedPull      = sc.Input[20];
    SCInputRef In_LargeShare   = sc.Input[21];
    SCInputRef In_ShowSmall    = sc.Input[22];

    if (sc.SetDefaults)
    {
        sc.GraphName = "TapeLens: Who Moved It";
        sc.StudyDescription =
            "<b>TapeLens: Who Moved It</b> colors each price bar by WHY price moved, from the recorded order book and the bid/ask volume. "
            "It is the engine: Book Fuel, Activity and the HUD read it (they find it on the same chart by themselves).<br><br>"
            "<b>BAR COLORS</b> (the whole bar, wick included)<br>"
            "<b>Green = TOOK UP</b>: a big up move where aggressive buyers traded through most of the sell orders resting ahead. Real effort moved it.<br>"
            "<b>Red = TOOK DOWN</b>: a big down move where aggressive sellers traded through most of the buy orders resting ahead.<br>"
            "<b>Blue = PULLED UP</b>: a big up move where most of the sell orders ahead were CANCELLED, not bought. Sellers stepped away; price rose with little effort.<br>"
            "<b>Pink = PULLED DOWN</b>: a big down move where most of the buy orders ahead were cancelled. Buyers stepped away.<br>"
            "<b>Orange = BUYERS ABSORBED</b>: a busy bar with heavy net buying, but price did not go up. Sellers held the price (often reloading their offers).<br>"
            "<b>Purple = SELLERS ABSORBED</b>: a busy bar with heavy net selling, but price did not go down. Buyers held the price.<br>"
            "<b>Dark grey = QUIET THIN</b>: a slow bar and a thin book. Moves here are cheap and unreliable.<br>"
            "<b>Normal bar color</b>: nothing notable.<br>"
            "A 'big move' = the bar's close-to-close move ranks in the top 20% for this time of day AND is at least half the bar's range. "
            "Took vs Pulled: of the orders that disappeared in front of price, at least half CANCELLED = Pulled, otherwise Took. "
            "Pulled is inferred (start size - size still there - size traded); Sierra does not report cancels order by order, and orders added during the bar hide some cancelling.<br><br>"
            "<b>TRIANGLES</b> (on every Pulled bar, sized by how much was pulled)<br>"
            "Blue triangle under the bar = sell orders pulled, price rose. Pink triangle over the bar = buy orders pulled, price fell.<br>"
            "<b>Small</b> = fewer contracts than most recent pulls. <b>Medium</b> = more than half of recent pulls. "
            "<b>LARGE</b> = top 20% of recent pulls AND at least 75% of the book ahead cancelled. Ranked against the last 300 pulled bars. "
            "On NQ a pull is usually 13-23 contracts (the 10 levels ahead hold about 26); the largest seen was 87.<br><br>"
            "<b>DASHES</b> (refill prices)<br>"
            "<b>Orange-red dash</b> = sellers refilling: at that price at least 3x the most size ever shown there traded in one bar, and that size is in the top 3%. "
            "Hidden or reloading sell orders. <b>Cyan dash</b> = buyers refilling (bid side). A dash carries forward (up to N bars) while price has not traded through it.<br><br>"
            "<b>WHAT IT IS FOR</b>: reading the fight at a level you already trade: a side holding it (orange/purple, a dash), a real break (green/red), "
            "or a break because orders left (blue/pink). Tested 2026-12-10 on 85 recorded NQ days: absorbed bars alone and large pulls alone did NOT predict "
            "the next move's direction in RTH. The colors describe a bar; they are not signals by themselves.<br><br>"
            "<b>SETTINGS</b>: every cutoff is a percentile against the same 30-minute slot of the last N days (else the last L bars); load 11+ days. "
            "Needs chart time zone New York (time slots and the 18:00 session start), Volume At Price Multiplier 1, 1-tick data storage, and an NQ chart "
            "(MNQ has no recorded book here, so no Took/Pulled, triangles or dashes on MNQ). A session's first bar gets no color.";
        sc.AutoLoop = 0;
        sc.GraphRegion = 0;
        sc.ValueFormat = VALUEFORMAT_INHERITED;
        sc.ScaleRangeType = SCALE_SAMEASREGION;
        sc.MaintainHistoricalMarketDepthData = 1;
        sc.MaintainVolumeAtPriceData = 1;
        sc.MaintainAdditionalChartDataArrays = 1;

        struct { int Idx; const char* Name; unsigned int Color; } Bars[] = {
            { SG_TOOK_UP,   "Took Up (aggressive buying)",     RGB(0, 200, 90) },
            { SG_TOOK_DN,   "Took Down (aggressive selling)",  RGB(230, 50, 60) },
            { SG_PULL_UP,   "Pulled Up (asks stepped away)",   RGB(80, 170, 255) },
            { SG_PULL_DN,   "Pulled Down (bids stepped away)", RGB(255, 120, 200) },
            { SG_BUY_ABS,   "Buyers Absorbed (sellers held)",  RGB(255, 150, 0) },
            { SG_SELL_ABS,  "Sellers Absorbed (buyers held)",  RGB(170, 110, 255) },
            { SG_QUIET,     "Quiet Thin",                      RGB(90, 95, 110) } };
        for (auto& b : Bars)
        {
            SCSubgraphRef s = sc.Subgraph[b.Idx];
            s.Name = b.Name; s.DrawStyle = DRAWSTYLE_COLOR_BAR; s.PrimaryColor = b.Color;   // whole bar (wick too): candle-fill alone vanished on narrow bars
            s.SecondaryColor = b.Color; s.SecondaryColorUsed = 1; s.DrawZeros = 0;
        }
        sc.Subgraph[SG_REFILL_ASK].Name = "Refill: sellers reloading (ask)";
        sc.Subgraph[SG_REFILL_ASK].DrawStyle = DRAWSTYLE_DASH;
        sc.Subgraph[SG_REFILL_ASK].PrimaryColor = RGB(255, 90, 30);
        sc.Subgraph[SG_REFILL_ASK].LineWidth = 5;
        sc.Subgraph[SG_REFILL_ASK].DrawZeros = 0;
        sc.Subgraph[SG_REFILL_BID].Name = "Refill: buyers reloading (bid)";
        sc.Subgraph[SG_REFILL_BID].DrawStyle = DRAWSTYLE_DASH;
        sc.Subgraph[SG_REFILL_BID].PrimaryColor = RGB(0, 220, 230);
        sc.Subgraph[SG_REFILL_BID].LineWidth = 5;
        sc.Subgraph[SG_REFILL_BID].DrawZeros = 0;
        struct { int Idx; const char* Name; unsigned int Style; unsigned int Color; int Width; } Tri[] = {
            { SG_PULLTRI_UP_S, "Pull up, small (asks pulled)",  DRAWSTYLE_TRIANGLE_UP,   RGB(80, 170, 255), 3 },
            { SG_PULLTRI_UP_M, "Pull up, medium",               DRAWSTYLE_TRIANGLE_UP,   RGB(80, 170, 255), 6 },
            { SG_PULLTRI_UP_L, "Pull up, LARGE",                DRAWSTYLE_TRIANGLE_UP,   RGB(120, 200, 255), 11 },
            { SG_PULLTRI_DN_S, "Pull down, small (bids pulled)", DRAWSTYLE_TRIANGLE_DOWN, RGB(255, 120, 200), 3 },
            { SG_PULLTRI_DN_M, "Pull down, medium",             DRAWSTYLE_TRIANGLE_DOWN, RGB(255, 120, 200), 6 },
            { SG_PULLTRI_DN_L, "Pull down, LARGE",              DRAWSTYLE_TRIANGLE_DOWN, RGB(255, 160, 220), 11 } };
        for (auto& t : Tri)
        {
            SCSubgraphRef g = sc.Subgraph[t.Idx];
            g.Name = t.Name; g.DrawStyle = static_cast<SubgraphDrawStyles>(t.Style); g.PrimaryColor = t.Color; g.LineWidth = t.Width; g.DrawZeros = 0;
        }

        struct { int Idx; const char* Name; } Reads[] = {
            { SG_STATE, "State (1/-1 took, 2/-2 pulled, 3/-3 absorbed, 4 quiet)" }, { SG_ACT_PCT, "Activity %ile" }, { SG_MOVE_PCT, "Move %ile" },
            { SG_AGG_PCT, "One-sidedness %ile" }, { SG_DEPTH_PCT, "Book depth %ile" }, { SG_PULL_SHARE, "Pulled share of the book ahead" },
            { SG_FLOW, "Book flow (+ bids added / asks pulled)" }, { SG_BID_K, "Bid size on K levels" }, { SG_ASK_K, "Ask size on K levels" },
            { SG_REFILLED, "Absorbing side refilled (1 yes / 0 no / -1 no book)" }, { SG_BAR_SECONDS, "Bar seconds" }, { SG_DELTA_FRAC, "Delta / volume" },
            { SG_PULLED_N, "Contracts pulled ahead of a big move" } };
        for (auto& r : Reads)
        {
            SCSubgraphRef s = sc.Subgraph[r.Idx];
            s.Name = r.Name; s.DrawStyle = DRAWSTYLE_IGNORE; s.PrimaryColor = RGB(220, 220, 220); s.DrawZeros = 1;
        }

        In_K.Name = "Book levels per side (K)";                         In_K.SetInt(10);          In_K.SetIntLimits(2, 40);
        In_Days.Name = "Time-of-day baseline: previous trading days";    In_Days.SetInt(10);       In_Days.SetIntLimits(1, 60);
        In_Lookback.Name = "Fallback baseline: last N bars";             In_Lookback.SetInt(300);  In_Lookback.SetIntLimits(50, 5000);
        In_MinSlot.Name = "Min values in a time-of-day slot";            In_MinSlot.SetInt(30);    In_MinSlot.SetIntLimits(5, 1000);
        In_SessionHour.Name = "Session start hour (chart time zone)";    In_SessionHour.SetInt(18); In_SessionHour.SetIntLimits(0, 23);
        In_ActMode.Name = "Activity measure";
        In_ActMode.SetCustomInputStrings("Auto (speed on volume/tick bars, volume on time bars);Bar speed;Bar volume");
        In_ActMode.SetCustomInputIndex(0);
        In_BigMove.Name = "Big move: move %ile at least";                In_BigMove.SetFloat(80.0f);
        In_Eff.Name = "Big move: |close change| / true range at least";  In_Eff.SetFloat(0.5f);
        In_PullShare.Name = "Pulled if cancelled share of the book ahead at least"; In_PullShare.SetFloat(0.5f);
        In_WallAct.Name = "Absorbed: activity %ile at least";            In_WallAct.SetFloat(70.0f);
        In_WallAgg.Name = "Absorbed: one-sidedness %ile at least";       In_WallAgg.SetFloat(80.0f);
        In_WallFollow.Name = "Absorbed: or move %ile at most";           In_WallFollow.SetFloat(40.0f);
        In_QuietAct.Name = "Quiet: activity %ile at most";               In_QuietAct.SetFloat(25.0f);
        In_QuietDepth.Name = "Quiet: book depth %ile at most";           In_QuietDepth.SetFloat(25.0f);
        In_RefillX.Name = "Refill: traded at least X times the most shown"; In_RefillX.SetFloat(3.0f);
        In_RefillRank.Name = "Refill: traded size %ile at least";        In_RefillRank.SetFloat(97.0f);
        In_ClosedOnly.Name = "Color closed bars only";                   In_ClosedOnly.SetYesNo(1);
        In_ShowRefill.Name = "Show refill dashes";                       In_ShowRefill.SetYesNo(1);
        In_BigPull.Name = "Pull triangle LARGE: contracts pulled %ile at least"; In_BigPull.SetFloat(80.0f);
        In_LargeShare.Name = "Pull triangle LARGE: and cancelled share of the book ahead at least"; In_LargeShare.SetFloat(0.75f);
        In_MedPull.Name = "Pull triangle medium: contracts pulled %ile at least"; In_MedPull.SetFloat(50.0f);
        In_ShowSmall.Name = "Show small pull triangles";                In_ShowSmall.SetYesNo(1);
        In_RefillCarry.Name = "Refill dash: carry forward up to N bars";  In_RefillCarry.SetInt(6); In_RefillCarry.SetIntLimits(0, 100);
        return;
    }

    Engine* E = static_cast<Engine*>(sc.GetPersistentPointer(1));
    if (sc.LastCallToFunction)
    {
        if (E != nullptr) { delete E; sc.SetPersistentPointer(1, nullptr); }
        return;
    }
    if (E == nullptr) { E = new Engine(); sc.SetPersistentPointer(1, E); }
    if (sc.ArraySize <= 0) return;

    const int K = In_K.GetInt(), D = In_Days.GetInt(), MinSlot = In_MinSlot.GetInt(), SessHour = In_SessionHour.GetInt();
    bool SpeedMode = false;
    {
        int m = In_ActMode.GetIndex();
        if (m == 1) SpeedMode = true;
        else if (m == 0)
        {
            n_ACSIL::s_BarPeriod bp; sc.GetBarPeriodParameters(bp);
            SpeedMode = (bp.IntradayChartBarPeriodType != IBPT_DAYS_MINS_SECS);
        }
    }

    int Start = sc.UpdateStartIndex;
    if (sc.IsFullRecalculation || Start == 0 || Start <= E->LastAdded)
    {
        // the baselines are cumulative: a recalculation from earlier than the last added bar rebuilds them from bar 0
        E->Clear(); E->SetTail(In_Lookback.GetInt()); Start = 0;
    }
    if (Start > E->LastAdded + 1) Start = E->LastAdded + 1;   // the bar that just closed gets its final pass

    c_ACSILDepthBars* Dp = sc.GetMarketDepthBars();
    int& r_Warned = sc.GetPersistentInt(2);
    if (sc.VolumeAtPriceMultiplier != 1 && !r_Warned)
    {
        sc.AddMessageToLog("TapeLens: set Chart Settings >> Volume At Price Multiplier to 1; with a larger multiplier the per-price volume merges ticks and the book windows / refill marks are approximate.", 1);
        r_Warned = 1;
    }
    const float TickSize = sc.TickSize > 0 ? sc.TickSize : 0.25f;

    for (int i = Start; i < sc.ArraySize; ++i)
    {
        for (int s = 0; s < SG_COUNT; ++s) sc.Subgraph[s][i] = 0.0f;
        const bool Closed = (i < sc.ArraySize - 1);
        const SCDateTime T0 = sc.BaseDateTimeIn[i];
        const int Td = TradeDate(T0, SessHour), Slot = SlotOf(T0);
        if (E->Dates.empty() || E->Dates.back() != Td)
        {
            E->Dates.push_back(Td);
            if (static_cast<int>(E->Dates.size()) > D + 1)
            {
                int Cut = E->Dates[E->Dates.size() - 1 - D];
                E->Act.Prune(Cut); E->Move.Prune(Cut); E->Agg.Prune(Cut); E->Depth.Prune(Cut);
            }
        }
        const int Cutoff = static_cast<int>(E->Dates.size()) > D ? E->Dates[E->Dates.size() - 1 - D] : INT_MIN;
        // a session's first bar is not compared with the previous session's last bar: the daily halt clears the book (no state, no baseline entry)
        if (i == 0 || TradeDate(sc.BaseDateTimeIn[i - 1], SessHour) != Td)
        {
            if (Closed && i > E->LastAdded) E->LastAdded = i;
            continue;
        }
        const int j = i - 1;

        // ---- bar inputs (ticks) ----
        const int Ci = static_cast<int>(sc.PriceValueToTicks(sc.Close[i])), Cj = static_cast<int>(sc.PriceValueToTicks(sc.Close[j]));
        const int Hi = static_cast<int>(sc.PriceValueToTicks(sc.High[i])), Lo = static_cast<int>(sc.PriceValueToTicks(sc.Low[i]));
        const int Move = Ci - Cj, AMove = Move >= 0 ? Move : -Move;
        const int TR = (Hi > Cj ? Hi : Cj) - (Lo < Cj ? Lo : Cj);
        const float Eff = static_cast<float>(AMove) / static_cast<float>(TR > 1 ? TR : 1);
        const float Vol = sc.Volume[i], Buy = sc.AskVolume[i], Sell = sc.BidVolume[i];
        const float DFrac = Vol > 0 ? (Buy - Sell) / Vol : 0.0f;
        const float Secs = static_cast<float>((sc.BaseDataEndDateTime[i] - sc.BaseDateTimeIn[i]).GetAsDouble() * 86400.0 + 1.0);
        const float Act = SpeedMode ? 1.0f / (Secs > 0.001f ? Secs : 0.001f) : Vol;
        sc.Subgraph[SG_BAR_SECONDS][i] = Secs;
        sc.Subgraph[SG_DELTA_FRAC][i] = DFrac;

        // ---- book: end of the previous bar (what stood ahead) and end of this bar ----
        const Book Bj = BookAt(Dp, j, K), Bi = BookAt(Dp, i, K);
        const bool HasBook = Bj.Ok && Bi.Ok;
        int AskWNow = 0, BidWNow = 0; float BuyW = 0, SellW = 0;
        float RefATraded = -1, RefAShown = 0, RefAPrice = 0, RefBTraded = -1, RefBShown = 0, RefBPrice = 0, BestA = -1e30f, BestB = -1e30f;
        if (Bi.Ok)
        {
            const int n = static_cast<int>(sc.VolumeAtPriceForBars->GetSizeAtBarIndex(i));
            for (int v = 0; v < n; ++v)
            {
                const s_VolumeAtPriceV2* p = nullptr;
                if (!sc.VolumeAtPriceForBars->GetVAPElementAtIndex(i, v, &p) || p == nullptr) break;
                const float Price = p->PriceInTicks * TickSize;
                const int t = Dp->PriceToTickIndex(Price);
                const float A = static_cast<float>(p->AskVolume), B = static_cast<float>(p->BidVolume);
                if (Bj.Ok && t >= Bj.BA && t < Bj.BA + K) BuyW += A;
                if (Bj.Ok && t <= Bj.BB && t > Bj.BB - K) SellW += B;
                if (A > 0)
                {
                    const float Shown = static_cast<float>(Dp->GetMaxAskQuantity(i, t));
                    // best = largest (traded - 2 x shown); ties -> larger traded, then lower price (VAP runs low to high; same rule as states.py)
                    if (A - 2 * Shown > BestA || (A - 2 * Shown == BestA && A > RefATraded)) { BestA = A - 2 * Shown; RefATraded = A; RefAShown = Shown; RefAPrice = Price; }
                }
                if (B > 0)
                {
                    const float Shown = static_cast<float>(Dp->GetMaxBidQuantity(i, t));
                    if (B - 2 * Shown > BestB || (B - 2 * Shown == BestB && B > RefBTraded)) { BestB = B - 2 * Shown; RefBTraded = B; RefBShown = Shown; RefBPrice = Price; }
                }
            }
            if (Bj.Ok)
                for (int k = 0; k < K; ++k) { AskWNow += Dp->GetLastAskQuantity(i, Bj.BA + k); BidWNow += Dp->GetLastBidQuantity(i, Bj.BB - k); }
        }

        // ---- ranks against the time-of-day baseline (bars before i only) ----
        const float ActPct = E->Act.Rank(Cutoff, Slot, Act, MinSlot);
        const float MovePct = E->Move.Rank(Cutoff, Slot, static_cast<float>(AMove), MinSlot);
        const float AggPct = E->Agg.Rank(Cutoff, Slot, std::fabs(DFrac), MinSlot);
        const float Depth = Bi.Ok ? static_cast<float>(Bi.BidK + Bi.AskK) : -1.0f;
        const float DepthPct = Bi.Ok ? E->Depth.Rank(Cutoff, Slot, Depth, MinSlot) : -1.0f;
        sc.Subgraph[SG_ACT_PCT][i] = ActPct; sc.Subgraph[SG_MOVE_PCT][i] = MovePct; sc.Subgraph[SG_AGG_PCT][i] = AggPct; sc.Subgraph[SG_DEPTH_PCT][i] = DepthPct;
        if (Bi.Ok) { sc.Subgraph[SG_BID_K][i] = static_cast<float>(Bi.BidK); sc.Subgraph[SG_ASK_K][i] = static_cast<float>(Bi.AskK); }

        // ---- classify ----
        int State = ST_NONE;
        if (ActPct >= 0 && MovePct >= 0 && AggPct >= 0)
        {
            const bool Big = MovePct >= In_BigMove.GetFloat() && Eff >= In_Eff.GetFloat();
            if (Big && HasBook)
            {
                float Cons, Pulled;
                if (Move > 0) { Cons = BuyW;  Pulled = static_cast<float>(Bj.AskK) - AskWNow - BuyW; }
                else          { Cons = SellW; Pulled = static_cast<float>(Bj.BidK) - BidWNow - SellW; }
                if (Pulled < 0) Pulled = 0;
                const float Share = (Pulled + Cons) > 0 ? Pulled / (Pulled + Cons) : 0.0f;
                sc.Subgraph[SG_PULL_SHARE][i] = Share;
                sc.Subgraph[SG_PULLED_N][i] = Pulled;
                State = (Share >= In_PullShare.GetFloat() ? 2 : 1) * (Move > 0 ? 1 : -1);
            }
            else if (!Big && ActPct >= In_WallAct.GetFloat() && AggPct >= In_WallAgg.GetFloat() && DFrac != 0.0f
                     && (Move * (DFrac > 0 ? 1 : -1) <= 0 || MovePct <= In_WallFollow.GetFloat()))
            {
                State = DFrac > 0 ? ST_BUYERS_ABSORBED : ST_SELLERS_ABSORBED;
                sc.Subgraph[SG_REFILLED][i] = -1.0f;   // -1 = no book to tell
                if (HasBook)
                {
                    const bool Refilled = DFrac > 0 ? (AskWNow + BuyW - Bj.AskK) >= 0 : (BidWNow + SellW - Bj.BidK) >= 0;
                    sc.Subgraph[SG_REFILLED][i] = Refilled ? 1.0f : 0.0f;
                }
            }
            else if (DepthPct >= 0 && ActPct <= In_QuietAct.GetFloat() && DepthPct <= In_QuietDepth.GetFloat())
                State = ST_QUIET;
        }
        if (HasBook)
            sc.Subgraph[SG_FLOW][i] = (BidWNow + SellW - Bj.BidK) - (AskWNow + BuyW - Bj.AskK);   // + = bids added / asks pulled

        // ---- refill marks: rank the traded size against the last L refill candidates ----
        bool MarkA = false, MarkB = false;
        if (RefATraded > 0 && static_cast<int>(E->RefA.size()) >= MIN_TAIL)
            MarkA = RefATraded >= In_RefillX.GetFloat() * (RefAShown > 1 ? RefAShown : 1)
                    && MidRank(std::vector<float>(E->RefA.begin(), E->RefA.end()), RefATraded) >= In_RefillRank.GetFloat();
        if (RefBTraded > 0 && static_cast<int>(E->RefB.size()) >= MIN_TAIL)
            MarkB = RefBTraded >= In_RefillX.GetFloat() * (RefBShown > 1 ? RefBShown : 1)
                    && MidRank(std::vector<float>(E->RefB.begin(), E->RefB.end()), RefBTraded) >= In_RefillRank.GetFloat();

        // ---- pull size tier: rank this bar's pulled contracts against recent PULLED bars (bars before i only) ----
        int PullTier = 0;   // 0 none, 1 small, 2 medium, 3 large
        if (State == ST_PULL_UP || State == ST_PULL_DN)
        {
            PullTier = 1;
            if (static_cast<int>(E->Pulls.size()) >= MIN_TAIL)
            {
                const float R = MidRank(std::vector<float>(E->Pulls.begin(), E->Pulls.end()), sc.Subgraph[SG_PULLED_N][i]);
                if (R >= In_BigPull.GetFloat() && sc.Subgraph[SG_PULL_SHARE][i] >= In_LargeShare.GetFloat()) PullTier = 3;
                else if (R >= In_MedPull.GetFloat()) PullTier = 2;
            }
        }

        const bool Show = Closed || !In_ClosedOnly.GetYesNo();
        sc.Subgraph[SG_STATE][i] = Show ? static_cast<float>(State) : 0.0f;
        if (Show)
        {
            const float C = sc.Close[i];
            switch (State)
            {
                case ST_TOOK_UP: sc.Subgraph[SG_TOOK_UP][i] = C; break;
                case ST_TOOK_DN: sc.Subgraph[SG_TOOK_DN][i] = C; break;
                case ST_PULL_UP: sc.Subgraph[SG_PULL_UP][i] = C; break;
                case ST_PULL_DN: sc.Subgraph[SG_PULL_DN][i] = C; break;
                case ST_BUYERS_ABSORBED: sc.Subgraph[SG_BUY_ABS][i] = C; break;
                case ST_SELLERS_ABSORBED: sc.Subgraph[SG_SELL_ABS][i] = C; break;
                case ST_QUIET: sc.Subgraph[SG_QUIET][i] = C; break;
                default: break;
            }
            if (In_ShowRefill.GetYesNo())
            {
                // a new dash starts at age 0; otherwise the previous bar's dash carries while price has not traded through it
                SCFloatArrayRef AgeA = sc.Subgraph[SG_REFILL_ASK].Arrays[0], AgeB = sc.Subgraph[SG_REFILL_BID].Arrays[0];
                const float PrevA = sc.Subgraph[SG_REFILL_ASK][j], PrevB = sc.Subgraph[SG_REFILL_BID][j];
                const float Carry = static_cast<float>(In_RefillCarry.GetInt());
                if (MarkA) { sc.Subgraph[SG_REFILL_ASK][i] = RefAPrice; AgeA[i] = 0; }
                else if (PrevA > 0 && AgeA[j] < Carry && sc.High[i] <= PrevA) { sc.Subgraph[SG_REFILL_ASK][i] = PrevA; AgeA[i] = AgeA[j] + 1; }
                if (MarkB) { sc.Subgraph[SG_REFILL_BID][i] = RefBPrice; AgeB[i] = 0; }
                else if (PrevB > 0 && AgeB[j] < Carry && sc.Low[i] >= PrevB) { sc.Subgraph[SG_REFILL_BID][i] = PrevB; AgeB[i] = AgeB[j] + 1; }
            }
            if (PullTier >= 2 || (PullTier == 1 && In_ShowSmall.GetYesNo()))
            {
                const float Off = 2.0f * TickSize;
                if (State == ST_PULL_UP) sc.Subgraph[PullTier == 3 ? SG_PULLTRI_UP_L : PullTier == 2 ? SG_PULLTRI_UP_M : SG_PULLTRI_UP_S][i] = sc.Low[i] - Off;
                else sc.Subgraph[PullTier == 3 ? SG_PULLTRI_DN_L : PullTier == 2 ? SG_PULLTRI_DN_M : SG_PULLTRI_DN_S][i] = sc.High[i] + Off;
            }
        }

        // ---- a closed bar joins the baselines exactly once ----
        if (Closed && i > E->LastAdded)
        {
            E->Act.Add(Td, Slot, Act); E->Move.Add(Td, Slot, static_cast<float>(AMove)); E->Agg.Add(Td, Slot, std::fabs(DFrac));
            if (Bi.Ok) E->Depth.Add(Td, Slot, Depth);
            if (RefATraded > 0) { E->RefA.push_back(RefATraded); while (static_cast<int>(E->RefA.size()) > In_Lookback.GetInt()) E->RefA.pop_front(); }
            if (RefBTraded > 0) { E->RefB.push_back(RefBTraded); while (static_cast<int>(E->RefB.size()) > In_Lookback.GetInt()) E->RefB.pop_front(); }
            if (State == ST_PULL_UP || State == ST_PULL_DN) { E->Pulls.push_back(sc.Subgraph[SG_PULLED_N][i]); while (static_cast<int>(E->Pulls.size()) > In_Lookback.GetInt()) E->Pulls.pop_front(); }
            E->LastAdded = i;
        }
    }
}

/*============================================================================
    Study 2: TapeLens: Book Fuel (lower pane). Reads the engine.
----------------------------------------------------------------------------*/
SCSFExport scsf_TapeLensBookFuel(SCStudyInterfaceRef sc)
{
    using namespace TL;
    SCSubgraphRef Sg_Flow = sc.Subgraph[0];
    SCSubgraphRef Sg_Bid  = sc.Subgraph[1];
    SCSubgraphRef Sg_Ask  = sc.Subgraph[2];
    SCSubgraphRef Sg_Zero = sc.Subgraph[3];
    SCInputRef In_Engine  = sc.Input[0];

    if (sc.SetDefaults)
    {
        sc.GraphName = "TapeLens: Book Fuel";
        sc.StudyDescription =
            "<b>TapeLens: Book Fuel</b> shows the ORDERS WAITING in the book, and whether they are arriving or leaving.<br><br>"
            "<b>Green line</b> = buy orders resting on the K price levels below the best bid, at the end of each bar (own scale).<br>"
            "<b>Red line</b> = sell orders resting on the K levels above the best ask.<br>"
            "<b>Bars around zero</b> = book flow during the bar, AFTER taking out what traded, so it shows orders placed or cancelled, not fills:<br>"
            "&nbsp;&nbsp;<b>Teal (above zero)</b> = buy orders added and/or sell orders pulled: the book leans up.<br>"
            "&nbsp;&nbsp;<b>Salmon (below zero)</b> = sell orders added and/or buy orders pulled: the book leans down.<br><br>"
            "<b>HOW TO READ IT</b>: at a level, is the defending side staying (its line holds or rises) or leaving (its line drops, flow against it)? "
            "A thin book in front of price lets the same trading push price further: on 12 replayed days, quiet bars with a thin book were followed by about 25% "
            "bigger 10-bar moves (a lean, partly because slow 500-volume bars also mean more clock time). A book leaning one way did NOT predict direction "
            "on 104 recorded days (tested 2026-12-03).<br>"
            "Finds TapeLens: Who Moved It on this chart by itself (leave 'Engine study' unset). Needs the NQ chart (recorded book).";
        sc.AutoLoop = 0;
        sc.GraphRegion = 1;
        sc.CalculationPrecedence = LOW_PREC_LEVEL;
        Sg_Flow.Name = "Book flow"; Sg_Flow.DrawStyle = DRAWSTYLE_BAR; Sg_Flow.PrimaryColor = RGB(0, 190, 170); Sg_Flow.SecondaryColor = RGB(240, 110, 100);
        Sg_Flow.SecondaryColorUsed = 1; Sg_Flow.AutoColoring = AUTOCOLOR_POSNEG; Sg_Flow.LineWidth = 3; Sg_Flow.DrawZeros = 0;
        Sg_Bid.Name = "Bid size (K levels)"; Sg_Bid.DrawStyle = DRAWSTYLE_LINE; Sg_Bid.PrimaryColor = RGB(60, 200, 110); Sg_Bid.LineWidth = 2; Sg_Bid.DrawZeros = 0;
        Sg_Ask.Name = "Ask size (K levels)"; Sg_Ask.DrawStyle = DRAWSTYLE_LINE; Sg_Ask.PrimaryColor = RGB(235, 80, 90); Sg_Ask.LineWidth = 2; Sg_Ask.DrawZeros = 0;
        Sg_Zero.Name = "Zero"; Sg_Zero.DrawStyle = DRAWSTYLE_LINE; Sg_Zero.LineStyle = LINESTYLE_DOT; Sg_Zero.PrimaryColor = RGB(110, 115, 130); Sg_Zero.DrawZeros = 1;
        Sg_Zero.DisplayNameValueInWindowsFlags = 0;
        In_Engine.Name = "Engine study (leave unset = find TapeLens: Who Moved It)"; In_Engine.SetStudyID(0);
        return;
    }
    const int Eng = EngineID(sc, In_Engine);
    if (Eng == 0) return;   // engine not on this chart: draw nothing rather than the price graph's data
    SCFloatArray Flow, Bid, Ask;
    sc.GetStudyArrayUsingID(Eng, SG_FLOW, Flow);
    sc.GetStudyArrayUsingID(Eng, SG_BID_K, Bid);
    sc.GetStudyArrayUsingID(Eng, SG_ASK_K, Ask);
    if (Flow.GetArraySize() == 0) return;
    int Start = sc.UpdateStartIndex > 0 ? sc.UpdateStartIndex - 1 : 0;
    for (int i = Start; i < sc.ArraySize && i < Flow.GetArraySize(); ++i)
    {
        Sg_Flow[i] = Flow[i]; Sg_Bid[i] = Bid[i]; Sg_Ask[i] = Ask[i]; Sg_Zero[i] = 0.0f;
    }
}

/*============================================================================
    Study 3: TapeLens: Activity (lower pane). Reads the engine.
----------------------------------------------------------------------------*/
SCSFExport scsf_TapeLensActivity(SCStudyInterfaceRef sc)
{
    using namespace TL;
    SCSubgraphRef Sg_Act   = sc.Subgraph[0];
    SCSubgraphRef Sg_Agg   = sc.Subgraph[1];
    SCSubgraphRef Sg_Hi    = sc.Subgraph[2];
    SCSubgraphRef Sg_Lo    = sc.Subgraph[3];
    SCSubgraphRef Sg_Secs  = sc.Subgraph[4];
    SCInputRef In_Engine   = sc.Input[0];

    if (sc.SetDefaults)
    {
        sc.GraphName = "TapeLens: Activity";
        sc.StudyDescription =
            "<b>TapeLens: Activity</b> shows the TRADING itself: how busy and how one-sided each bar was, compared with the same time of day over the last N days.<br><br>"
            "<b>Bar height (0-100)</b> = how busy the bar was. On volume or tick charts this is BAR SPEED (a 500-volume bar that fills in 5 seconds ranks high; "
            "every bar has the same volume there, so volume says nothing). On time charts it is volume. "
            "Above the <b>70</b> dotted line = unusually busy; below the <b>25</b> dotted line = unusually slow.<br>"
            "<b>Bar color</b> = the same verdict as the price bar in Who Moved It: green took up, red took down, blue pulled up, pink pulled down, "
            "orange buyers absorbed, purple sellers absorbed, dark grey quiet thin, plain grey nothing notable.<br>"
            "<b>Yellow line</b> = how one-sided the trading was (|ask volume - bid volume| / volume, as a percentile): high = nearly all aggressive buying, or nearly all selling.<br><br>"
            "<b>HOW TO READ IT</b>: it says how much weight a bar deserves, not which way. A color on a tall, one-sided bar counts more than the same color on a short one. "
            "Absorption needs both panes: heavy one-sided trading here while the defending side's line in Book Fuel holds.<br>"
            "Finds TapeLens: Who Moved It on this chart by itself (leave 'Engine study' unset).";
        sc.AutoLoop = 0;
        sc.GraphRegion = 2;
        sc.CalculationPrecedence = LOW_PREC_LEVEL;
        sc.ScaleRangeType = SCALE_USERDEFINED; sc.ScaleRangeTop = 105.0f; sc.ScaleRangeBottom = -5.0f;
        Sg_Act.Name = "Activity %ile"; Sg_Act.DrawStyle = DRAWSTYLE_BAR; Sg_Act.PrimaryColor = RGB(105, 115, 130); Sg_Act.LineWidth = 3; Sg_Act.DrawZeros = 0;
        Sg_Agg.Name = "One-sidedness %ile"; Sg_Agg.DrawStyle = DRAWSTYLE_LINE; Sg_Agg.PrimaryColor = RGB(255, 205, 60); Sg_Agg.LineWidth = 1; Sg_Agg.DrawZeros = 0;
        Sg_Hi.Name = "70"; Sg_Hi.DrawStyle = DRAWSTYLE_LINE; Sg_Hi.LineStyle = LINESTYLE_DOT; Sg_Hi.PrimaryColor = RGB(150, 110, 130); Sg_Hi.DisplayNameValueInWindowsFlags = 0;
        Sg_Lo.Name = "25"; Sg_Lo.DrawStyle = DRAWSTYLE_LINE; Sg_Lo.LineStyle = LINESTYLE_DOT; Sg_Lo.PrimaryColor = RGB(90, 120, 150); Sg_Lo.DisplayNameValueInWindowsFlags = 0;
        Sg_Secs.Name = "Bar seconds"; Sg_Secs.DrawStyle = DRAWSTYLE_IGNORE; Sg_Secs.PrimaryColor = RGB(220, 220, 220);
        In_Engine.Name = "Engine study (leave unset = find TapeLens: Who Moved It)"; In_Engine.SetStudyID(0);
        return;
    }
    const int Eng = EngineID(sc, In_Engine);
    if (Eng == 0) return;
    SCFloatArray Act, Agg, State, Secs;
    sc.GetStudyArrayUsingID(Eng, SG_ACT_PCT, Act);
    sc.GetStudyArrayUsingID(Eng, SG_AGG_PCT, Agg);
    sc.GetStudyArrayUsingID(Eng, SG_STATE, State);
    sc.GetStudyArrayUsingID(Eng, SG_BAR_SECONDS, Secs);
    if (Act.GetArraySize() == 0) return;
    int Start = sc.UpdateStartIndex > 0 ? sc.UpdateStartIndex - 1 : 0;
    for (int i = Start; i < sc.ArraySize && i < Act.GetArraySize(); ++i)
    {
        Sg_Act[i] = Act[i] > 0 ? Act[i] : 0.0f; Sg_Agg[i] = Agg[i] > 0 ? Agg[i] : 0.0f; Sg_Hi[i] = 70.0f; Sg_Lo[i] = 25.0f; Sg_Secs[i] = Secs[i];
        unsigned int C = RGB(105, 115, 130);
        switch (static_cast<int>(State[i]))
        {
            case ST_TOOK_UP: C = RGB(0, 200, 90); break;            case ST_TOOK_DN: C = RGB(230, 50, 60); break;
            case ST_PULL_UP: C = RGB(80, 170, 255); break;          case ST_PULL_DN: C = RGB(255, 120, 200); break;
            case ST_BUYERS_ABSORBED: C = RGB(255, 150, 0); break;   case ST_SELLERS_ABSORBED: C = RGB(170, 110, 255); break;
            case ST_QUIET: C = RGB(90, 95, 110); break;             default: break;
        }
        Sg_Act.DataColor[i] = C;
    }
}

/*============================================================================
    Study 4: TapeLens: Execution HUD (price graph, live). Spread and touch size judged against their own last 30 minutes.
----------------------------------------------------------------------------*/
namespace TL
{
    struct HudRing
    {
        std::deque<std::pair<double, int>> Spread, Touch;   // (time in days, value), one sample per second
        double LastSample = 0.0;
        void Push(double Now, int Sp, int To, double WindowSec)
        {
            if (LastSample > 0.0 && (Now - LastSample) * 86400.0 < 1.0) return;
            LastSample = Now;
            Spread.push_back(std::make_pair(Now, Sp)); Touch.push_back(std::make_pair(Now, To));
            while (!Spread.empty() && (Now - Spread.front().first) * 86400.0 > WindowSec) Spread.pop_front();
            while (!Touch.empty() && (Now - Touch.front().first) * 86400.0 > WindowSec) Touch.pop_front();
        }
        static int Quantile(const std::deque<std::pair<double, int>>& Q, float P)
        {
            if (Q.empty()) return -1;
            std::vector<int> v; v.reserve(Q.size());
            for (const auto& e : Q) v.push_back(e.second);
            std::sort(v.begin(), v.end());
            size_t k = static_cast<size_t>(P * (v.size() - 1) + 0.5f);
            return v[k];
        }
    };

    const char* StateName(int s)
    {
        switch (s)
        {
            case ST_TOOK_UP: return "TOOK UP";            case ST_TOOK_DN: return "TOOK DOWN";
            case ST_PULL_UP: return "PULLED UP";          case ST_PULL_DN: return "PULLED DOWN";
            case ST_BUYERS_ABSORBED: return "BUYERS ABSORBED (sellers held)";
            case ST_SELLERS_ABSORBED: return "SELLERS ABSORBED (buyers held)";
            case ST_QUIET: return "QUIET THIN";           default: return "normal";
        }
    }
}

SCSFExport scsf_TapeLensExecutionHUD(SCStudyInterfaceRef sc)
{
    using namespace TL;
    SCInputRef In_Engine   = sc.Input[0];
    SCInputRef In_Window   = sc.Input[1];
    SCInputRef In_Levels   = sc.Input[2];
    SCInputRef In_X        = sc.Input[3];
    SCInputRef In_Y        = sc.Input[4];
    SCInputRef In_Font     = sc.Input[5];

    if (sc.SetDefaults)
    {
        sc.GraphName = "TapeLens: Execution HUD";
        sc.StudyDescription =
            "<b>TapeLens: Execution HUD</b> (optional) is a live box: is now a bad moment for a market order?<br>"
            "<b>Spread</b> and the <b>size at the best bid/ask</b> are judged against their OWN last 30 minutes, not a fixed tick count "
            "(on NQ the spread is often 2-3 ticks all day, so a fixed 'max 2 ticks' rule cries wolf). Wide spread or thin size at the touch = use a limit order. "
            "It also shows the engine's verdict on the last closed bar.<br>"
            "It reads the live book of THIS chart's symbol: put it on the chart of the contract you actually trade. Finds Who Moved It by itself.";
        sc.AutoLoop = 0;
        sc.GraphRegion = 0;
        sc.UsesMarketDepthData = 1;
        sc.CalculationPrecedence = LOW_PREC_LEVEL;
        sc.Subgraph[0].Name = "unused"; sc.Subgraph[0].DrawStyle = DRAWSTYLE_IGNORE;
        In_Engine.Name = "Engine study (leave unset = find TapeLens: Who Moved It)"; In_Engine.SetStudyID(0);
        In_Window.Name = "Normal = last N minutes";       In_Window.SetInt(30); In_Window.SetIntLimits(5, 240);
        In_Levels.Name = "Book levels per side";           In_Levels.SetInt(10); In_Levels.SetIntLimits(1, 40);
        In_X.Name = "HUD horizontal position (1-100)";     In_X.SetInt(99); In_X.SetIntLimits(1, 100);
        In_Y.Name = "HUD vertical position (1-100)";       In_Y.SetInt(96); In_Y.SetIntLimits(1, 100);
        In_Font.Name = "HUD font size";                    In_Font.SetInt(10); In_Font.SetIntLimits(7, 24);
        return;
    }

    int& r_Line = sc.GetPersistentInt(1);
    HudRing* R = static_cast<HudRing*>(sc.GetPersistentPointer(1));
    if (sc.LastCallToFunction)
    {
        if (r_Line != 0) { sc.DeleteUserDrawnACSDrawing(sc.ChartNumber, r_Line); r_Line = 0; }
        if (R != nullptr) { delete R; sc.SetPersistentPointer(1, nullptr); }
        return;
    }
    if (R == nullptr) { R = new HudRing(); sc.SetPersistentPointer(1, R); }
    if (sc.ArraySize <= 0) return;

    const double TickSize = sc.TickSize > 0 ? sc.TickSize : 0.25;
    const int Levels = In_Levels.GetInt();
    double BestBid = 0, BestAsk = 0; int BidTouch = 0, AskTouch = 0, BidK = 0, AskK = 0;
    s_MarketDepthEntry e;
    const int nb = sc.GetBidMarketDepthNumberOfLevels(), na = sc.GetAskMarketDepthNumberOfLevels();
    for (int l = 0; l < nb && l < Levels; ++l)
        if (sc.GetBidMarketDepthEntryAtLevel(e, l) && e.Quantity > 0)
        { if (l == 0) { BestBid = e.Price; BidTouch = static_cast<int>(e.Quantity); } BidK += static_cast<int>(e.Quantity); }
    for (int l = 0; l < na && l < Levels; ++l)
        if (sc.GetAskMarketDepthEntryAtLevel(e, l) && e.Quantity > 0)
        { if (l == 0) { BestAsk = e.Price; AskTouch = static_cast<int>(e.Quantity); } AskK += static_cast<int>(e.Quantity); }

    const bool HasQuote = BestBid > 0 && BestAsk > 0 && BestAsk > BestBid;
    const int Spread = HasQuote ? static_cast<int>(std::llround((BestAsk - BestBid) / TickSize)) : -1;
    const int Touch = BidTouch + AskTouch;
    const double Now = sc.CurrentSystemDateTime.GetAsDouble();
    if (HasQuote) R->Push(Now, Spread, Touch, In_Window.GetInt() * 60.0);

    const int SpMed = HudRing::Quantile(R->Spread, 0.5f), Sp90 = HudRing::Quantile(R->Spread, 0.9f);
    const int ToMed = HudRing::Quantile(R->Touch, 0.5f), To10 = HudRing::Quantile(R->Touch, 0.1f);
    const bool Warm = R->Spread.size() >= 60;

    const char* Verdict = "NORMAL"; unsigned int Col = RGB(45, 225, 130);
    if (!HasQuote) { Verdict = "NO QUOTE"; Col = RGB(255, 85, 95); }
    else if (!Warm) { Verdict = "LEARNING (needs 1 min)"; Col = RGB(200, 200, 210); }
    else if (Spread > Sp90 && Spread > SpMed) { Verdict = "SPREAD WIDE vs normal: use a limit"; Col = RGB(255, 85, 95); }
    else if (Touch <= To10 && Touch < ToMed) { Verdict = "THIN AT THE TOUCH: a market order may slip"; Col = RGB(255, 195, 50); }

    int LastState = 0; float LastAct = -1, LastAgg = -1;
    const int Eng = EngineID(sc, In_Engine);
    if (Eng != 0 && sc.ArraySize >= 2)
    {
        SCFloatArray St, Ac, Ag;
        sc.GetStudyArrayUsingID(Eng, SG_STATE, St);
        sc.GetStudyArrayUsingID(Eng, SG_ACT_PCT, Ac);
        sc.GetStudyArrayUsingID(Eng, SG_AGG_PCT, Ag);
        const int k = sc.ArraySize - 2;
        if (St.GetArraySize() > k) { LastState = static_cast<int>(St[k]); LastAct = Ac[k]; LastAgg = Ag[k]; }
    }

    SCString Txt;
    Txt.Format("EXEC: %s\nSpread %dt (normal %dt, wide >%dt)  |  Touch %d x %d (normal %d)\nBook %d lvls: %d bid x %d ask\nLast bar: %s  |  activity %.0f  one-sided %.0f",
        Verdict, Spread, SpMed, Sp90, BidTouch, AskTouch, ToMed, Levels, BidK, AskK, Eng ? StateName(LastState) : "(Who Moved It not on this chart)", LastAct, LastAgg);

    if (r_Line != 0 && sc.UserDrawnChartDrawingExists(sc.ChartNumber, r_Line) == 0) r_Line = 0;
    s_UseTool T;
    T.Clear();
    T.ChartNumber = sc.ChartNumber;
    T.DrawingType = DRAWING_STATIONARY_TEXT;
    T.Region = sc.GraphRegion;
    T.AddAsUserDrawnDrawing = 1;
    T.AllowSaveToChartbook = 0;
    T.UseRelativeVerticalValues = 1;
    T.BeginDateTime = In_X.GetInt();
    T.BeginValue = static_cast<float>(In_Y.GetInt());
    T.TextAlignment = DT_TOP | DT_RIGHT;
    T.Color = Col;
    T.FontBackColor = RGB(16, 20, 26);
    T.TransparentLabelBackground = 0;
    T.FontSize = In_Font.GetInt();
    T.FontBold = 1;
    T.Text = Txt;
    T.AddMethod = UTAM_ADD_OR_ADJUST;
    if (r_Line != 0) T.LineNumber = r_Line;
    sc.UseTool(T);
    r_Line = T.LineNumber;
}
