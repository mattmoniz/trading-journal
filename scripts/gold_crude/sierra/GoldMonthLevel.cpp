// GoldMonthLevel: gold's fresh monthly level, traded WITH the move to the 13:30 ET close (register rows 392 / 395 / 482). Built 2026-12-13.
// A NEW file next to ExecutionTapeState.cpp and TapeLens.cpp (both untouched). DISPLAY ONLY: this study places NO orders.
// Source of truth: scripts/gold_crude/sierra/GoldMonthLevel.cpp in the trading-journal repo (copied to ACS_Source to build).
//
// The rule (stage E's confirmed rule, as stage H's Python computes it; parity port: scripts/gold_crude/sierra/gold_month_level_port.py):
//   1. Seven levels a calendar month, from the PRIOR calendar month of this chart's own contract: P = (H+L+C)/3, R1 = 2P-L, S1 = 2P-H, R2 = P+(H-L),
//      S2 = P-(H-L), the prior month's high (PMH) and low (PML). H / L over days with >= 300 one-minute bars (17:00-17:59 ET excluded), C = the last close
//      before 13:30 ET on the last such day; the prior month needs >= 12 such days. Rounded to the tick.
//   2. Each level's FIRST touch of the month during 08:20-13:30 ET: a closed minute whose high-low holds the level, the minute before it (same trade date)
//      not closing on it. Counted only if the level had NOT traded at ANY hour earlier in the month (FRESH). A level that traded first outside those hours, or
//      whose first touch was not fresh, is marked USED (grey) and gives no trade.
//   3. Trade WITH the move: from below = LONG, from above = SHORT; entry = the touch minute's close; exit = the close of the last minute before 13:30 ET.
//      No stop, no target. Shown in dollars for one micro (MGC 10 a point) net of a 3.60 round trip (inputs).
// Chart needed: ONE gold contract (the front, e.g. GCG27 or MGCG27; NOT a continuous / back-adjusted chart), 1-minute bars, chart time zone New York,
// Days To Load >= 70 so last month is complete. Trade date = 18:00 ET to 17:00 ET. The research rolled contracts by volume and dropped roll days; on a
// single-contract chart the days before this contract became the front still count toward 'already traded'. The paper log (row 395) is the official count.

#include "sierrachart.h"
#include <vector>
#include <cmath>
#include <algorithm>

SCDLLName("GoldMonthLevel")

namespace GML
{
    const int NLV = 7;
    const char* NAMES[NLV] = { "MP", "MR1", "MS1", "MR2", "MS2", "PMH", "PML" };     // stage_h.M_LEVELS order

    struct Day   { int TD = 0, MK = 0, First = 0, Last = 0, Count = 0, SettleIdx = -1; long long Ht = LLONG_MIN, Lt = LLONG_MAX; };
    struct Fire  { int Level = 0, Day = 0, TouchIdx = 0, Side = 0, ExitIdx = -1; bool Fresh = false, Closed = false; long long Xt = 0; double Entry = 0, Exit = 0; };
    struct State { std::vector<int> Labels; int LastSize = -1; int StatusLine = 0, OpenLine = 0; };

    int OffOf(const SCDateTime& T) { int w = T.GetHour() * 60 + T.GetMinute(); return ((w - 1080) % 1440 + 1440) % 1440; }
    int OffHHMM(int HHMM) { int w = (HHMM / 100) * 60 + HHMM % 100; return ((w - 1080) % 1440 + 1440) % 1440; }
    long long Ticks(double Px, double Tick) { return static_cast<long long>(std::floor(Px / Tick + 0.5)); }
}

SCSFExport scsf_GoldMonthLevel(SCStudyInterfaceRef sc)
{
    using namespace GML;
    SCInputRef In_PitStart = sc.Input[0];
    SCInputRef In_PitEnd   = sc.Input[1];
    SCInputRef In_MinBars  = sc.Input[2];
    SCInputRef In_MinDays  = sc.Input[3];
    SCInputRef In_Usd      = sc.Input[4];
    SCInputRef In_Cost     = sc.Input[5];
    SCInputRef In_Alert    = sc.Input[6];
    SCInputRef In_History  = sc.Input[7];
    SCInputRef In_Font     = sc.Input[8];
    const int SG_LONG = NLV, SG_SHORT = NLV + 1, SG_EXIT = NLV + 2, SG_USED = NLV + 3, SG_PNL = NLV + 4;

    if (sc.SetDefaults)
    {
        sc.GraphName = "Gold Month Level (fresh monthly level, with the move to 13:30)";
        sc.StudyDescription = "Gold's fresh monthly level rule (trading-journal register rows 392 / 395). Seven levels from last month (pivot, R1/S1, R2/S2, "
            "last month's high / low). The first 08:20-13:30 ET touch of a level the month has not traded at any hour yet = a trade WITH the move (from below "
            "LONG, from above SHORT) at that minute's close, out at the last minute before 13:30. No stop, no target. Grey = level already used. DISPLAY ONLY, "
            "no orders. Needs ONE gold contract (front month, not continuous), 1-minute bars, New York time zone, Days To Load >= 70.";
        sc.GraphRegion = 0;
        sc.AutoLoop = 0;
        sc.UpdateAlways = 0;
        sc.ValueFormat = VALUEFORMAT_INHERITED;

        In_PitStart.Name = "Main session start (HHMM, ET)"; In_PitStart.SetInt(820);
        In_PitEnd.Name = "Main session end = settlement (HHMM, ET)"; In_PitEnd.SetInt(1330);
        In_MinBars.Name = "Min 1-minute bars for a level day"; In_MinBars.SetInt(300);
        In_MinDays.Name = "Min level days in last month"; In_MinDays.SetInt(12);
        In_Usd.Name = "Dollars a point (MGC 10, GC 100)"; In_Usd.SetFloat(10.0f);
        In_Cost.Name = "Cost a round trip ($)"; In_Cost.SetFloat(3.6f);
        In_Alert.Name = "Alert sound number on a fire (0 = off)"; In_Alert.SetInt(1); In_Alert.SetIntLimits(0, 50);
        In_History.Name = "Show earlier months (computed on THIS contract, even when it was not the front: not the official count)"; In_History.SetYesNo(0);
        In_Font.Name = "Label font size"; In_Font.SetInt(9); In_Font.SetIntLimits(6, 20);

        const struct { const char* N; COLORREF C; } L[NLV] = {
            { "MP (monthly pivot)", RGB(255, 200, 40) }, { "MR1", RGB(255, 120, 90) }, { "MS1", RGB(60, 200, 190) }, { "MR2", RGB(235, 70, 70) },
            { "MS2", RGB(40, 150, 230) }, { "PMH (last month high)", RGB(235, 235, 235) }, { "PML (last month low)", RGB(190, 190, 190) } };
        for (int i = 0; i < NLV; ++i)
        {
            SCSubgraphRef s = sc.Subgraph[i];
            s.Name = L[i].N; s.DrawStyle = DRAWSTYLE_DASH; s.PrimaryColor = L[i].C; s.LineWidth = 2; s.DrawZeros = 0;
        }
        sc.Subgraph[SG_LONG].Name = "Fire LONG";   sc.Subgraph[SG_LONG].DrawStyle = DRAWSTYLE_ARROW_UP;    sc.Subgraph[SG_LONG].PrimaryColor = RGB(40, 220, 90);  sc.Subgraph[SG_LONG].LineWidth = 4;  sc.Subgraph[SG_LONG].DrawZeros = 0;
        sc.Subgraph[SG_SHORT].Name = "Fire SHORT"; sc.Subgraph[SG_SHORT].DrawStyle = DRAWSTYLE_ARROW_DOWN; sc.Subgraph[SG_SHORT].PrimaryColor = RGB(250, 70, 70); sc.Subgraph[SG_SHORT].LineWidth = 4; sc.Subgraph[SG_SHORT].DrawZeros = 0;
        sc.Subgraph[SG_EXIT].Name = "Exit (13:30)"; sc.Subgraph[SG_EXIT].DrawStyle = DRAWSTYLE_SQUARE;     sc.Subgraph[SG_EXIT].PrimaryColor = RGB(255, 220, 0);  sc.Subgraph[SG_EXIT].LineWidth = 6;  sc.Subgraph[SG_EXIT].DrawZeros = 0;
        sc.Subgraph[SG_USED].Name = "First touch, level already traded (no trade)"; sc.Subgraph[SG_USED].DrawStyle = DRAWSTYLE_X; sc.Subgraph[SG_USED].PrimaryColor = RGB(130, 130, 130); sc.Subgraph[SG_USED].LineWidth = 3; sc.Subgraph[SG_USED].DrawZeros = 0;
        sc.Subgraph[SG_PNL].Name = "Trade net $ (at the exit bar)"; sc.Subgraph[SG_PNL].DrawStyle = DRAWSTYLE_IGNORE; sc.Subgraph[SG_PNL].DrawZeros = 0;
        return;
    }

    State*& St = reinterpret_cast<State*&>(sc.GetPersistentPointer(1));
    if (sc.LastCallToFunction)
    {
        if (St != nullptr) { delete St; St = nullptr; }
        return;
    }
    if (St == nullptr) St = new State;
    if (sc.IsFullRecalculation) { St->Labels.clear(); St->LastSize = -1; St->StatusLine = 0; St->OpenLine = 0; }   // non-user ACS drawings are deleted by Sierra on a full recalculation

    const int N = sc.ArraySize;
    if (N < 2) return;
    if (sc.SecondsPerBar != 60 && sc.IsFullRecalculation)
        sc.AddMessageToLog("Gold Month Level: this study needs a 1-minute chart (levels, touches and the 13:30 exit are minute rules).", 1);

    const double Tick = sc.TickSize > 0 ? sc.TickSize : 0.1;
    const int Pit0 = OffHHMM(In_PitStart.GetInt()), Pit1 = OffHHMM(In_PitEnd.GetInt());
    const int LastClosed = (sc.GetBarHasClosedStatus(N - 1) == BHCS_BAR_HAS_CLOSED) ? N - 1 : N - 2;   // touches are judged on CLOSED minutes only
    const bool NewBar = (N != St->LastSize);

    // ---- days (trade date 18:00-17:00 ET, weekdays, 17:00-17:59 excluded) ----
    std::vector<Day> Days;
    std::vector<int> DayOf(N, -1), Off(N, 0);
    std::vector<long long> Ht(N), Lt(N), Ct(N);
    for (int i = 0; i < N; ++i)
    {
        const SCDateTime T = sc.BaseDateTimeIn[i];
        Off[i] = OffOf(T);
        Ht[i] = Ticks(sc.High[i], Tick); Lt[i] = Ticks(sc.Low[i], Tick); Ct[i] = Ticks(sc.Close[i], Tick);
        if (Off[i] >= 1380) continue;
        const int TD = T.GetDate() + (T.GetHour() >= 18 ? 1 : 0);
        const SCDateTime D(TD, 0);
        const int Dow = D.GetDayOfWeek();
        if (Dow == SUNDAY || Dow == SATURDAY) continue;
        if (Days.empty() || Days.back().TD != TD)
        {
            Day d; d.TD = TD; d.MK = D.GetYear() * 12 + D.GetMonth() - 1; d.First = i;
            Days.push_back(d);
        }
        Day& d = Days.back();
        d.Last = i; d.Count++; DayOf[i] = static_cast<int>(Days.size()) - 1;
        d.Ht = (std::max)(d.Ht, Ht[i]); d.Lt = (std::min)(d.Lt, Lt[i]);
        if (Off[i] < Pit1) d.SettleIdx = i;
    }

    // ---- levels per month (in ticks), from the prior calendar month ----
    std::vector<int> MonthKeys;
    for (const Day& d : Days) if (MonthKeys.empty() || MonthKeys.back() != d.MK) MonthKeys.push_back(d.MK);
    const int NM = static_cast<int>(MonthKeys.size());
    std::vector<std::vector<long long>> Lv(NM);
    std::vector<double> MH(NM, 0), ML(NM, 0), MC(NM, 0);
    for (int m = 0; m < NM; ++m)
    {
        long long H = LLONG_MIN, Lo = LLONG_MAX; int NDays = 0, LastQ = -1;
        for (int k = 0; k < static_cast<int>(Days.size()); ++k)
            if (Days[k].MK == MonthKeys[m] - 1 && Days[k].Count >= In_MinBars.GetInt()) { H = (std::max)(H, Days[k].Ht); Lo = (std::min)(Lo, Days[k].Lt); ++NDays; LastQ = k; }
        if (NDays < In_MinDays.GetInt() || LastQ < 0 || Days[LastQ].SettleIdx < 0) continue;
        const double h = H * Tick, l = Lo * Tick, c = Ct[Days[LastQ].SettleIdx] * Tick, p = (h + l + c) / 3.0;
        const double Raw[NLV] = { p, 2 * p - l, 2 * p - h, p + (h - l), p - (h - l), h, l };
        for (int j = 0; j < NLV; ++j) Lv[m].push_back(Ticks(Raw[j], Tick));
        MH[m] = h; ML[m] = l; MC[m] = c;
    }

    // ---- first touches and fires ----
    std::vector<Fire> Fires;
    std::vector<std::vector<int>> UsedFrom(NM, std::vector<int>(NLV, INT_MAX));    // bar index from which a level is used (greyed)
    auto Holds = [&](int i, long long X) { return Lt[i] <= X && X <= Ht[i]; };
    for (int m = 0; m < NM; ++m)
    {
        if (Lv[m].empty()) continue;
        for (int j = 0; j < NLV; ++j)
        {
            const long long X = Lv[m][j];
            bool OutsideBefore = false;
            for (int k = 0; k < static_cast<int>(Days.size()); ++k)
            {
                const Day& d = Days[k];
                if (d.MK != MonthKeys[m] || d.First > LastClosed) continue;
                bool TouchedBeforePit = false; int TouchIdx = -1, AnyIdx = -1;
                for (int i = d.First; i <= d.Last && i <= LastClosed; ++i)
                {
                    if (DayOf[i] != k) continue;
                    const bool H_ = Holds(i, X);
                    if (H_ && AnyIdx < 0) AnyIdx = i;
                    if (Off[i] < Pit0) { if (H_) TouchedBeforePit = true; continue; }
                    if (Off[i] >= Pit1) continue;
                    if (H_ && i > d.First && DayOf[i - 1] == k && Ct[i - 1] != X) { TouchIdx = i; break; }
                }
                if (TouchIdx >= 0)
                {
                    Fire f; f.Level = j; f.Day = k; f.TouchIdx = TouchIdx; f.Xt = X;
                    f.Side = (Ct[TouchIdx - 1] < X) ? 1 : -1; f.Fresh = !(OutsideBefore || TouchedBeforePit); f.Entry = Ct[TouchIdx] * Tick;
                    int Ex = -1; bool PastEnd = false;
                    for (int i = TouchIdx; i <= d.Last && i <= LastClosed; ++i) { if (DayOf[i] != k) continue; if (Off[i] < Pit1) Ex = i; else { PastEnd = true; break; } }
                    f.ExitIdx = Ex; f.Exit = Ct[Ex] * Tick; f.Closed = PastEnd || (k + 1 < static_cast<int>(Days.size()) && Days[k + 1].First <= LastClosed);
                    Fires.push_back(f);
                    UsedFrom[m][j] = (std::min)(UsedFrom[m][j], f.Fresh ? TouchIdx : (AnyIdx >= 0 ? AnyIdx : TouchIdx));
                    break;
                }
                if (AnyIdx >= 0) { OutsideBefore = true; UsedFrom[m][j] = (std::min)(UsedFrom[m][j], AnyIdx); }
            }
        }
    }

    // ---- subgraphs (all bars, every pass: cheap) ----
    const int CurM = NM - 1;
    for (int i = 0; i < N; ++i)
    {
        for (int s = 0; s <= SG_PNL; ++s) sc.Subgraph[s][i] = 0;
        int m = -1;
        if (DayOf[i] >= 0) m = static_cast<int>(std::lower_bound(MonthKeys.begin(), MonthKeys.end(), Days[DayOf[i]].MK) - MonthKeys.begin());
        else if (i > 0 && DayOf[i - 1] >= 0) m = static_cast<int>(std::lower_bound(MonthKeys.begin(), MonthKeys.end(), Days[DayOf[i - 1]].MK) - MonthKeys.begin());
        if (m < 0 || m >= NM || Lv[m].empty() || (!In_History.GetYesNo() && m != CurM)) continue;
        for (int j = 0; j < NLV; ++j)
        {
            sc.Subgraph[j][i] = static_cast<float>(Lv[m][j] * Tick);
            sc.Subgraph[j].DataColor[i] = (i >= UsedFrom[m][j]) ? RGB(95, 95, 95) : sc.Subgraph[j].PrimaryColor;
        }
    }
    for (const Fire& f : Fires)
    {
        if (!In_History.GetYesNo() && Days[f.Day].MK != MonthKeys[CurM]) continue;
        if (!f.Fresh) { sc.Subgraph[SG_USED][f.TouchIdx] = static_cast<float>(f.Xt * Tick); continue; }
        if (f.Side > 0) sc.Subgraph[SG_LONG][f.TouchIdx] = sc.Low[f.TouchIdx]; else sc.Subgraph[SG_SHORT][f.TouchIdx] = sc.High[f.TouchIdx];
        if (f.Closed && f.ExitIdx >= 0)
        {
            sc.Subgraph[SG_EXIT][f.ExitIdx] = static_cast<float>(f.Exit);
            sc.Subgraph[SG_PNL][f.ExitIdx] = static_cast<float>(f.Side * (f.Exit - f.Entry) * In_Usd.GetFloat() - In_Cost.GetFloat());
        }
    }

    // ---- labels: rebuilt once a minute (new bar) ----
    if (NewBar)
    {
        for (int Ln : St->Labels) sc.DeleteACSChartDrawing(sc.ChartNumber, TOOL_DELETE_CHARTDRAWING, Ln);
        St->Labels.clear();
        auto Text = [&](int Idx, double Px, const SCString& Txt, COLORREF Col, int Align)
        {
            s_UseTool T; T.Clear();
            T.ChartNumber = sc.ChartNumber; T.DrawingType = DRAWING_TEXT; T.Region = sc.GraphRegion; T.AddAsUserDrawnDrawing = 0;
            T.BeginIndex = Idx; T.BeginValue = static_cast<float>(Px); T.Text = Txt; T.Color = Col; T.FontSize = In_Font.GetInt();
            T.TextAlignment = Align; T.TransparentLabelBackground = 1; T.AddMethod = UTAM_ADD_ALWAYS;
            sc.UseTool(T); St->Labels.push_back(T.LineNumber);
        };
        for (const Fire& f : Fires)
        {
            if (!f.Fresh || (!In_History.GetYesNo() && Days[f.Day].MK != MonthKeys[CurM])) continue;
            SCString A; A.Format("GOLD %s at %s %.1f", f.Side > 0 ? "LONG" : "SHORT", NAMES[f.Level], f.Xt * Tick);
            Text(f.TouchIdx, f.Side > 0 ? sc.Low[f.TouchIdx] - 4 * Tick : sc.High[f.TouchIdx] + 4 * Tick, A, f.Side > 0 ? RGB(40, 220, 90) : RGB(250, 70, 70), DT_CENTER | (f.Side > 0 ? DT_TOP : DT_BOTTOM));
            if (f.Closed && f.ExitIdx >= 0)
            {
                const double Pts = f.Side * (f.Exit - f.Entry);
                SCString B; B.Format("out 13:30: %+.1f pts, %+.0f $ net", Pts, Pts * In_Usd.GetFloat() - In_Cost.GetFloat());
                Text(f.ExitIdx, f.Exit, B, RGB(255, 220, 0), DT_LEFT | DT_VCENTER);
            }
        }
        if (CurM >= 0 && !Lv[CurM].empty())
            for (int j = 0; j < NLV; ++j)
            {
                SCString C; C.Format("  %s %.1f %s", NAMES[j], Lv[CurM][j] * Tick, UsedFrom[CurM][j] <= LastClosed ? "(used)" : "(fresh)");
                Text(N - 1, Lv[CurM][j] * Tick, C, UsedFrom[CurM][j] <= LastClosed ? RGB(120, 120, 120) : sc.Subgraph[j].PrimaryColor, DT_LEFT | DT_VCENTER);
            }
    }

    // ---- status box + live alert, every pass ----
    const Fire* Open = nullptr; const Fire* Newest = nullptr;
    for (const Fire& f : Fires) if (f.Fresh) { Newest = &f; if (!f.Closed) Open = &f; }
    SCString Status;
    if (CurM < 0 || Lv[CurM].empty())
        Status = "GOLD MONTH LEVEL: no levels for this month (load >= 70 days; one contract; 1-minute; New York time)";
    else
    {
        int NFresh = 0; for (int j = 0; j < NLV; ++j) if (UsedFrom[CurM][j] > LastClosed) ++NFresh;
        Status.Format("GOLD MONTH LEVEL (display only)  |  last month H %.1f  L %.1f  C %.1f  |  %d of 7 levels still fresh", MH[CurM], ML[CurM], MC[CurM], NFresh);
        if (Open != nullptr)
        {
            const double Pts = Open->Side * (sc.Close[N - 1] - Open->Entry);
            SCString O; O.Format("\nOPEN: %s at %s %.1f, entry %.1f, now %+.1f pts (%+.0f $), out at 13:30 ET", Open->Side > 0 ? "LONG" : "SHORT", NAMES[Open->Level], Open->Xt * Tick, Open->Entry, Pts, Pts * In_Usd.GetFloat() - In_Cost.GetFloat());
            Status += O;
        }
    }
    {
        if (St->StatusLine != 0 && sc.ChartDrawingExists(sc.ChartNumber, St->StatusLine) == 0) St->StatusLine = 0;
        s_UseTool T; T.Clear();
        T.ChartNumber = sc.ChartNumber; T.DrawingType = DRAWING_STATIONARY_TEXT; T.Region = sc.GraphRegion; T.AddAsUserDrawnDrawing = 0;
        T.UseRelativeVerticalValues = 1; T.BeginDateTime = 2; T.BeginValue = 97.0f; T.TextAlignment = DT_TOP | DT_LEFT;
        T.Color = Open != nullptr ? (Open->Side > 0 ? RGB(40, 220, 90) : RGB(250, 70, 70)) : RGB(255, 200, 40);
        T.FontBackColor = RGB(16, 20, 26); T.TransparentLabelBackground = 0; T.FontSize = In_Font.GetInt() + 1; T.FontBold = 1; T.Text = Status;
        T.AddMethod = UTAM_ADD_OR_ADJUST; if (St->StatusLine != 0) T.LineNumber = St->StatusLine;
        sc.UseTool(T); St->StatusLine = T.LineNumber;
    }

    int& r_AlertDate = sc.GetPersistentInt(2); int& r_AlertTime = sc.GetPersistentInt(3);
    int& r_ExitDate = sc.GetPersistentInt(4);  int& r_ExitTime = sc.GetPersistentInt(5);
    if (!sc.IsFullRecalculation && sc.DownloadingHistoricalData == 0 && NewBar)
        for (const Fire& f : Fires)
        {
            if (!f.Fresh) continue;
            const SCDateTime T = sc.BaseDateTimeIn[f.TouchIdx];
            if (f.TouchIdx >= LastClosed - 1 && (T.GetDate() > r_AlertDate || (T.GetDate() == r_AlertDate && T.GetTimeInSeconds() > r_AlertTime)))
            {
                SCString Msg; Msg.Format("GOLD MONTH LEVEL FIRE: %s at %s %.1f (fresh), entry %.1f; hold to 13:30 ET. Display only, no order.", f.Side > 0 ? "LONG" : "SHORT", NAMES[f.Level], f.Xt * Tick, f.Entry);
                if (In_Alert.GetInt() > 0) sc.SetAlert(In_Alert.GetInt(), f.TouchIdx, Msg);
                sc.AddMessageToLog(Msg, 1);
                r_AlertDate = T.GetDate(); r_AlertTime = T.GetTimeInSeconds();
            }
            if (f.Closed && f.ExitIdx >= LastClosed - 1)
            {
                const SCDateTime E = sc.BaseDateTimeIn[f.ExitIdx];
                if (E.GetDate() > r_ExitDate || (E.GetDate() == r_ExitDate && E.GetTimeInSeconds() > r_ExitTime))
                {
                    const double Pts = f.Side * (f.Exit - f.Entry);
                    SCString Msg; Msg.Format("GOLD MONTH LEVEL OUT at 13:30: %s at %s, %+.1f pts, %+.0f $ net (one micro).", f.Side > 0 ? "LONG" : "SHORT", NAMES[f.Level], Pts, Pts * In_Usd.GetFloat() - In_Cost.GetFloat());
                    sc.AddMessageToLog(Msg, 0);
                    r_ExitDate = E.GetDate(); r_ExitTime = E.GetTimeInSeconds();
                }
            }
        }
    (void)Newest;
    St->LastSize = N;
}
