#include <math.h>
#include <stddef.h>
#include <stdint.h>

#define MAX_OPEN 10

typedef struct {
    double stop_d;
    double t_entry;
    double t_exit;
    double dollars_1ct;
    double kill_slip;
    double cur_pnl;
    int32_t mtm_idx;
    int32_t mtm_end;
    int32_t entered;
} FastLeg;

static int advance_legs(
    FastLeg *legs, int *n_legs, double t_target,
    const double *mtm_t, const double *mtm_p,
    double *realized, double floor_val, double kb_eff,
    int use_kill, int flat_3k, int *sess_killed, double comm_rt
) {
    while (*n_legs > 0) {
        double t_next = INFINITY;
        for (int i = 0; i < *n_legs; i++) {
            FastLeg *lg = &legs[i];
            if (!lg->entered && lg->t_entry < t_next) t_next = lg->t_entry;
            if (lg->mtm_idx < lg->mtm_end) {
                double mt = mtm_t[lg->mtm_idx];
                if (mt < t_next) t_next = mt;
            }
            if (lg->t_exit < t_next) t_next = lg->t_exit;
        }
        if (t_next > t_target) break;

        double open_pnl = 0.0;
        int n_open = 0;
        for (int i = 0; i < *n_legs; i++) {
            FastLeg *lg = &legs[i];
            if (!lg->entered && lg->t_entry <= t_next) lg->entered = 1;
            int mi = lg->mtm_idx;
            int me = lg->mtm_end;
            while (mi < me && mtm_t[mi] <= t_next) {
                lg->cur_pnl = mtm_p[mi];
                mi++;
            }
            lg->mtm_idx = mi;
            if (lg->entered) {
                open_pnl += lg->cur_pnl;
                n_open++;
            }
        }

        double eq = *realized + open_pnl;
        if (eq <= floor_val) {
            for (int i = 0; i < *n_legs; i++) {
                if (legs[i].entered) *realized += legs[i].cur_pnl - legs[i].kill_slip - comm_rt;
            }
            *n_legs = 0;
            return 1; /* BUST */
        }
        if (flat_3k && eq >= 3000.0) {
            for (int i = 0; i < *n_legs; i++) {
                if (legs[i].entered) *realized += legs[i].cur_pnl - legs[i].kill_slip - comm_rt;
            }
            *n_legs = 0;
            return 2; /* PASS */
        }
        if (use_kill && n_open > 0 && eq <= floor_val + kb_eff * (double)n_open) {
            *sess_killed = 1;
            for (int i = 0; i < *n_legs; i++) {
                if (legs[i].entered) *realized += legs[i].cur_pnl - legs[i].kill_slip - comm_rt;
            }
            *n_legs = 0;
            if (*realized <= floor_val) return 1; /* BUST */
            return 0;
        }

        int keep = 0;
        int exited = 0;
        for (int i = 0; i < *n_legs; i++) {
            if (legs[i].t_exit <= t_next) {
                if (legs[i].entered) *realized += legs[i].dollars_1ct;
                exited = 1;
            } else {
                if (keep != i) legs[keep] = legs[i];
                keep++;
            }
        }
        *n_legs = keep;
        if (exited) {
            double eq2 = *realized;
            for (int i = 0; i < *n_legs; i++) {
                if (legs[i].entered) eq2 += legs[i].cur_pnl;
            }
            if (eq2 <= floor_val) {
                for (int i = 0; i < *n_legs; i++) {
                    if (legs[i].entered) *realized += legs[i].cur_pnl - legs[i].kill_slip - comm_rt;
                }
                *n_legs = 0;
                return 1; /* BUST */
            }
            if (flat_3k && eq2 >= 3000.0) {
                for (int i = 0; i < *n_legs; i++) {
                    if (legs[i].entered) *realized += legs[i].cur_pnl - legs[i].kill_slip - comm_rt;
                }
                *n_legs = 0;
                return 2; /* PASS */
            }
        }
    }
    return 0;
}

void simulate_paths(
    int32_t m_inner, int32_t horizon, const int32_t *paths,
    int32_t arm_code, double f_base, double comm_rt,
    const double *day_kb, const int32_t *day_f_start, const int32_t *day_f_end,
    const double *f_t_dec, const double *f_stop_d, const double *f_l2_scale,
    const double *f_kill_slip, const int32_t *f_filled,
    const double *f_t_entry, const double *f_t_exit, const double *f_dollars,
    const int32_t *f_m_start, const int32_t *f_m_end,
    const double *mtm_t, const double *mtm_p,
    int32_t *out_outcome, int32_t *out_sessions
) {
    int use_l1 = (arm_code >= 1);
    int use_l2 = (arm_code >= 2);
    int use_kill = (arm_code >= 3);
    int flat_3k = (arm_code == 4);

    for (int32_t p = 0; p < m_inner; p++) {
        double realized = 0.0;
        double best_eod = 0.0;
        double floor_val = -2000.0;
        int32_t final_out = 0;
        int32_t final_sess = horizon;
        const int32_t *seq = paths + (size_t)p * (size_t)horizon;

        for (int32_t s = 0; s < horizon; s++) {
            int32_t d = seq[s];
            double kb = day_kb[d];
            double kb_eff = use_kill ? kb : 0.0;
            double sess_start = realized;
            double sess_cushion = sess_start - floor_val;
            int sess_killed = 0;
            FastLeg legs[MAX_OPEN];
            int n_legs = 0;

            int32_t fs = day_f_start[d];
            int32_t fe = day_f_end[d];
            int res = 0;
            for (int32_t fi = fs; fi < fe; fi++) {
                if (n_legs > 0) {
                    res = advance_legs(
                        legs, &n_legs, f_t_dec[fi], mtm_t, mtm_p,
                        &realized, floor_val, kb_eff, use_kill, flat_3k, &sess_killed, comm_rt
                    );
                    if (res != 0) {
                        final_out = res;
                        final_sess = s + 1;
                        break;
                    }
                }
                if (use_kill && sess_killed) continue;
                if (n_legs >= MAX_OPEN) continue;
                double stop_d = f_stop_d[fi];
                if (use_kill && sess_cushion <= kb + stop_d) continue;
                if (use_l1) {
                    double f_eff = use_l2 ? (f_base * f_l2_scale[fi]) : f_base;
                    double cap = f_eff * sess_cushion;
                    double real_loss = sess_start - realized;
                    if (real_loss < 0.0) real_loss = 0.0;
                    double open_stop = 0.0;
                    for (int i = 0; i < n_legs; i++) open_stop += legs[i].stop_d;
                    if (real_loss + open_stop + stop_d > cap + 1e-9) continue;
                }
                if (f_filled[fi]) {
                    FastLeg *lg = &legs[n_legs++];
                    lg->stop_d = stop_d;
                    lg->t_entry = f_t_entry[fi];
                    lg->t_exit = f_t_exit[fi];
                    lg->dollars_1ct = f_dollars[fi];
                    lg->kill_slip = f_kill_slip[fi];
                    lg->cur_pnl = 0.0;
                    lg->mtm_idx = f_m_start[fi];
                    lg->mtm_end = f_m_end[fi];
                    lg->entered = 0;
                }
            }
            if (final_out != 0) break;

            if (n_legs > 0) {
                res = advance_legs(
                    legs, &n_legs, INFINITY, mtm_t, mtm_p,
                    &realized, floor_val, kb_eff, use_kill, flat_3k, &sess_killed, comm_rt
                );
                if (res != 0) {
                    final_out = res;
                    final_sess = s + 1;
                    break;
                }
            }
            if (realized > best_eod) best_eod = realized;
            double fl_cand = best_eod - 2000.0;
            floor_val = (fl_cand > 1000.0) ? 1000.0 : fl_cand;
            if (best_eod >= 3000.0) {
                final_out = 2;
                final_sess = s + 1;
                break;
            }
        }
        out_outcome[p] = final_out;
        out_sessions[p] = final_sess;
    }
}
