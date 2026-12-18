--
-- PostgreSQL database dump
--


-- Dumped from database version 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.update_updated_at_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;


--
-- Name: urc_forbid_change(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.urc_forbid_change() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ BEGIN RAISE EXCEPTION 'user_regime_calls is append-only: a logged call is never changed or deleted'; END; $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: account_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.account_settings (
    id integer NOT NULL,
    account_id character varying(50) NOT NULL,
    daily_loss_limit numeric DEFAULT 400 NOT NULL,
    max_contracts integer DEFAULT 1 NOT NULL,
    dll_removed_count integer DEFAULT 0,
    last_dll_removal timestamp without time zone,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    account_stage character varying(20) DEFAULT 'EVALUATION'::character varying
);


--
-- Name: account_settings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.account_settings_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: account_settings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.account_settings_id_seq OWNED BY public.account_settings.id;


--
-- Name: acd_backtest_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_backtest_results (
    id integer NOT NULL,
    run_date timestamp without time zone DEFAULT now(),
    or_minutes integer,
    a_multiplier numeric,
    sustain_minutes integer,
    total_signals integer,
    win_rate numeric,
    avg_win_r numeric,
    avg_loss_r numeric,
    payoff_ratio numeric,
    ev_per_signal numeric,
    profit_factor numeric,
    win_rate_nl_above_9 numeric,
    win_rate_nl_below_9 numeric,
    win_rate_nl_ranging numeric,
    notes text,
    nl_aligned boolean DEFAULT false,
    or_range_max integer,
    c_confirmed_only boolean DEFAULT false,
    filter_label character varying(50),
    period character varying(20) DEFAULT 'all-time'::character varying
);


--
-- Name: acd_backtest_results_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.acd_backtest_results_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: acd_backtest_results_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.acd_backtest_results_id_seq OWNED BY public.acd_backtest_results.id;


--
-- Name: acd_daily_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log (
    id integer NOT NULL,
    trade_date date NOT NULL,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric DEFAULT 0.33,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean DEFAULT false,
    a_up_time time without time zone,
    a_down_fired boolean DEFAULT false,
    a_down_time time without time zone,
    c_up_confirmed boolean DEFAULT false,
    c_down_confirmed boolean DEFAULT false,
    daily_score integer DEFAULT 0,
    session_close numeric,
    notes text,
    created_at timestamp without time zone DEFAULT now(),
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_barfix1_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_barfix1_backup_20261110 (
    id integer,
    trade_date date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_up_time time without time zone,
    a_down_fired boolean,
    a_down_time time without time zone,
    c_up_confirmed boolean,
    c_down_confirmed boolean,
    daily_score integer,
    session_close numeric,
    notes text,
    created_at timestamp without time zone,
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_barfix2_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_barfix2_backup_20261110 (
    id integer,
    trade_date date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_up_time time without time zone,
    a_down_fired boolean,
    a_down_time time without time zone,
    c_up_confirmed boolean,
    c_down_confirmed boolean,
    daily_score integer,
    session_close numeric,
    notes text,
    created_at timestamp without time zone,
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_fired_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_fired_repair_backup_20261027 (
    id integer,
    trade_date date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_up_time time without time zone,
    a_down_fired boolean,
    a_down_time time without time zone,
    c_up_confirmed boolean,
    c_down_confirmed boolean,
    daily_score integer,
    session_close numeric,
    notes text,
    created_at timestamp without time zone,
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.acd_daily_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: acd_daily_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.acd_daily_log_id_seq OWNED BY public.acd_daily_log.id;


--
-- Name: acd_daily_log_nqbad_backup_20261005; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_nqbad_backup_20261005 (
    id integer,
    trade_date date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_up_time time without time zone,
    a_down_fired boolean,
    a_down_time time without time zone,
    c_up_confirmed boolean,
    c_down_confirmed boolean,
    daily_score integer,
    session_close numeric,
    notes text,
    created_at timestamp without time zone,
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_repair_backup_20261027 (
    id integer,
    trade_date date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_up_time time without time zone,
    a_down_fired boolean,
    a_down_time time without time zone,
    c_up_confirmed boolean,
    c_down_confirmed boolean,
    daily_score integer,
    session_close numeric,
    notes text,
    created_at timestamp without time zone,
    close_position character varying(10),
    day_type character varying(30),
    profile_shape character varying(20)
);


--
-- Name: acd_daily_log_session_close_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_daily_log_session_close_backup_20261027 (
    trade_date date,
    session_close numeric
);


--
-- Name: acd_monthly_pivot; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_monthly_pivot (
    id integer NOT NULL,
    month_year character varying(7) NOT NULL,
    prior_month_high numeric,
    prior_month_low numeric,
    prior_month_close numeric,
    pivot_level numeric,
    pivot_r1 numeric,
    pivot_s1 numeric,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: acd_monthly_pivot_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.acd_monthly_pivot_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: acd_monthly_pivot_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.acd_monthly_pivot_id_seq OWNED BY public.acd_monthly_pivot.id;


--
-- Name: acd_monthly_pivot_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_monthly_pivot_repair_backup_20261027 (
    id integer,
    month_year character varying(7),
    prior_month_high numeric,
    prior_month_low numeric,
    prior_month_close numeric,
    pivot_level numeric,
    pivot_r1 numeric,
    pivot_s1 numeric,
    created_at timestamp without time zone
);


--
-- Name: acd_setup_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_setup_events (
    id integer NOT NULL,
    trade_date date NOT NULL,
    setup_type character varying(50) NOT NULL,
    fired_time time without time zone NOT NULL,
    fired_price numeric,
    minutes_from_or integer,
    or_high numeric,
    or_low numeric,
    a_up_level numeric,
    a_down_level numeric,
    session_high numeric,
    session_low numeric,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: acd_setup_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.acd_setup_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: acd_setup_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.acd_setup_events_id_seq OWNED BY public.acd_setup_events.id;


--
-- Name: acd_setup_events_or_rename_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_setup_events_or_rename_backup_20260812 (
    id integer,
    trade_date date,
    setup_type character varying(50),
    fired_time time without time zone,
    fired_price numeric,
    minutes_from_or integer,
    or_high numeric,
    or_low numeric,
    a_up_level numeric,
    a_down_level numeric,
    session_high numeric,
    session_low numeric,
    created_at timestamp without time zone
);


--
-- Name: acd_setup_events_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_setup_events_repair_backup_20261027 (
    id integer,
    trade_date date,
    setup_type character varying(50),
    fired_time time without time zone,
    fired_price numeric,
    minutes_from_or integer,
    or_high numeric,
    or_low numeric,
    a_up_level numeric,
    a_down_level numeric,
    session_high numeric,
    session_low numeric,
    created_at timestamp without time zone
);


--
-- Name: acd_weekly_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.acd_weekly_log (
    id integer NOT NULL,
    week_start date NOT NULL,
    or_day date,
    or_high numeric,
    or_low numeric,
    a_multiplier numeric DEFAULT 0.33,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean DEFAULT false,
    a_up_day date,
    a_down_fired boolean DEFAULT false,
    a_down_day date,
    c_up_confirmed boolean DEFAULT false,
    c_down_confirmed boolean DEFAULT false,
    daily_score integer DEFAULT 0,
    week_close numeric,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: acd_weekly_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.acd_weekly_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: acd_weekly_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.acd_weekly_log_id_seq OWNED BY public.acd_weekly_log.id;


--
-- Name: active_setups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups (
    id integer NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    setup_type character varying(60) NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10) DEFAULT 'ACTIVE'::character varying NOT NULL,
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean GENERATED ALWAYS AS ((((EXTRACT(hour FROM fired_at) > (9)::numeric) OR ((EXTRACT(hour FROM fired_at) = (9)::numeric) AND (EXTRACT(minute FROM fired_at) >= (30)::numeric))) AND (EXTRACT(hour FROM fired_at) < (16)::numeric))) STORED,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean DEFAULT true NOT NULL,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean,
    touch_orderflow_pressure_shadow jsonb,
    bad_bars_basis boolean,
    pnl_source character varying(10),
    broker_pnl numeric,
    rotation_65pt_gate_shadow jsonb,
    stale_levels_basis boolean,
    stack_entry jsonb
);


--
-- Name: active_setups_131237_tick_backup_20261006; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_131237_tick_backup_20261006 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean,
    touch_orderflow_pressure_shadow jsonb,
    bad_bars_basis boolean
);


--
-- Name: active_setups_141173_pnl_backup_20261115; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_141173_pnl_backup_20261115 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean,
    touch_orderflow_pressure_shadow jsonb,
    bad_bars_basis boolean,
    pnl_source character varying(10),
    broker_pnl numeric,
    rotation_65pt_gate_shadow jsonb,
    stale_levels_basis boolean
);


--
-- Name: active_setups_backfill_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_backfill_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.active_setups_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: active_setups_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.active_setups_id_seq OWNED BY public.active_setups.id;


--
-- Name: active_setups_backfill_resolution_bar_time_backup_20260820; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_backfill_resolution_bar_time_backup_20260820 (
    id integer DEFAULT nextval('public.active_setups_id_seq'::regclass) NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    setup_type character varying(60) NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10) DEFAULT 'ACTIVE'::character varying NOT NULL,
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean GENERATED ALWAYS AS ((((EXTRACT(hour FROM fired_at) > (9)::numeric) OR ((EXTRACT(hour FROM fired_at) = (9)::numeric) AND (EXTRACT(minute FROM fired_at) >= (30)::numeric))) AND (EXTRACT(hour FROM fired_at) < (16)::numeric))) STORED,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean
);


--
-- Name: active_setups_backfill_time_expired_mtm_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_backfill_time_expired_mtm_backup_20261027 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean,
    touch_orderflow_pressure_shadow jsonb,
    bad_bars_basis boolean,
    pnl_source character varying(10),
    broker_pnl numeric,
    rotation_65pt_gate_shadow jsonb,
    stale_levels_basis boolean
);


--
-- Name: active_setups_badbars_flag_backup_20261005; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_badbars_flag_backup_20261005 (
    id integer,
    origin_status character varying(12),
    fired_at timestamp without time zone
);


--
-- Name: active_setups_cam_window_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_cam_window_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_cascade_breaker_repair_backup_20260816; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_cascade_breaker_repair_backup_20260816 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24)
);


--
-- Name: active_setups_commission_repair_backup_20260811; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_commission_repair_backup_20260811 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24)
);


--
-- Name: active_setups_dead_end_repair_backup_20260727; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_dead_end_repair_backup_20260727 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean
);


--
-- Name: active_setups_duplicate_touch_backup_20260717; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_duplicate_touch_backup_20260717 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12)
);


--
-- Name: active_setups_early_touch_backfill_cluster_repair_backup_202609; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_early_touch_backfill_cluster_repair_backup_202609 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean
);


--
-- Name: active_setups_early_touch_backfill_cluster_repair_round2_backup; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_early_touch_backfill_cluster_repair_round2_backup (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean
);


--
-- Name: active_setups_efl_selfmatch_backup_20260922; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_efl_selfmatch_backup_20260922 (
    id integer,
    entry_orderflow_shadow jsonb
);


--
-- Name: active_setups_formation_gate_repair_backup_20260908; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_formation_gate_repair_backup_20260908 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean
);


--
-- Name: active_setups_globex_betclass_backup_20260811; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_globex_betclass_backup_20260811 (
    id integer,
    setup_type character varying(60),
    bet_class character varying(24)
);


--
-- Name: active_setups_globex_betclass_backup_20260831; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_globex_betclass_backup_20260831 (
    id integer,
    setup_type character varying(60),
    bet_class character varying(24),
    fired_at timestamp without time zone
);


--
-- Name: active_setups_globex_vwap_fade_backfill_backup_20260728; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_globex_vwap_fade_backfill_backup_20260728 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20)
);


--
-- Name: active_setups_globex_vwap_magnet_backfill_backup_20260728; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_globex_vwap_magnet_backfill_backup_20260728 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20)
);


--
-- Name: active_setups_ib_window_backfill_backup_20260819; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_ib_window_backfill_backup_20260819 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean
);


--
-- Name: active_setups_ib_window_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_ib_window_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_invalidated_pnl_backup_20260720; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_invalidated_pnl_backup_20260720 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric
);


--
-- Name: active_setups_islongsetup_gapvariant_backfill_backup_20260817; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_islongsetup_gapvariant_backfill_backup_20260817 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric
);


--
-- Name: active_setups_maemfe_backup_20260717; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_maemfe_backup_20260717 (
    id integer,
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20)
);


--
-- Name: active_setups_monthlyvwap_yearlypoc_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_monthlyvwap_yearlypoc_backup_20260719 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean
);


--
-- Name: active_setups_null_pnl_recovery_backup_20260720; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_null_pnl_recovery_backup_20260720 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric
);


--
-- Name: active_setups_null_pnl_recovery_backup_20260720_batch2; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_null_pnl_recovery_backup_20260720_batch2 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric
);


--
-- Name: active_setups_opening_drive_15min_duplicate_backup_20260914; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_opening_drive_15min_duplicate_backup_20260914 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean
);


--
-- Name: active_setups_or_rename_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_or_rename_backup_20260812 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24)
);


--
-- Name: active_setups_or_rename_race_duplicate_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_or_rename_race_duplicate_backup_20260812 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24)
);


--
-- Name: active_setups_overnight_orderflow_test_row_backup_20260922; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_overnight_orderflow_test_row_backup_20260922 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb
);


--
-- Name: active_setups_pnl_rescale_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_pnl_rescale_backup_20260714 (
    id integer,
    setup_type character varying(60),
    resolution character varying(20),
    actual_pnl numeric
);


--
-- Name: active_setups_pre20260720_timeexpired_repair_backup_20260819; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_pre20260720_timeexpired_repair_backup_20260819 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean
);


--
-- Name: active_setups_rawfix_flag_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_rawfix_flag_backup_20261110 (
    id integer,
    old_bad_bars_basis boolean,
    origin_status character varying(12),
    fired_at timestamp without time zone
);


--
-- Name: active_setups_remaining_window_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_remaining_window_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_resolution_bar_time_backup_20260727; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_resolution_bar_time_backup_20260727 (
    id integer DEFAULT nextval('public.active_setups_id_seq'::regclass) NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    setup_type character varying(60) NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10) DEFAULT 'ACTIVE'::character varying NOT NULL,
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean
);


--
-- Name: active_setups_resolved_at_tz_bug_backup_20260727; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_resolved_at_tz_bug_backup_20260727 (
    id integer NOT NULL,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean
);


--
-- Name: active_setups_rollpnl_backup_20261214; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_rollpnl_backup_20261214 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean,
    touch_orderflow_pressure_shadow jsonb,
    bad_bars_basis boolean,
    pnl_source character varying(10),
    broker_pnl numeric,
    rotation_65pt_gate_shadow jsonb,
    stale_levels_basis boolean
);


--
-- Name: active_setups_rth_vwap_fade_backfill_backup_20260728; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_rth_vwap_fade_backfill_backup_20260728 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20)
);


--
-- Name: active_setups_rth_vwap_fade_todshift_backup_20260811; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_rth_vwap_fade_todshift_backup_20260811 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24)
);


--
-- Name: active_setups_sibling_notfilled_prelatefill_backup_20260926; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_notfilled_prelatefill_backup_20260926 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean
);


--
-- Name: active_setups_sibling_notfilled_prelatefill_backup_round2_20260; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_notfilled_prelatefill_backup_round2_20260 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean
);


--
-- Name: active_setups_sibling_notfilled_prelatefill_backup_round3_20260; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_notfilled_prelatefill_backup_round3_20260 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean
);


--
-- Name: active_setups_sibling_unfilled_repair_backup_20260925; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_unfilled_repair_backup_20260925 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb
);


--
-- Name: active_setups_sibling_unfilled_repair_backup_round2_20260926; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_unfilled_repair_backup_round2_20260926 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean
);


--
-- Name: active_setups_sibling_unfilled_repair_backup_round3_20260926; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_sibling_unfilled_repair_backup_round3_20260926 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb,
    t1_floor_runner_shadow jsonb,
    late_fill_past_expiry_basis boolean
);


--
-- Name: active_setups_stale_entry_price_backup_20260915; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_stale_entry_price_backup_20260915 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean
);


--
-- Name: active_setups_stale_entry_price_round2_backup_20260915; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_stale_entry_price_round2_backup_20260915 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean
);


--
-- Name: active_setups_stale_levels_flag_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_stale_levels_flag_backup_20261027 (
    id integer NOT NULL,
    rule text,
    flagged_at timestamp without time zone DEFAULT now()
);


--
-- Name: active_setups_timeout_exit_relabel_backup_20260915; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_timeout_exit_relabel_backup_20260915 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean
);


--
-- Name: active_setups_timeout_exit_relabel_backup_20260925; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_timeout_exit_relabel_backup_20260925 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric,
    ib_window_stale_basis boolean,
    size_factors_at_detection text,
    vol_building_signal jsonb,
    or_range_at_detection numeric,
    rvol_20d_at_detection numeric,
    slow_deep_exit_speed character varying(10),
    slow_deep_exit_recommended boolean,
    post_entry_exit_signals jsonb,
    step_trail_shadow jsonb,
    pitch_catch_shadow jsonb,
    direction_gate_shadow jsonb,
    momentum_against_fade_shadow jsonb,
    cluster_touch_id uuid,
    is_cluster_primary boolean,
    stale_entry_price_basis boolean,
    breakeven_stop_shadow jsonb,
    entry_orderflow_shadow jsonb,
    ml_extended_label jsonb,
    ml_pd_features jsonb,
    ml_intraday_features jsonb,
    ml_extended_label_5x jsonb,
    ml_extended_label_10x jsonb,
    breakeven_stop_eligible boolean,
    breakeven_stop_live jsonb
);


--
-- Name: active_setups_top8_window_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_top8_window_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_unified_levels_backup_20260718; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_unified_levels_backup_20260718 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean
);


--
-- Name: active_setups_vwap_magnet_backfill_backup_20260728; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_vwap_magnet_backfill_backup_20260728 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20)
);


--
-- Name: active_setups_weeklyvwap_window_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_weeklyvwap_window_backup_20260714 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text
);


--
-- Name: active_setups_widertarget_4thsite_backfill_backup_20260818; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_setups_widertarget_4thsite_backfill_backup_20260818 (
    id integer,
    trade_date date,
    setup_type character varying(60),
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    resolved_at timestamp without time zone,
    status character varying(10),
    resolution character varying(20),
    entry_zone_low numeric,
    entry_zone_high numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level_touched numeric,
    structural_level_type character varying(60),
    price_at_detection numeric,
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    historical_avg_pnl numeric,
    historical_t1_hit_rate numeric,
    historical_source character varying(20),
    nl30_at_detection integer,
    structural_state_at_detection character varying(60),
    confluence_score_at_detection integer,
    actual_outcome character varying(20),
    actual_pnl numeric,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    invalidation_timing character varying(20),
    resolution_method character varying(20),
    overnight_bias character varying(20),
    mae_points numeric,
    mfe_points numeric,
    bars_to_resolution integer,
    resolution_bar_time timestamp without time zone,
    replay_resolution character varying(20),
    size_multiplier numeric(5,3),
    suppression_reason text,
    touch_quality character varying(20),
    touch_quality_vol_z numeric,
    origin_status character varying(12),
    is_rth boolean,
    runner_trail_width numeric,
    breakeven_armed_at timestamp without time zone,
    runner_peak_price numeric,
    runner_trail_price numeric,
    confluence_levels_at_detection text[],
    exhaustion_signal_at_detection boolean,
    bar6_checkpoint character varying(20),
    bar6_exit_recommended boolean,
    extend_target_level numeric,
    extend_decision character varying(20),
    delta_confirmation_state character varying(20),
    cluster_attributed_setups text[],
    hivol_lopace_at_detection boolean,
    regime_pos_10d numeric(8,4),
    regime_label_10d character varying(4),
    regime_pos_20d numeric(8,4),
    regime_label_20d character varying(4),
    regime_pos_30d numeric(8,4),
    regime_label_30d character varying(4),
    regime_pos_45d numeric(8,4),
    regime_label_45d character varying(4),
    regime_pos_60d numeric(8,4),
    regime_label_60d character varying(4),
    regime_pos_90d numeric(8,4),
    regime_label_90d character varying(4),
    regime_pos_180d numeric(8,4),
    regime_label_180d character varying(4),
    va_width_pctile_60d numeric,
    va_overlap_streak integer,
    ib_range_pctile_60d numeric,
    fired_status character varying(10),
    selected_over text[],
    day_type_at_fire character varying(20),
    vol_bucket_at_fire character varying(12),
    session character varying(8),
    minutes_from_open integer,
    bet_class character varying(24),
    wider_target_mult numeric
);


--
-- Name: ai_cost_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_cost_log (
    id integer NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    call_type character varying(40) NOT NULL,
    model character varying(60),
    input_tokens integer,
    output_tokens integer,
    cost_usd numeric(8,5) NOT NULL,
    session_date date,
    reference_id integer
);


--
-- Name: ai_cost_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ai_cost_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ai_cost_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ai_cost_log_id_seq OWNED BY public.ai_cost_log.id;


--
-- Name: amt_daily_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_daily_state (
    trade_date date NOT NULL,
    symbol text DEFAULT 'NQ'::text NOT NULL,
    is_forward boolean NOT NULL,
    atr20 numeric NOT NULL,
    prior_vah numeric NOT NULL,
    prior_val numeric NOT NULL,
    prior_close numeric NOT NULL,
    open_0930 numeric NOT NULL,
    ib_high numeric NOT NULL,
    ib_low numeric NOT NULL,
    ib_va_high numeric,
    ib_va_low numeric,
    open_1030 numeric NOT NULL,
    s1_state text NOT NULL,
    s2_state text,
    s3_state text NOT NULL,
    gap_atr numeric,
    onr_atr numeric,
    prng_atr numeric,
    ibr_atr numeric,
    ib_ret_atr numeric,
    y_oc numeric NOT NULL,
    y_1030 numeric NOT NULL,
    built_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT amt_daily_state_s1_state_check CHECK ((s1_state = ANY (ARRAY['ABOVE'::text, 'BELOW'::text, 'INSIDE'::text]))),
    CONSTRAINT amt_daily_state_s2_state_check CHECK ((s2_state = ANY (ARRAY['MIGRATE_UP'::text, 'MIGRATE_DN'::text, 'OVERLAP'::text]))),
    CONSTRAINT amt_daily_state_s3_state_check CHECK ((s3_state = ANY (ARRAY['MIGRATE_UP'::text, 'MIGRATE_DN'::text, 'OVERLAP'::text])))
);


--
-- Name: amt_tell_alarms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_tell_alarms (
    id bigint NOT NULL,
    at timestamp without time zone NOT NULL,
    kind character varying(30) NOT NULL,
    detail jsonb NOT NULL
);


--
-- Name: amt_tell_alarms_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.amt_tell_alarms_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: amt_tell_alarms_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.amt_tell_alarms_id_seq OWNED BY public.amt_tell_alarms.id;


--
-- Name: amt_tell_flip_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_tell_flip_tags (
    tell_trade_id bigint NOT NULL,
    trade_date date NOT NULL,
    bar_rule character varying(10) NOT NULL,
    sig_idx integer NOT NULL,
    tell_dir smallint NOT NULL,
    vote smallint NOT NULL,
    grp character varying(10) NOT NULL,
    prior_streak integer DEFAULT 0 NOT NULL,
    n_flips_30 integer DEFAULT 0 NOT NULL,
    flip_source character varying(24) NOT NULL,
    true_vote smallint,
    true_grp character varying(10),
    validated boolean,
    bars_n integer,
    tagged_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT amt_tell_flip_tags_grp_check CHECK (((grp)::text = ANY ((ARRAY['AGREE'::character varying, 'DISAGREE'::character varying, 'NONE'::character varying])::text[])))
);


--
-- Name: amt_tell_session_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_tell_session_stats (
    trade_date date NOT NULL,
    bar_rule character varying(8) NOT NULL,
    rth_range double precision,
    hour_mean jsonb NOT NULL,
    n_bars integer NOT NULL,
    validated boolean NOT NULL,
    built_at timestamp without time zone NOT NULL
);


--
-- Name: amt_tell_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_tell_sessions (
    trade_date date NOT NULL,
    bar_rule character varying(8) NOT NULL,
    contract character varying(10),
    tick_file text,
    state character varying(12) NOT NULL,
    n_bars integer,
    last_tick_at timestamp without time zone,
    n_trades bigint,
    contracts bigint,
    rth_contracts bigint,
    db_rth_contracts bigint,
    vol_diff_pct numeric(7,2),
    tail_backwards integer,
    baseline_n integer,
    bars_sha256 character varying(64),
    eval_ms integer,
    updated_at timestamp without time zone NOT NULL
);


--
-- Name: amt_tell_trades; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.amt_tell_trades (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    bar_rule character varying(8) NOT NULL,
    book character varying(4) NOT NULL,
    sig_idx integer NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    entry_idx integer NOT NULL,
    entry_at timestamp without time zone,
    entry_price numeric(10,2) NOT NULL,
    stop_price numeric(10,2) NOT NULL,
    risk_points numeric(8,2) NOT NULL,
    stop_fallback boolean NOT NULL,
    details jsonb NOT NULL,
    decision_hash character varying(16) NOT NULL,
    code_version jsonb NOT NULL,
    status character varying(8) NOT NULL,
    exit_idx integer,
    exit_bar_start timestamp without time zone,
    exit_reason character varying(12),
    exit_points numeric(8,2),
    net_dollars numeric(9,2),
    broke boolean,
    mfe_points numeric(8,2),
    path jsonb,
    detected_at timestamp without time zone NOT NULL,
    late_min numeric(8,1),
    updated_at timestamp without time zone NOT NULL,
    active_setup_id integer,
    order_state character varying(16)
);


--
-- Name: amt_tell_trades_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.amt_tell_trades_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: amt_tell_trades_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.amt_tell_trades_id_seq OWNED BY public.amt_tell_trades.id;


--
-- Name: argon_vacuum_shadow; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.argon_vacuum_shadow (
    id bigint NOT NULL,
    arm character varying(4) NOT NULL,
    trade_date date NOT NULL,
    bar_idx integer NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    bar_start_sec numeric(10,3),
    bar_end_sec numeric(10,3),
    entry_ref numeric(10,2) NOT NULL,
    init_risk_pts numeric(8,2),
    max_pb_bars integer,
    priors jsonb NOT NULL,
    feat jsonb,
    decision_hash character varying(16) NOT NULL,
    code_version jsonb NOT NULL,
    detected_at timestamp without time zone NOT NULL,
    late_min numeric(8,1),
    fwd_10 numeric(8,2),
    fwd_30 numeric(8,2),
    fwd_60 numeric(8,2),
    mfe_30 numeric(8,2),
    mae_30 numeric(8,2),
    outcome_at timestamp without time zone
);


--
-- Name: argon_vacuum_shadow_alarms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.argon_vacuum_shadow_alarms (
    id bigint NOT NULL,
    at timestamp without time zone DEFAULT now() NOT NULL,
    kind character varying(30) NOT NULL,
    detail jsonb
);


--
-- Name: argon_vacuum_shadow_alarms_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.argon_vacuum_shadow_alarms_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: argon_vacuum_shadow_alarms_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.argon_vacuum_shadow_alarms_id_seq OWNED BY public.argon_vacuum_shadow_alarms.id;


--
-- Name: argon_vacuum_shadow_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.argon_vacuum_shadow_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: argon_vacuum_shadow_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.argon_vacuum_shadow_id_seq OWNED BY public.argon_vacuum_shadow.id;


--
-- Name: argon_vacuum_shadow_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.argon_vacuum_shadow_sessions (
    trade_date date NOT NULL,
    contract character varying(8),
    tick_file text,
    state character varying(10),
    n_bars integer,
    n_rth_bars integer,
    n_cand integer,
    n_ffc integer,
    priors_n integer,
    last_tick_at timestamp without time zone,
    heartbeat_at timestamp without time zone,
    bars_sha256 character varying(64),
    notes jsonb
);


--
-- Name: auction_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auction_history (
    id integer NOT NULL,
    date date NOT NULL,
    prior_day text,
    prior_profile text,
    nl_trend text,
    nl30 integer,
    inv text,
    val_pos text,
    or_cond text,
    bias_dir text,
    conflict boolean,
    outcome text,
    actual_dir text,
    acd_score integer,
    pts_vs_open integer,
    or_high numeric,
    or_low numeric,
    a_up_level numeric,
    a_down_level numeric,
    a_up_fired boolean,
    a_down_fired boolean,
    prior_vah numeric,
    prior_val numeric,
    prior_poc numeric,
    session_high numeric,
    session_low numeric,
    session_close numeric,
    session_open numeric,
    pivot_bias text,
    bars jsonb,
    computed_at timestamp without time zone DEFAULT now()
);


--
-- Name: auction_history_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.auction_history_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: auction_history_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.auction_history_id_seq OWNED BY public.auction_history.id;


--
-- Name: auction_reads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auction_reads (
    id integer NOT NULL,
    trade_date date NOT NULL,
    overnight_inventory character varying(20),
    open_vs_prior_value character varying(20),
    prior_day_profile character varying(30),
    or_condition character varying(20),
    opening_call_type character varying(30),
    a_signal_override character varying(30),
    p3_value_migrating boolean,
    p3_vwap_holding boolean,
    p3_delta_confirming boolean,
    p3_auction_accepted boolean,
    p3_rotations_increasing boolean,
    updated_at timestamp without time zone DEFAULT now(),
    p1_updated_at timestamp with time zone,
    p2_updated_at timestamp with time zone,
    p3_updated_at timestamp with time zone,
    ts_overnight_inventory timestamp with time zone,
    ts_open_vs_prior_value timestamp with time zone,
    ts_prior_day_profile timestamp with time zone,
    ts_or_condition timestamp with time zone,
    ts_opening_call_type timestamp with time zone,
    ts_a_signal_override timestamp with time zone,
    ts_p3_value_migrating timestamp with time zone,
    ts_p3_vwap_holding timestamp with time zone,
    ts_p3_delta_confirming timestamp with time zone,
    ts_p3_auction_accepted timestamp with time zone,
    ts_p3_rotations_increasing timestamp with time zone
);


--
-- Name: auction_reads_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.auction_reads_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: auction_reads_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.auction_reads_id_seq OWNED BY public.auction_reads.id;


--
-- Name: break_run_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.break_run_events (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    range_kind character varying(4) NOT NULL,
    state character varying(20) NOT NULL,
    action character varying(10) NOT NULL,
    dir smallint,
    edge character varying(4),
    break_ts timestamp without time zone,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    range_high double precision,
    range_low double precision,
    px_ref double precision,
    px_from character varying(12),
    dist double precision,
    stop_px double precision,
    target_px double precision,
    contract character varying(12),
    n_range_bars integer,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone,
    runup_reading double precision,
    runup_cut double precision,
    runup_big boolean
);


--
-- Name: break_run_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.break_run_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: break_run_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.break_run_events_id_seq OWNED BY public.break_run_events.id;


--
-- Name: break_run_forward; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.break_run_forward (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    cell character varying(8) NOT NULL,
    contract character varying(12),
    break_ns bigint NOT NULL,
    entry_at timestamp with time zone NOT NULL,
    side smallint NOT NULL,
    range_high double precision,
    range_low double precision,
    adr20 double precision,
    entry_price double precision,
    dist_pts double precision,
    risk_pts double precision,
    code smallint,
    gross_pts double precision,
    held_min double precision,
    picker_forecast double precision,
    picker_taken boolean,
    forward boolean DEFAULT true NOT NULL,
    rule_sha character varying(16),
    logged_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    rule_near_half boolean
);


--
-- Name: break_run_forward_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.break_run_forward_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: break_run_forward_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.break_run_forward_id_seq OWNED BY public.break_run_forward.id;


--
-- Name: capitulation_exit_shadow; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.capitulation_exit_shadow (
    setup_id integer NOT NULL,
    setup_type character varying(60) NOT NULL,
    side smallint NOT NULL,
    bet_class character varying(24),
    origin_status character varying(12),
    session_track character varying(4),
    fired_at timestamp without time zone NOT NULL,
    resolved_at timestamp without time zone,
    entry_px numeric(10,2),
    actual_pnl numeric(10,2),
    forward boolean NOT NULL,
    at_boundary boolean,
    boundary_name character varying(12),
    boundary_dist_adr numeric(7,4),
    adr20 numeric(9,2),
    pivot_live boolean,
    pivot_tests integer,
    pivot_dist numeric(9,2),
    sig_event_id bigint,
    sig_fired_at timestamp without time zone,
    sig_ext numeric(8,4),
    sig_cutoff numeric(8,4),
    sig_exit_px numeric(10,2),
    virt_pnl numeric(10,2),
    delta_pnl numeric(10,2),
    state character varying(12) NOT NULL,
    code_version character varying(16) NOT NULL,
    computed_at timestamp without time zone DEFAULT now() NOT NULL,
    tags_at timestamp without time zone DEFAULT now() NOT NULL,
    near_boundary_stopw boolean,
    boundary_dist_stopw numeric(9,3),
    stop_width numeric(9,2),
    sig80_event_id bigint,
    sig80_fired_at timestamp without time zone,
    sig80_ext numeric(8,4),
    sig80_exit_px numeric(10,2),
    sig80_virt_pnl numeric(10,2),
    sig80_delta numeric(10,2),
    stop_px numeric(10,2),
    expires_at timestamp without time zone,
    c0_state character varying(8),
    c0_exit_at timestamp without time zone,
    c0_exit_px numeric(10,2),
    c0_pnl numeric(10,2),
    h_state character varying(8),
    h_exit_at timestamp without time zone,
    h_exit_px numeric(10,2),
    h_pnl numeric(10,2),
    h_sig_event_id bigint,
    hc0_delta numeric(10,2),
    ha_delta numeric(10,2),
    hold_arms_at timestamp without time zone
);


--
-- Name: combo_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.combo_stats (
    combo_id text NOT NULL,
    label text NOT NULL,
    category text,
    tier integer,
    levels text[],
    n integer,
    win_count integer,
    avg_pnl numeric(10,2),
    win_rate numeric(5,2),
    prox_pts numeric(6,2),
    session_range_start date,
    session_range_end date,
    last_analyzed timestamp with time zone DEFAULT now()
);


--
-- Name: condition_memory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.condition_memory (
    id integer NOT NULL,
    structural_state character varying(30) NOT NULL,
    nl30_bucket character varying(15) NOT NULL,
    opening_call character varying(30) NOT NULL,
    a_signal_quality character varying(20) NOT NULL,
    confluence_bucket character varying(15) NOT NULL,
    counter_trend boolean DEFAULT false NOT NULL,
    occurrences integer DEFAULT 0,
    wins integer DEFAULT 0,
    losses integer DEFAULT 0,
    breakeven integer DEFAULT 0,
    t1_hits integer DEFAULT 0,
    stops integer DEFAULT 0,
    total_pnl numeric DEFAULT 0,
    win_rate numeric,
    t1_hit_rate numeric,
    avg_pnl numeric,
    expectancy numeric,
    occurrences_last30 integer DEFAULT 0,
    wins_last30 integer DEFAULT 0,
    win_rate_last30 numeric,
    avg_pnl_last30 numeric,
    win_rate_trend character varying(12),
    sufficient_data boolean DEFAULT false,
    first_seen date,
    last_seen date,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: condition_memory_backup_20260831; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.condition_memory_backup_20260831 (
    id integer,
    structural_state character varying(30),
    nl30_bucket character varying(15),
    opening_call character varying(30),
    a_signal_quality character varying(20),
    confluence_bucket character varying(15),
    counter_trend boolean,
    occurrences integer,
    wins integer,
    losses integer,
    breakeven integer,
    t1_hits integer,
    stops integer,
    total_pnl numeric,
    win_rate numeric,
    t1_hit_rate numeric,
    avg_pnl numeric,
    expectancy numeric,
    occurrences_last30 integer,
    wins_last30 integer,
    win_rate_last30 numeric,
    avg_pnl_last30 numeric,
    win_rate_trend character varying(12),
    sufficient_data boolean,
    first_seen date,
    last_seen date,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: condition_memory_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.condition_memory_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: condition_memory_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.condition_memory_id_seq OWNED BY public.condition_memory.id;


--
-- Name: condition_memory_session_pnl_fix_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.condition_memory_session_pnl_fix_backup_20260719 (
    id integer,
    structural_state character varying(30),
    nl30_bucket character varying(15),
    opening_call character varying(30),
    a_signal_quality character varying(20),
    confluence_bucket character varying(15),
    counter_trend boolean,
    occurrences integer,
    wins integer,
    losses integer,
    breakeven integer,
    t1_hits integer,
    stops integer,
    total_pnl numeric,
    win_rate numeric,
    t1_hit_rate numeric,
    avg_pnl numeric,
    expectancy numeric,
    occurrences_last30 integer,
    wins_last30 integer,
    win_rate_last30 numeric,
    avg_pnl_last30 numeric,
    win_rate_trend character varying(12),
    sufficient_data boolean,
    first_seen date,
    last_seen date,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: crude_api_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.crude_api_events (
    id integer NOT NULL,
    root character varying(4) DEFAULT 'CL'::character varying NOT NULL,
    trade_date date NOT NULL,
    attempt integer DEFAULT 1 NOT NULL,
    session_date date,
    state character varying(16) NOT NULL,
    side character varying(10),
    reason character varying(24),
    r double precision,
    p_1630 double precision,
    p_1700 double precision,
    adr20 double precision,
    stop_mult double precision,
    stop_points double precision,
    cl_contract character varying(8),
    order_contract character varying(8),
    mcl_symbol character varying(12),
    ltd date,
    sessions_to_ltd integer,
    newest_record_et timestamp without time zone,
    delayed_feed boolean DEFAULT false NOT NULL,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    why text,
    rule_sha character varying(16),
    tape_1805 double precision,
    tape_1025 double precision,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: crude_api_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.crude_api_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: crude_api_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.crude_api_events_id_seq OWNED BY public.crude_api_events.id;


--
-- Name: custom_field_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_field_definitions (
    id integer NOT NULL,
    field_name character varying(100) NOT NULL,
    field_type character varying(50) NOT NULL,
    field_category character varying(50) NOT NULL,
    options jsonb,
    is_required boolean DEFAULT false,
    display_order integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT custom_field_definitions_field_category_check CHECK (((field_category)::text = ANY ((ARRAY['trade'::character varying, 'daily_log'::character varying])::text[]))),
    CONSTRAINT custom_field_definitions_field_type_check CHECK (((field_type)::text = ANY ((ARRAY['text'::character varying, 'number'::character varying, 'select'::character varying, 'date'::character varying, 'textarea'::character varying, 'checkbox'::character varying])::text[])))
);


--
-- Name: custom_field_definitions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.custom_field_definitions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: custom_field_definitions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.custom_field_definitions_id_seq OWNED BY public.custom_field_definitions.id;


--
-- Name: daily_ai_reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_ai_reviews (
    id integer NOT NULL,
    review_date date NOT NULL,
    generated_at timestamp with time zone DEFAULT now() NOT NULL,
    setups_reviewed jsonb,
    ai_response text NOT NULL,
    flags jsonb,
    stop_target_analysis jsonb,
    data_requests jsonb,
    augmented_response text,
    input_tokens integer,
    output_tokens integer,
    cost_usd numeric(8,5),
    model character varying(60),
    total_cost_usd numeric(8,5)
);


--
-- Name: daily_ai_reviews_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daily_ai_reviews_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: daily_ai_reviews_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daily_ai_reviews_id_seq OWNED BY public.daily_ai_reviews.id;


--
-- Name: daily_charts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_charts (
    log_date date NOT NULL,
    image_path text NOT NULL,
    chart_type text DEFAULT 'daily'::text,
    analysis text,
    analyzed_at timestamp with time zone,
    api_calls integer DEFAULT 0,
    created_at timestamp with time zone DEFAULT now(),
    chart_start text,
    chart_end text,
    chart_price_low numeric,
    chart_price_high numeric
);


--
-- Name: daily_coaching; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_coaching (
    id integer NOT NULL,
    session_date date NOT NULL,
    trades_count integer,
    session_pnl numeric,
    largest_missed_profit numeric,
    raw_context jsonb,
    coaching_text text,
    coaching_read boolean DEFAULT false,
    created_at timestamp without time zone DEFAULT now(),
    peak_pnl numeric,
    give_back numeric
);


--
-- Name: daily_coaching_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daily_coaching_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: daily_coaching_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daily_coaching_id_seq OWNED BY public.daily_coaching.id;


--
-- Name: daily_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_logs (
    id integer NOT NULL,
    log_date date NOT NULL,
    sleep_quality character varying(20),
    mood character varying(50),
    market_condition character varying(50),
    pre_market_notes text,
    post_market_notes text,
    lessons_learned text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: daily_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daily_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: daily_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daily_logs_id_seq OWNED BY public.daily_logs.id;


--
-- Name: trades; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trades (
    id integer NOT NULL,
    log_date date NOT NULL,
    entry_time timestamp without time zone NOT NULL,
    exit_time timestamp without time zone,
    symbol character varying(20) NOT NULL,
    direction character varying(10) NOT NULL,
    quantity integer NOT NULL,
    entry_price numeric(10,2) NOT NULL,
    exit_price numeric(10,2),
    stop_loss numeric(10,2),
    target numeric(10,2),
    pnl numeric(10,2),
    fees numeric(10,2) DEFAULT 0,
    setup_type character varying(100),
    trade_notes text,
    mistakes text,
    emotional_state character varying(50),
    risk_reward_ratio numeric(5,2),
    tags text[],
    custom_fields jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    acd_signal character varying(20),
    acd_number_line_at_entry integer,
    acd_monthly_bias character varying(20),
    wyckoff_setup character varying(30),
    spring_volume_type character varying(10),
    support_resistance_level numeric,
    follow_through boolean,
    level_proximity jsonb,
    is_rth boolean GENERATED ALWAYS AS ((((EXTRACT(hour FROM ((entry_time AT TIME ZONE 'UTC'::text) AT TIME ZONE 'America/New_York'::text)) > (9)::numeric) OR ((EXTRACT(hour FROM ((entry_time AT TIME ZONE 'UTC'::text) AT TIME ZONE 'America/New_York'::text)) = (9)::numeric) AND (EXTRACT(minute FROM ((entry_time AT TIME ZONE 'UTC'::text) AT TIME ZONE 'America/New_York'::text)) >= (30)::numeric))) AND (EXTRACT(hour FROM ((entry_time AT TIME ZONE 'UTC'::text) AT TIME ZONE 'America/New_York'::text)) < (16)::numeric))) STORED,
    CONSTRAINT trades_direction_check CHECK (((direction)::text = ANY ((ARRAY['LONG'::character varying, 'SHORT'::character varying])::text[])))
);


--
-- Name: daily_performance; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.daily_performance AS
 SELECT log_date,
    count(*) AS total_trades,
    sum(
        CASE
            WHEN (pnl > (0)::numeric) THEN 1
            ELSE 0
        END) AS winning_trades,
    sum(
        CASE
            WHEN (pnl < (0)::numeric) THEN 1
            ELSE 0
        END) AS losing_trades,
    round(sum(pnl), 2) AS daily_pnl,
    round(avg(pnl), 2) AS avg_pnl_per_trade,
    round(max(pnl), 2) AS best_trade,
    round(min(pnl), 2) AS worst_trade,
    round((((sum(
        CASE
            WHEN (pnl > (0)::numeric) THEN 1
            ELSE 0
        END))::numeric / (count(*))::numeric) * (100)::numeric), 2) AS win_rate
   FROM public.trades t
  WHERE (exit_time IS NOT NULL)
  GROUP BY log_date
  ORDER BY log_date DESC;


--
-- Name: daily_performance_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_performance_log (
    id integer NOT NULL,
    trade_date date NOT NULL,
    structural_state character varying(30),
    nl30_at_open integer,
    nl10_at_open integer,
    opening_call character varying(30),
    a_signal_direction character varying(20),
    a_signal_quality character varying(20),
    confluence_score_pre integer,
    confluence_score_peak integer,
    counter_trend boolean DEFAULT false,
    total_trades integer DEFAULT 0,
    winners integer DEFAULT 0,
    losers integer DEFAULT 0,
    breakeven integer DEFAULT 0,
    session_pnl numeric DEFAULT 0,
    win_rate numeric,
    t1_hit boolean,
    stopped_out boolean,
    max_favorable numeric,
    max_adverse numeric,
    phase_change_alerts_count integer DEFAULT 0,
    phase_change_reversed integer DEFAULT 0,
    close_position character varying(10),
    value_migrated character varying(15),
    sufficient_session_data boolean DEFAULT false,
    notes text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: daily_performance_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daily_performance_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: daily_performance_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daily_performance_log_id_seq OWNED BY public.daily_performance_log.id;


--
-- Name: daily_performance_log_session_pnl_fix_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_performance_log_session_pnl_fix_backup_20260719 (
    id integer,
    trade_date date,
    structural_state character varying(30),
    nl30_at_open integer,
    nl10_at_open integer,
    opening_call character varying(30),
    a_signal_direction character varying(20),
    a_signal_quality character varying(20),
    confluence_score_pre integer,
    confluence_score_peak integer,
    counter_trend boolean,
    total_trades integer,
    winners integer,
    losers integer,
    breakeven integer,
    session_pnl numeric,
    win_rate numeric,
    t1_hit boolean,
    stopped_out boolean,
    max_favorable numeric,
    max_adverse numeric,
    phase_change_alerts_count integer,
    phase_change_reversed integer,
    close_position character varying(10),
    value_migrated character varying(15),
    sufficient_session_data boolean,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: daily_rth_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_rth_stats (
    trade_date date NOT NULL,
    rth_high numeric(12,4) NOT NULL,
    rth_low numeric(12,4) NOT NULL,
    rth_range numeric(12,4) NOT NULL,
    n_bars integer NOT NULL,
    built_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: day_regime_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.day_regime_log (
    trade_date date NOT NULL,
    adr20 double precision,
    rth_open double precision,
    prev_close double precision,
    gap_adr double precision,
    cluster_near_open integer,
    near_open integer,
    max_cluster integer,
    n_levels integer,
    forward boolean NOT NULL,
    computed_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    on_vah double precision,
    on_val double precision,
    onva_side integer
);


--
-- Name: day_state_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.day_state_log (
    id bigint NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    kind character varying(8) NOT NULL,
    session_key date NOT NULL,
    bar_time timestamp without time zone NOT NULL,
    state character varying(20) NOT NULL,
    prev_state character varying(20),
    z1d numeric,
    z1u numeric,
    s2d numeric,
    s2u numeric,
    close numeric
);


--
-- Name: day_state_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.day_state_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: day_state_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.day_state_log_id_seq OWNED BY public.day_state_log.id;


--
-- Name: daytype_accuracy_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daytype_accuracy_log (
    id integer NOT NULL,
    trade_date date NOT NULL,
    intraday_call text,
    eod_truth text,
    matched boolean,
    session_range numeric,
    close_pct numeric,
    trend_strength numeric,
    or_width numeric,
    nl30 numeric,
    logged_at timestamp with time zone DEFAULT now()
);


--
-- Name: daytype_accuracy_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daytype_accuracy_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: daytype_accuracy_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daytype_accuracy_log_id_seq OWNED BY public.daytype_accuracy_log.id;


--
-- Name: defended_break_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.defended_break_tags (
    source_id integer NOT NULL,
    setup_type text NOT NULL,
    origin_status text,
    trade_date date NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    direction smallint NOT NULL,
    status text NOT NULL,
    relation text NOT NULL,
    break_level text,
    break_dir smallint,
    break_age_min real,
    defended_count integer,
    code_version text NOT NULL,
    tagged_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: developing_value_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log (
    id integer NOT NULL,
    trade_date date NOT NULL,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone DEFAULT now()
);


--
-- Name: developing_value_log_barfix1_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log_barfix1_backup_20261110 (
    id integer,
    trade_date date,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone
);


--
-- Name: developing_value_log_barfix2_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log_barfix2_backup_20261110 (
    id integer,
    trade_date date,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone
);


--
-- Name: developing_value_log_halfday_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log_halfday_backup_20261027 (
    id integer,
    trade_date date,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone
);


--
-- Name: developing_value_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.developing_value_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: developing_value_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.developing_value_log_id_seq OWNED BY public.developing_value_log.id;


--
-- Name: developing_value_log_nqbad_backup_20261005; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log_nqbad_backup_20261005 (
    id integer,
    trade_date date,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone
);


--
-- Name: developing_value_log_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.developing_value_log_repair_backup_20261027 (
    id integer,
    trade_date date,
    poc numeric(10,2),
    vah numeric(10,2),
    val numeric(10,2),
    session_high numeric(10,2),
    session_low numeric(10,2),
    session_close numeric(10,2),
    poc_delta_vs_prior numeric(10,2),
    va_overlap_pct_vs_prior numeric(6,4),
    migration_dir_vs_prior text,
    hold_or_reject_vs_prior text,
    computed_at timestamp without time zone
);


--
-- Name: dll_daily_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dll_daily_events (
    account_id text NOT NULL,
    log_date date NOT NULL,
    daily_pnl numeric NOT NULL,
    daily_loss_limit numeric NOT NULL,
    event_type text NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT dll_daily_events_event_type_check CHECK ((event_type = ANY (ARRAY['WARNING'::text, 'BREACH'::text])))
);


--
-- Name: dynamic_edges_mining; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dynamic_edges_mining (
    id integer NOT NULL,
    setup_type text NOT NULL,
    dimension text NOT NULL,
    segment text NOT NULL,
    tested_n integer NOT NULL,
    wins integer NOT NULL,
    win_rate numeric(5,2) NOT NULL,
    baseline_n integer NOT NULL,
    baseline_win_rate numeric(5,2) NOT NULL,
    deviation numeric(5,2) NOT NULL,
    z_score numeric(5,2) NOT NULL,
    p_value numeric(5,4) NOT NULL,
    status text NOT NULL,
    updated_at timestamp with time zone DEFAULT now(),
    run_date date NOT NULL
);


--
-- Name: dynamic_edges_mining_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dynamic_edges_mining_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dynamic_edges_mining_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dynamic_edges_mining_id_seq OWNED BY public.dynamic_edges_mining.id;


--
-- Name: edge_test_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.edge_test_days (
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    state character varying(24) NOT NULL,
    adr_pts double precision,
    edges jsonb DEFAULT '[]'::jsonb NOT NULL,
    runs integer DEFAULT 1 NOT NULL,
    first_run_at timestamp without time zone,
    last_run_at timestamp without time zone,
    bars_through timestamp without time zone,
    source character varying(10),
    rule_sha character varying(16),
    rebuilt_at timestamp without time zone,
    n_live integer,
    n_rebuilt integer,
    n_mismatch integer,
    cash_bars integer,
    contract character varying(12)
);


--
-- Name: edge_test_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.edge_test_log (
    id bigint NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    kind character varying(4) NOT NULL,
    side smallint NOT NULL,
    event character varying(10) NOT NULL,
    num integer NOT NULL,
    level double precision NOT NULL,
    poke_ts timestamp without time zone NOT NULL,
    reclaim_ts timestamp without time zone,
    entry_ts timestamp without time zone,
    entry_open double precision,
    away_adr double precision,
    adr_pts double precision,
    logged_at timestamp without time zone NOT NULL,
    late_min double precision,
    source character varying(10),
    rule_sha character varying(16)
);


--
-- Name: edge_test_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.edge_test_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: edge_test_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.edge_test_log_id_seq OWNED BY public.edge_test_log.id;


--
-- Name: engine_reads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.engine_reads (
    id integer NOT NULL,
    trade_date date NOT NULL,
    read_type character varying(30) NOT NULL,
    signal_value character varying(30) NOT NULL,
    session_bias_context character varying(10),
    nl30 integer,
    or_cond character varying(20),
    predicted_direction character varying(10),
    outcome character varying(20),
    pts_vs_open integer,
    outcome_detail text,
    evaluated_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: engine_reads_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.engine_reads_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: engine_reads_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.engine_reads_id_seq OWNED BY public.engine_reads.id;


--
-- Name: entry_drift_guard_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entry_drift_guard_log (
    id integer NOT NULL,
    setup_id integer,
    setup_type character varying(40),
    checked_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    mode character varying(12) NOT NULL,
    ref_px numeric(12,2),
    ref_tick_at timestamp without time zone,
    model_px numeric(12,2),
    stop_px numeric(12,2),
    r double precision,
    cut double precision,
    q double precision,
    hist_n integer,
    would_skip boolean NOT NULL,
    stale boolean NOT NULL,
    reason character varying(30) NOT NULL,
    note text
);


--
-- Name: entry_drift_guard_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.entry_drift_guard_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: entry_drift_guard_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.entry_drift_guard_log_id_seq OWNED BY public.entry_drift_guard_log.id;


--
-- Name: es_front_calendar; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.es_front_calendar (
    trade_date date NOT NULL,
    contract text NOT NULL,
    is_roll_day boolean DEFAULT false NOT NULL,
    basis text NOT NULL,
    rth_volume_front bigint,
    rth_volume_leader bigint,
    leader_contract text,
    rth_minutes integer
);


--
-- Name: es_front_calendar_backup_20261201; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.es_front_calendar_backup_20261201 (
    trade_date date,
    contract text,
    is_roll_day boolean,
    basis text,
    rth_volume_front bigint,
    rth_volume_leader bigint,
    leader_contract text,
    rth_minutes integer
);


--
-- Name: event_calendar; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_calendar (
    event_date date NOT NULL,
    event_type character varying(16) NOT NULL,
    event_time_et character varying(5),
    ref text,
    source text NOT NULL,
    loaded_at timestamp without time zone DEFAULT LOCALTIMESTAMP NOT NULL
);


--
-- Name: event_window_profile; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_window_profile (
    id bigint NOT NULL,
    computed_at timestamp with time zone DEFAULT now() NOT NULL,
    event_type character varying(16) NOT NULL,
    event_time_et character varying(5) NOT NULL,
    from_min integer,
    to_min integer,
    events integer NOT NULL,
    placebo_days integer NOT NULL,
    rows jsonb NOT NULL
);


--
-- Name: event_window_profile_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.event_window_profile_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: event_window_profile_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.event_window_profile_id_seq OWNED BY public.event_window_profile.id;


--
-- Name: expiry_week_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.expiry_week_events (
    id integer NOT NULL,
    root character varying(8) NOT NULL,
    trade_date date NOT NULL,
    arm character varying(8),
    setup_type character varying(30),
    contract character varying(16),
    expiring_contract boolean,
    rth_open double precision,
    c0959 double precision,
    n_bars integer,
    last_tick_et timestamp without time zone,
    adr20 double precision,
    adr_based_on character varying(16),
    stop_mult double precision,
    stop_dist double precision,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    state character varying(24) NOT NULL,
    action character varying(16) NOT NULL,
    dir smallint,
    px_ref double precision,
    stop_px double precision,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    link_status character varying(24),
    setup_id integer,
    linked_at timestamp without time zone
);


--
-- Name: expiry_week_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.expiry_week_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: expiry_week_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.expiry_week_events_id_seq OWNED BY public.expiry_week_events.id;


--
-- Name: fire_sim_outcomes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fire_sim_outcomes (
    setup_id integer NOT NULL,
    sim_version text NOT NULL,
    trade_date date NOT NULL,
    session_date date NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone,
    create_lag_min double precision,
    setup_type text NOT NULL,
    origin_status text NOT NULL,
    is_cluster_primary boolean DEFAULT false NOT NULL,
    pass_real boolean DEFAULT false NOT NULL,
    pass_mtm boolean DEFAULT false NOT NULL,
    bet_class text NOT NULL,
    strategy_family text NOT NULL,
    base_level text NOT NULL,
    direction text,
    session text NOT NULL,
    entry_kind text NOT NULL,
    is_sim_forward boolean DEFAULT false NOT NULL,
    sim_forward_added_date date,
    sim_exit_model text DEFAULT 'STOP_TARGET_EXPIRY'::text NOT NULL,
    valid_geometry boolean DEFAULT true NOT NULL,
    filled_r boolean DEFAULT false NOT NULL,
    fill_mode_r text,
    outcome_r text,
    dollars_r double precision,
    entry_r double precision,
    exit_r double precision,
    t_entry_r double precision,
    t_exit_r double precision,
    mae_pts_r double precision,
    mfe_pts_r double precision,
    filled_s boolean DEFAULT false NOT NULL,
    fill_mode_s text,
    outcome_s text,
    dollars_s double precision,
    entry_s double precision,
    exit_s double precision,
    t_entry_s double precision,
    t_exit_s double precision,
    mae_pts_s double precision,
    mfe_pts_s double precision,
    simulated_at timestamp with time zone DEFAULT now() NOT NULL,
    filled_l boolean DEFAULT false NOT NULL,
    fill_mode_l text,
    outcome_l text,
    dollars_l double precision,
    entry_l double precision,
    exit_l double precision,
    t_entry_l double precision,
    t_exit_l double precision,
    mae_pts_l double precision,
    mfe_pts_l double precision
);


--
-- Name: fire_vx_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fire_vx_tags (
    setup_id integer NOT NULL,
    tagged_at timestamp with time zone DEFAULT now() NOT NULL,
    vx1 numeric,
    vx2 numeric,
    spread numeric,
    vx1_p33 numeric,
    vx1_p67 numeric,
    spread_p33 numeric,
    spread_p67 numeric,
    regime character varying(10) NOT NULL,
    vx_bar_ts timestamp without time zone,
    reason text,
    CONSTRAINT chk_fire_vx_tags_regime CHECK (((regime)::text = ANY ((ARRAY['STRESS'::character varying, 'CONTANGO'::character varying, 'NEUTRAL'::character varying, 'UNKNOWN'::character varying])::text[])))
);


--
-- Name: forecast_models; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.forecast_models (
    id integer NOT NULL,
    version character varying(40) NOT NULL,
    horizon_min integer NOT NULL,
    role character varying(12) NOT NULL,
    trained_through date NOT NULL,
    train_n integer NOT NULL,
    feature_names jsonb NOT NULL,
    params jsonb NOT NULL,
    notes jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT forecast_models_role_check CHECK (((role)::text = ANY ((ARRAY['CHAMPION'::character varying, 'CHALLENGER'::character varying, 'RETIRED'::character varying])::text[])))
);


--
-- Name: forecast_models_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.forecast_models_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: forecast_models_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.forecast_models_id_seq OWNED BY public.forecast_models.id;


--
-- Name: forecast_points; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.forecast_points (
    trade_date date NOT NULL,
    bar_idx integer NOT NULL,
    ts_sec double precision NOT NULL,
    features jsonb NOT NULL,
    preds jsonb DEFAULT '{}'::jsonb NOT NULL,
    realized jsonb,
    validated boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: forecast_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.forecast_tags (
    kind character varying(12) NOT NULL,
    ref_id bigint NOT NULL,
    trade_date date NOT NULL,
    setup_type character varying(80),
    fired_at timestamp without time zone,
    ts_sec double precision NOT NULL,
    bar_idx integer NOT NULL,
    in_primary_window boolean NOT NULL,
    features jsonb NOT NULL,
    preds jsonb NOT NULL,
    validated boolean DEFAULT false NOT NULL,
    tagged_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT forecast_tags_kind_check CHECK (((kind)::text = ANY ((ARRAY['ROSTER_FIRE'::character varying, 'TELL_TRADE'::character varying])::text[])))
);


--
-- Name: gap_reversal_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gap_reversal_events (
    id integer NOT NULL,
    root character varying(4) DEFAULT 'NQ'::character varying NOT NULL,
    trade_date date NOT NULL,
    contract character varying(16),
    prior_contract character varying(16),
    prior_close double precision,
    live_price double precision,
    price_age_s double precision,
    gap double precision,
    ratio double precision,
    cut double precision,
    cut_source character varying(10),
    n_hist_sessions integer,
    adr20_cash double precision,
    adr20_full double precision,
    rule_fired character varying(6),
    side character varying(10) NOT NULL,
    reason character varying(24),
    stop_points double precision,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: gap_reversal_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.gap_reversal_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: gap_reversal_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.gap_reversal_events_id_seq OWNED BY public.gap_reversal_events.id;


--
-- Name: gated_candidates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gated_candidates (
    id bigint NOT NULL,
    evaluated_at timestamp without time zone DEFAULT now() NOT NULL,
    trade_date date NOT NULL,
    setup_type character varying(60) NOT NULL,
    gate_name character varying(60) NOT NULL,
    gate_reason text,
    would_have_entry numeric,
    would_have_stop numeric,
    would_have_target numeric,
    bet_class character varying(24)
);


--
-- Name: gated_candidates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.gated_candidates_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: gated_candidates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.gated_candidates_id_seq OWNED BY public.gated_candidates.id;


--
-- Name: gold_auction_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gold_auction_events (
    id integer NOT NULL,
    root character varying(4) DEFAULT 'GC'::character varying NOT NULL,
    trade_date date NOT NULL,
    contract character varying(16),
    state character varying(10) NOT NULL,
    side character varying(10),
    reason character varying(24),
    live_price double precision,
    price_age_s double precision,
    adr20 double precision,
    stop_mult double precision,
    stop_points double precision,
    store_through date,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    why text,
    rule_sha character varying(16),
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: gold_auction_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.gold_auction_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: gold_auction_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.gold_auction_events_id_seq OWNED BY public.gold_auction_events.id;


--
-- Name: gold_month_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gold_month_events (
    id integer NOT NULL,
    root character varying(8) DEFAULT 'GC'::character varying NOT NULL,
    trade_date date NOT NULL,
    contract character varying(16) NOT NULL,
    level_name character varying(8) NOT NULL,
    level_px double precision NOT NULL,
    touch_min smallint NOT NULL,
    touch_et character varying(5) NOT NULL,
    dir smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    state character varying(24) NOT NULL,
    action character varying(16) NOT NULL,
    px_ref double precision NOT NULL,
    stop_px double precision,
    stop_pts double precision,
    adr20 double precision,
    ctx jsonb,
    why text,
    rule_sha character varying(16),
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    link_status character varying(24),
    setup_id integer,
    linked_at timestamp without time zone
);


--
-- Name: gold_month_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.gold_month_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: gold_month_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.gold_month_events_id_seq OWNED BY public.gold_month_events.id;


--
-- Name: grind_live_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.grind_live_days (
    trade_date date NOT NULL,
    state character varying(24) NOT NULL,
    history_last date,
    contract character varying(10),
    minutes_evaluated integer DEFAULT 0 NOT NULL,
    events integer DEFAULT 0 NOT NULL,
    last_eval timestamp without time zone,
    last_error text,
    audit_ok boolean,
    audit_detail jsonb,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: grind_live_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.grind_live_events (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    t_sec integer NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    code character varying(8),
    px_t numeric(10,2) NOT NULL,
    swing_close numeric(10,2),
    swing_wick numeric(10,2) NOT NULL,
    prev_swing numeric(10,2),
    u_t numeric(9,3),
    sigma double precision,
    k smallint,
    htf boolean,
    depth numeric(7,4),
    quiet boolean,
    decision_hash character varying(16) NOT NULL,
    detected_at timestamp without time zone NOT NULL,
    late_sec numeric(9,1),
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone,
    rth_close numeric(10,2),
    m_day numeric(9,4),
    usd_no_stop numeric(9,2),
    outcome_at timestamp without time zone,
    min_low_to_close numeric(10,2),
    wick_stop_hit boolean
);


--
-- Name: grind_live_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.grind_live_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: grind_live_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.grind_live_events_id_seq OWNED BY public.grind_live_events.id;


--
-- Name: import_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.import_log (
    id integer NOT NULL,
    import_time timestamp without time zone DEFAULT now() NOT NULL,
    file_used character varying(255),
    imported integer DEFAULT 0,
    skipped integer DEFAULT 0,
    errors integer DEFAULT 0,
    trigger character varying(20),
    notes text
);


--
-- Name: import_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.import_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: import_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.import_log_id_seq OWNED BY public.import_log.id;


--
-- Name: iv_daily_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.iv_daily_history (
    trade_date date NOT NULL,
    symbol character varying(10) NOT NULL,
    open numeric,
    high numeric,
    low numeric,
    close numeric NOT NULL,
    source text DEFAULT 'cboe_csv'::text NOT NULL,
    ingested_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT chk_iv_daily_history_close_pos CHECK ((close > (0)::numeric)),
    CONSTRAINT chk_iv_daily_history_high_pos CHECK (((high IS NULL) OR (high > (0)::numeric))),
    CONSTRAINT chk_iv_daily_history_hl CHECK (((low IS NULL) OR (high IS NULL) OR (low <= high))),
    CONSTRAINT chk_iv_daily_history_low_pos CHECK (((low IS NULL) OR (low > (0)::numeric))),
    CONSTRAINT chk_iv_daily_history_open_pos CHECK (((open IS NULL) OR (open > (0)::numeric)))
);


--
-- Name: job_timings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_timings (
    id bigint NOT NULL,
    job character varying(30) NOT NULL,
    step character varying(80) NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    duration_s numeric NOT NULL,
    exit_code integer,
    git_sha character varying(40),
    verdict jsonb
);


--
-- Name: job_timings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.job_timings_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: job_timings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.job_timings_id_seq OWNED BY public.job_timings.id;


--
-- Name: lab_trials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.lab_trials (
    id bigint NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    domain text NOT NULL,
    data_window text NOT NULL,
    page text NOT NULL,
    config_hash text NOT NULL,
    config jsonb NOT NULL,
    k_choices integer DEFAULT 1 NOT NULL,
    look_id bigint
);


--
-- Name: lab_trials_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.lab_trials_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: lab_trials_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.lab_trials_id_seq OWNED BY public.lab_trials.id;


--
-- Name: learning_digest_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.learning_digest_events (
    id integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    event_type character varying(30) NOT NULL,
    signal_name character varying(100) NOT NULL,
    old_value text,
    new_value text,
    description text NOT NULL,
    magnitude numeric,
    shown boolean DEFAULT false NOT NULL
);


--
-- Name: learning_digest_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.learning_digest_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: learning_digest_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.learning_digest_events_id_seq OWNED BY public.learning_digest_events.id;


--
-- Name: level_confluence_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_confluence_tags (
    setup character varying(8) NOT NULL,
    source_id bigint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    trade_date date NOT NULL,
    track character varying(4),
    direction smallint NOT NULL,
    price numeric(10,2) NOT NULL,
    adr20 numeric(9,2),
    n_levels smallint,
    ahead_name character varying(12),
    ahead_price numeric(10,2),
    ahead_dist_adr numeric(8,4),
    ahead_defended boolean,
    behind_name character varying(12),
    behind_price numeric(10,2),
    behind_dist_adr numeric(8,4),
    behind_cross_min numeric(6,1),
    any_name character varying(12),
    any_price numeric(10,2),
    any_dist_adr numeric(8,4),
    any_side smallint,
    any_defended boolean,
    pivot_hi_live boolean,
    pivot_lo_live boolean,
    extra jsonb,
    code_version character varying(16) NOT NULL,
    computed_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: level_prices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices (
    trade_date date NOT NULL,
    level_name text NOT NULL,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone DEFAULT now()
);


--
-- Name: level_prices_3m_va_lookahead_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_3m_va_lookahead_backup_20260719 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_barfix1_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_barfix1_backup_20261110 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_barfix2_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_barfix2_backup_20261110 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_cmp_stored; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_cmp_stored (
    trade_date date NOT NULL,
    level_name text NOT NULL,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone DEFAULT now()
);


--
-- Name: level_prices_cmp_tick; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_cmp_tick (
    trade_date date NOT NULL,
    level_name text NOT NULL,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone DEFAULT now()
);


--
-- Name: level_prices_halfday_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_halfday_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_ib_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_ib_backup_20260714 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_monthlyvwap_rth_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_monthlyvwap_rth_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_monthshift_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_monthshift_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_nqbad_backup_20261005; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_nqbad_backup_20261005 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_onh_onl_calendar_window_backup_20261026; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_onh_onl_calendar_window_backup_20261026 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_or_rename_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_or_rename_backup_20260812 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_pass3_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_pass3_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_pass4_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_pass4_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_repair_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_va_bucketing_backup_20260717; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_va_bucketing_backup_20260717 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_vwap_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_vwap_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_weekly_open_backup_20260720; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_weekly_open_backup_20260720 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_weeklyvwap_backup_20260714; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_weeklyvwap_backup_20260714 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_prices_weeklyvwap_rth_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_prices_weeklyvwap_rth_backup_20261027 (
    trade_date date,
    level_name text,
    price numeric(12,4),
    category text,
    computed_at timestamp with time zone
);


--
-- Name: level_regime_performance; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_regime_performance (
    id integer NOT NULL,
    level_name character varying(30),
    vol_regime character varying(15),
    dir_regime character varying(15),
    range_regime character varying(15),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    avg_mfe numeric,
    avg_mae numeric,
    vs_overall character varying(15),
    last_computed date DEFAULT CURRENT_DATE
);


--
-- Name: level_regime_performance_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.level_regime_performance_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: level_regime_performance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.level_regime_performance_id_seq OWNED BY public.level_regime_performance.id;


--
-- Name: level_touches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.level_touches (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    session character varying(8) NOT NULL,
    level_name character varying(60) NOT NULL,
    level_price numeric NOT NULL,
    touched_at timestamp without time zone NOT NULL,
    approach character varying(12) NOT NULL,
    bounce_pts numeric NOT NULL,
    break_pts numeric NOT NULL,
    outcome character varying(12) NOT NULL,
    resolved_at timestamp without time zone,
    max_away_pts numeric,
    max_through_pts numeric,
    price_at_touch numeric,
    ref_setup_type character varying(60),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: level_touches_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.level_touches_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: level_touches_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.level_touches_id_seq OWNED BY public.level_touches.id;


--
-- Name: live_attestations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.live_attestations (
    id integer NOT NULL,
    checked_at timestamp with time zone DEFAULT now() NOT NULL,
    trade_date date NOT NULL,
    check_name character varying(40) NOT NULL,
    status character varying(12) NOT NULL,
    detail jsonb,
    CONSTRAINT live_attestations_status_check CHECK (((status)::text = ANY ((ARRAY['OK'::character varying, 'DIVERGENCE'::character varying, 'ERROR'::character varying, 'SKIPPED'::character varying])::text[])))
);


--
-- Name: live_attestations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.live_attestations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: live_attestations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.live_attestations_id_seq OWNED BY public.live_attestations.id;


--
-- Name: live_reads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.live_reads (
    id integer NOT NULL,
    trade_date date NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    direction text NOT NULL,
    entry_price numeric(10,2) NOT NULL,
    note text,
    exit_price numeric(10,2),
    actual_pnl numeric(10,2),
    nearest_level_name text,
    nearest_level_value numeric(10,2),
    nearest_level_dist integer,
    bar_body_pct integer,
    bar_dir text,
    et_min integer,
    day_type text,
    cum_delta_at_entry integer,
    attributed_setups text[],
    outcome text,
    pnl_pts numeric(8,2),
    CONSTRAINT live_reads_direction_check CHECK ((direction = ANY (ARRAY['LONG'::text, 'SHORT'::text]))),
    CONSTRAINT live_reads_outcome_check CHECK ((outcome = ANY (ARRAY['WIN'::text, 'LOSS'::text, 'SCRATCH'::text, 'OPEN'::text])))
);


--
-- Name: live_reads_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.live_reads_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: live_reads_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.live_reads_id_seq OWNED BY public.live_reads.id;


--
-- Name: macro_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.macro_events (
    id integer NOT NULL,
    event_date date NOT NULL,
    event_type character varying(50) NOT NULL,
    event_time time without time zone,
    impact_level character varying(20) DEFAULT 'HIGH'::character varying,
    notes text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: macro_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.macro_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: macro_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.macro_events_id_seq OWNED BY public.macro_events.id;


--
-- Name: mining_candidate_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mining_candidate_history (
    id integer NOT NULL,
    candidate_id integer NOT NULL,
    from_stage character varying(20),
    to_stage character varying(20) NOT NULL,
    at timestamp with time zone DEFAULT now() NOT NULL,
    by text NOT NULL,
    note text,
    CONSTRAINT chk_mining_history_from_stage CHECK (((from_stage IS NULL) OR ((from_stage)::text = ANY ((ARRAY['INTAKE'::character varying, 'DRY_OK'::character varying, 'FROZEN'::character varying, 'SCREEN'::character varying, 'FORWARD'::character varying, 'VERDICT_PASSED'::character varying, 'PARKED'::character varying, 'RETIRED'::character varying])::text[])))),
    CONSTRAINT chk_mining_history_to_stage CHECK (((to_stage)::text = ANY ((ARRAY['INTAKE'::character varying, 'DRY_OK'::character varying, 'FROZEN'::character varying, 'SCREEN'::character varying, 'FORWARD'::character varying, 'VERDICT_PASSED'::character varying, 'PARKED'::character varying, 'RETIRED'::character varying])::text[])))
);


--
-- Name: mining_candidate_history_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mining_candidate_history_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: mining_candidate_history_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mining_candidate_history_id_seq OWNED BY public.mining_candidate_history.id;


--
-- Name: mining_candidates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mining_candidates (
    id integer NOT NULL,
    slug text NOT NULL,
    cohort text NOT NULL,
    prior_class character(1) NOT NULL,
    weight numeric NOT NULL,
    family text NOT NULL,
    hypothesis text NOT NULL,
    sign text NOT NULL,
    target text NOT NULL,
    frozen_exit jsonb,
    payoff_shape character varying(24) DEFAULT 'left'::character varying NOT NULL,
    sessions character varying(10) NOT NULL,
    roots text[] DEFAULT '{}'::text[] NOT NULL,
    mde_usd numeric NOT NULL,
    n_max_sessions integer NOT NULL,
    stage character varying(20) DEFAULT 'INTAKE'::character varying NOT NULL,
    freeze_hash text,
    look_id integer,
    claim_slug text,
    kill_rule text NOT NULL,
    next_step_tree jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT chk_mining_candidates_mde_usd CHECK ((mde_usd > (0)::numeric)),
    CONSTRAINT chk_mining_candidates_n_max CHECK ((n_max_sessions > 0)),
    CONSTRAINT chk_mining_candidates_payoff_shape CHECK (((payoff_shape)::text = ANY ((ARRAY['symmetric_or_right'::character varying, 'left'::character varying])::text[]))),
    CONSTRAINT chk_mining_candidates_prior_class CHECK ((prior_class = ANY (ARRAY['A'::bpchar, 'B'::bpchar, 'C'::bpchar]))),
    CONSTRAINT chk_mining_candidates_sessions CHECK (((sessions)::text = ANY ((ARRAY['RTH'::character varying, 'GLOBEX'::character varying, 'BOTH'::character varying])::text[]))),
    CONSTRAINT chk_mining_candidates_stage CHECK (((stage)::text = ANY ((ARRAY['INTAKE'::character varying, 'DRY_OK'::character varying, 'FROZEN'::character varying, 'SCREEN'::character varying, 'FORWARD'::character varying, 'VERDICT_PASSED'::character varying, 'PARKED'::character varying, 'RETIRED'::character varying])::text[]))),
    CONSTRAINT chk_mining_candidates_weight CHECK ((weight > (0)::numeric))
);


--
-- Name: mining_candidates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mining_candidates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: mining_candidates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mining_candidates_id_seq OWNED BY public.mining_candidates.id;


--
-- Name: ml_models; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ml_models (
    id integer NOT NULL,
    model_version text NOT NULL,
    trained_at timestamp without time zone DEFAULT now() NOT NULL,
    train_n integer NOT NULL,
    test_n integer NOT NULL,
    train_positive_rate numeric(5,4),
    test_positive_rate numeric(5,4),
    test_auc numeric(5,4),
    feature_list jsonb NOT NULL,
    test_metrics jsonb,
    model_path text NOT NULL,
    notes text,
    approval_threshold numeric(6,5),
    train_end_at timestamp without time zone,
    test_start_at timestamp without time zone,
    approval_threshold_rth numeric(6,5),
    approval_threshold_globex numeric(6,5),
    is_checkpoint boolean DEFAULT false NOT NULL
);


--
-- Name: ml_models_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ml_models_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ml_models_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ml_models_id_seq OWNED BY public.ml_models.id;


--
-- Name: ml_verdicts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ml_verdicts (
    id integer NOT NULL,
    active_setup_id integer NOT NULL,
    model_version text NOT NULL,
    scored_at timestamp without time zone DEFAULT now() NOT NULL,
    probability numeric(6,5) NOT NULL,
    verdict character varying(10) NOT NULL,
    day_rank_pct numeric(5,4),
    day_cohort_n integer,
    CONSTRAINT ml_verdicts_verdict_check CHECK (((verdict)::text = ANY ((ARRAY['TAKE'::character varying, 'VETO'::character varying])::text[])))
);


--
-- Name: ml_verdicts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ml_verdicts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ml_verdicts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ml_verdicts_id_seq OWNED BY public.ml_verdicts.id;


--
-- Name: monte_carlo_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monte_carlo_runs (
    id integer NOT NULL,
    run_date timestamp with time zone DEFAULT now(),
    name text,
    config jsonb NOT NULL,
    results jsonb NOT NULL,
    summary jsonb NOT NULL,
    notes text,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: monte_carlo_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.monte_carlo_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: monte_carlo_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.monte_carlo_runs_id_seq OWNED BY public.monte_carlo_runs.id;


--
-- Name: morning_briefs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.morning_briefs (
    id integer NOT NULL,
    brief_date date NOT NULL,
    brief_text text,
    structural_data jsonb,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: morning_briefs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.morning_briefs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: morning_briefs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.morning_briefs_id_seq OWNED BY public.morning_briefs.id;


--
-- Name: noise_band_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.noise_band_events (
    id integer NOT NULL,
    root character varying(8) NOT NULL,
    trade_date date NOT NULL,
    check_min smallint NOT NULL,
    at_time character varying(5) NOT NULL,
    state character varying(24) NOT NULL,
    status_why text,
    contract character varying(16),
    prior_contract character varying(16),
    gap_term boolean,
    price double precision,
    upper double precision,
    lower double precision,
    vwap double precision,
    open_px double precision,
    adr20 double precision,
    stop_dist double precision,
    bars integer,
    tick_age_s double precision,
    prior_position smallint,
    target_position smallint,
    transition character varying(12),
    seat_state character varying(8),
    seat_target smallint,
    seat_transition character varying(12),
    act_exit boolean,
    act_dir smallint,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    setup_id integer,
    exit_setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL
);


--
-- Name: noise_band_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.noise_band_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: noise_band_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.noise_band_events_id_seq OWNED BY public.noise_band_events.id;


--
-- Name: oob_orb_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oob_orb_events (
    id integer NOT NULL,
    root character varying(8) NOT NULL,
    trade_date date NOT NULL,
    contract character varying(16),
    pdh double precision,
    pdl double precision,
    rth_open double precision,
    is_oob boolean,
    orh double precision,
    orl double precision,
    or_range double precision,
    sl_usd double precision,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    state character varying(24) NOT NULL,
    action character varying(16) NOT NULL,
    dir smallint,
    px_ref double precision,
    stop_px double precision,
    target_px double precision,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    link_status character varying(24),
    setup_id integer,
    linked_at timestamp without time zone
);


--
-- Name: oob_orb_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oob_orb_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oob_orb_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oob_orb_events_id_seq OWNED BY public.oob_orb_events.id;


--
-- Name: open_half_hour_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.open_half_hour_events (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    state character varying(20) NOT NULL,
    action character varying(10) NOT NULL,
    dir smallint,
    pctl double precision,
    er double precision,
    is_outer boolean,
    adr20 double precision,
    barrier_pts double precision,
    px_ref double precision,
    stop_px double precision,
    target_px double precision,
    contract character varying(12),
    rule_sha character varying(16),
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: open_half_hour_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.open_half_hour_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: open_half_hour_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.open_half_hour_events_id_seq OWNED BY public.open_half_hour_events.id;


--
-- Name: open_half_hour_forward; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.open_half_hour_forward (
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    contract character varying(12),
    decision_ns bigint NOT NULL,
    entry_at timestamp with time zone NOT NULL,
    er double precision NOT NULL,
    mv double precision,
    fl double precision,
    pctl double precision NOT NULL,
    side smallint NOT NULL,
    is_event boolean NOT NULL,
    is_outer boolean NOT NULL,
    adr20 double precision NOT NULL,
    entry_price double precision NOT NULL,
    barrier_pts double precision NOT NULL,
    ride smallint NOT NULL,
    gross_pts double precision NOT NULL,
    e_high double precision,
    e_low double precision,
    e_close double precision,
    forward boolean NOT NULL,
    rule_sha character varying(16) NOT NULL,
    logged_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: open_half_hour_push; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.open_half_hour_push (
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    side smallint NOT NULL,
    adr20 double precision NOT NULL,
    move_pct_adr double precision NOT NULL,
    direction smallint NOT NULL,
    burst double precision,
    logged_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: optimal_stop_circuit_breaker_backup_20260804; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.optimal_stop_circuit_breaker_backup_20260804 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: optimal_stop_noise_floor_revert_backup_20260805; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.optimal_stop_noise_floor_revert_backup_20260805 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: optimal_stop_noise_floor_revert_backup_20260809; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.optimal_stop_noise_floor_revert_backup_20260809 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: optimal_stop_rebaseline_after_backup_20260809; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.optimal_stop_rebaseline_after_backup_20260809 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: optimal_stop_rebaseline_backup_20260809; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.optimal_stop_rebaseline_backup_20260809 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: order_placements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements (
    id integer NOT NULL,
    setup_id integer,
    purpose character varying(10) NOT NULL,
    client_order_id character varying(40) NOT NULL,
    symbol character varying(20) NOT NULL,
    exchange character varying(20) NOT NULL,
    side character varying(4) NOT NULL,
    order_type character varying(10) NOT NULL,
    quantity integer NOT NULL,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32) DEFAULT 'SUBMITTED'::character varying NOT NULL,
    filled_quantity integer DEFAULT 0 NOT NULL,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone DEFAULT now() NOT NULL,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone DEFAULT now(),
    server_order_id character varying(64),
    position_open boolean DEFAULT false NOT NULL,
    latest_transaction_time double precision,
    position_slot smallint,
    CONSTRAINT order_placements_purpose_check CHECK (((purpose)::text = ANY ((ARRAY['ENTRY'::character varying, 'EXIT'::character varying, 'STOP'::character varying, 'TARGET'::character varying])::text[]))),
    CONSTRAINT order_placements_side_check CHECK (((side)::text = ANY ((ARRAY['BUY'::character varying, 'SELL'::character varying])::text[])))
);


--
-- Name: order_placements_131237_tick_backup_20261006; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_131237_tick_backup_20261006 (
    id integer,
    setup_id integer,
    purpose character varying(10),
    client_order_id character varying(40),
    symbol character varying(20),
    exchange character varying(20),
    side character varying(4),
    order_type character varying(10),
    quantity integer,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32),
    filled_quantity integer,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone,
    server_order_id character varying(64),
    position_open boolean,
    latest_transaction_time double precision
);


--
-- Name: order_placements_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.order_placements_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: order_placements_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.order_placements_id_seq OWNED BY public.order_placements.id;


--
-- Name: order_placements_invariant_baseline; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_invariant_baseline (
    id integer NOT NULL,
    baseline_order_id integer NOT NULL,
    set_at timestamp without time zone DEFAULT now() NOT NULL,
    reason text NOT NULL
);


--
-- Name: order_placements_invariant_baseline_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.order_placements_invariant_baseline_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: order_placements_invariant_baseline_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.order_placements_invariant_baseline_id_seq OWNED BY public.order_placements_invariant_baseline.id;


--
-- Name: order_placements_missing_fill_repair_backup_20261006; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_missing_fill_repair_backup_20261006 (
    id integer,
    setup_id integer,
    purpose character varying(10),
    client_order_id character varying(40),
    symbol character varying(20),
    exchange character varying(20),
    side character varying(4),
    order_type character varying(10),
    quantity integer,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32),
    filled_quantity integer,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone,
    server_order_id character varying(64),
    position_open boolean,
    latest_transaction_time double precision
);


--
-- Name: order_placements_rawunit_repair_backup_20261006; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_rawunit_repair_backup_20261006 (
    id integer,
    setup_id integer,
    purpose character varying(10),
    client_order_id character varying(40),
    symbol character varying(20),
    exchange character varying(20),
    side character varying(4),
    order_type character varying(10),
    quantity integer,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32),
    filled_quantity integer,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone,
    server_order_id character varying(64),
    position_open boolean,
    latest_transaction_time double precision
);


--
-- Name: order_placements_stale_exit_backup_20261007; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_stale_exit_backup_20261007 (
    id integer,
    setup_id integer,
    purpose character varying(10),
    client_order_id character varying(40),
    symbol character varying(20),
    exchange character varying(20),
    side character varying(4),
    order_type character varying(10),
    quantity integer,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32),
    filled_quantity integer,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone,
    server_order_id character varying(64),
    position_open boolean,
    latest_transaction_time double precision
);


--
-- Name: order_placements_stale_gold_backup_20261216; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_stale_gold_backup_20261216 (
    id integer,
    setup_id integer,
    purpose character varying(10),
    client_order_id character varying(40),
    symbol character varying(20),
    exchange character varying(20),
    side character varying(4),
    order_type character varying(10),
    quantity integer,
    price1 numeric,
    price2 numeric,
    trade_account character varying(60),
    environment_service character varying(60),
    status character varying(32),
    filled_quantity integer,
    avg_fill_price numeric,
    reject_reason text,
    submitted_at timestamp without time zone,
    last_update_at timestamp without time zone,
    raw_last_order_update jsonb,
    created_at timestamp without time zone,
    server_order_id character varying(64),
    position_open boolean,
    latest_transaction_time double precision,
    position_slot smallint
);


--
-- Name: order_placements_trade_account_backup_20261019; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_trade_account_backup_20261019 (
    id integer,
    trade_account character varying(60),
    avg_fill_price numeric
);


--
-- Name: order_placements_updates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_placements_updates (
    id integer NOT NULL,
    client_order_id character varying(40) NOT NULL,
    raw_message jsonb NOT NULL,
    received_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: order_placements_updates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.order_placements_updates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: order_placements_updates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.order_placements_updates_id_seq OWNED BY public.order_placements_updates.id;


--
-- Name: overnight_checkpoint_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.overnight_checkpoint_stats (
    trade_date date NOT NULL,
    checkpoint_min integer NOT NULL,
    volume bigint NOT NULL,
    legs integer NOT NULL
);


--
-- Name: ovn_profit_lock_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ovn_profit_lock_events (
    id integer NOT NULL,
    setup_id integer NOT NULL,
    event_type character varying(40) NOT NULL,
    peak_fav_pts numeric,
    lock_stop_price numeric,
    prev_stop_price numeric,
    bar_ts timestamp without time zone,
    live_price numeric,
    reason text,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: ovn_profit_lock_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ovn_profit_lock_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ovn_profit_lock_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ovn_profit_lock_events_id_seq OWNED BY public.ovn_profit_lock_events.id;


--
-- Name: ovn_profit_lock_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ovn_profit_lock_state (
    setup_id integer NOT NULL,
    peak_fav_pts numeric DEFAULT 0 NOT NULL,
    triggered_at timestamp without time zone,
    lock_stop_price numeric,
    last_bar_ts timestamp without time zone,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: pattern_discoveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pattern_discoveries (
    id integer NOT NULL,
    pattern_key character varying(100) NOT NULL,
    dimension character varying(50) NOT NULL,
    win_rate double precision NOT NULL,
    sample_size integer NOT NULL,
    net_pnl_dollars double precision,
    first_seen date NOT NULL,
    last_updated date NOT NULL,
    status character varying(20) DEFAULT 'ACTIVE'::character varying,
    notified boolean DEFAULT false,
    context jsonb DEFAULT '{}'::jsonb,
    window_type character varying(20) DEFAULT 'ROLLING_90D'::character varying,
    win_rate_at_first_seen double precision,
    sample_size_at_first_seen integer,
    net_pnl_at_first_seen double precision,
    degraded_on date
);


--
-- Name: pattern_discoveries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.pattern_discoveries_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: pattern_discoveries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.pattern_discoveries_id_seq OWNED BY public.pattern_discoveries.id;


--
-- Name: pattern_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pattern_stats (
    id integer NOT NULL,
    calculated_date date NOT NULL,
    lookback_days integer NOT NULL,
    structural_state character varying(30) NOT NULL,
    total_sessions integer DEFAULT 0,
    avg_win_rate numeric,
    avg_pnl_per_session numeric,
    t1_hit_rate numeric,
    stop_rate numeric,
    total_pnl numeric,
    best_confluence_threshold integer,
    win_rate_above_threshold numeric,
    win_rate_below_threshold numeric,
    phase_change_reversal_rate numeric,
    phase_change_avg_magnitude numeric,
    phase_change_events integer DEFAULT 0,
    win_rate_prior_window numeric,
    win_rate_trend character varying(12),
    degrading_alert boolean DEFAULT false,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: pattern_stats_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.pattern_stats_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: pattern_stats_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.pattern_stats_id_seq OWNED BY public.pattern_stats.id;


--
-- Name: pattern_stats_session_pnl_fix_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pattern_stats_session_pnl_fix_backup_20260719 (
    id integer,
    calculated_date date,
    lookback_days integer,
    structural_state character varying(30),
    total_sessions integer,
    avg_win_rate numeric,
    avg_pnl_per_session numeric,
    t1_hit_rate numeric,
    stop_rate numeric,
    total_pnl numeric,
    best_confluence_threshold integer,
    win_rate_above_threshold numeric,
    win_rate_below_threshold numeric,
    phase_change_reversal_rate numeric,
    phase_change_avg_magnitude numeric,
    phase_change_events integer,
    win_rate_prior_window numeric,
    win_rate_trend character varying(12),
    degrading_alert boolean,
    created_at timestamp without time zone
);


--
-- Name: payrolls_am_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.payrolls_am_events (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    contract character varying(16),
    p0 double precision,
    p5 double precision,
    reaction double precision,
    live_price double precision,
    price_age_s double precision,
    adr20_full double precision,
    adr20_cash double precision,
    adr20_book double precision,
    n_adr_sessions integer,
    adr_source character varying(32),
    side character varying(10) NOT NULL,
    reason character varying(24),
    stop_points double precision,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: payrolls_am_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.payrolls_am_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: payrolls_am_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.payrolls_am_events_id_seq OWNED BY public.payrolls_am_events.id;


--
-- Name: perf_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.perf_snapshots (
    id bigint NOT NULL,
    captured_at timestamp with time zone DEFAULT now() NOT NULL,
    kind character varying(10) NOT NULL,
    deploy_sha character varying(40),
    boot_id character varying(30),
    session character varying(8),
    interval_s integer,
    db_time_pct numeric,
    query_calls integer,
    detect_calls integer,
    detect_avg_ms numeric,
    detect_max_ms numeric,
    loop_p99_ms numeric,
    poll_outages integer,
    entry_delay_p50_s numeric,
    entry_delay_p90_s numeric,
    metrics jsonb,
    regression jsonb,
    rss_mb numeric,
    heap_used_mb numeric,
    pool_waiting integer,
    CONSTRAINT perf_snapshots_kind_check CHECK (((kind)::text = ANY ((ARRAY['SNAPSHOT'::character varying, 'DEPLOY'::character varying, 'INCIDENT'::character varying, 'VERDICT'::character varying, 'EXPECT'::character varying])::text[])))
);


--
-- Name: perf_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.perf_snapshots_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: perf_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.perf_snapshots_id_seq OWNED BY public.perf_snapshots.id;


--
-- Name: performance_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit (
    id integer NOT NULL,
    run_date date DEFAULT CURRENT_DATE NOT NULL,
    window_days integer NOT NULL,
    signal_type character varying(30) NOT NULL,
    signal_name character varying(60) NOT NULL,
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: performance_audit_corr_monitor_backup_20261019; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit_corr_monitor_backup_20261019 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone,
    rn bigint
);


--
-- Name: performance_audit_flush_setup_status_collision_backup_20260914; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit_flush_setup_status_collision_backup_20260914 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: performance_audit_garch_rundate_backup_20260908; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit_garch_rundate_backup_20260908 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: performance_audit_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.performance_audit_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: performance_audit_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.performance_audit_id_seq OWNED BY public.performance_audit.id;


--
-- Name: performance_audit_latest; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.performance_audit_latest AS
 SELECT DISTINCT ON (signal_type, signal_name) id,
    run_date,
    window_days,
    signal_type,
    signal_name,
    sample_size,
    win_rate,
    ev_per_trade,
    total_pnl,
    avg_mfe,
    p50_mfe,
    p75_mfe,
    avg_mae,
    p50_mae,
    p75_mae,
    p90_mae,
    avg_duration_min,
    current_stop,
    current_target,
    optimal_stop,
    optimal_target,
    optimal_ev,
    stop_blowthrough_pct,
    t1_overshoot_avg,
    mfe_range_pct,
    mae_range_pct,
    recommendation,
    notes,
    created_at
   FROM public.performance_audit
  ORDER BY signal_type, signal_name, run_date DESC, id DESC;


--
-- Name: performance_audit_optimal_stop_commission_fix_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit_optimal_stop_commission_fix_backup_20260719 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(20),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: performance_audit_or_rename_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_audit_or_rename_backup_20260812 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: phase_change_alerts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.phase_change_alerts (
    id integer NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    alert_time timestamp without time zone DEFAULT now() NOT NULL,
    price_at_alert numeric,
    structural_level numeric,
    level_type character varying(30),
    distance_to_level numeric,
    near_structural_level boolean DEFAULT false,
    volume_declining boolean DEFAULT false,
    delta_diverging boolean DEFAULT false,
    range_compressing boolean DEFAULT false,
    profile_stopped boolean DEFAULT false,
    conditions_met integer DEFAULT 0,
    volume_source character varying(15) DEFAULT 'AUTO'::character varying,
    delta_source character varying(15) DEFAULT 'AUTO'::character varying,
    range_source character varying(15) DEFAULT 'AUTO'::character varying,
    profile_source character varying(15) DEFAULT 'AUTO'::character varying,
    volume_declining_override boolean,
    delta_diverging_override boolean,
    range_compressing_override boolean,
    profile_stopped_override boolean,
    prior_phase_direction character varying(20),
    bars_in_current_move integer,
    alert_acknowledged boolean DEFAULT false,
    acknowledged_at timestamp without time zone,
    outcome_15min numeric,
    outcome_30min numeric,
    outcome_60min numeric,
    did_reverse boolean,
    reversal_magnitude numeric,
    notes text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: phase_change_alerts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.phase_change_alerts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: phase_change_alerts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.phase_change_alerts_id_seq OWNED BY public.phase_change_alerts.id;


--
-- Name: phase_change_backtest_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.phase_change_backtest_results (
    id integer NOT NULL,
    run_date timestamp without time zone DEFAULT now(),
    proximity_points integer DEFAULT 20,
    min_conditions integer DEFAULT 3,
    volume_lookback_bars integer DEFAULT 3,
    delta_lookback_bars integer DEFAULT 5,
    range_lookback_bars integer DEFAULT 3,
    profile_lookback_bars integer DEFAULT 10,
    forward_window_minutes integer DEFAULT 30,
    reversal_threshold_points integer DEFAULT 15,
    sessions_analyzed integer,
    total_bars_scanned integer,
    date_range_start date,
    date_range_end date,
    total_events integer,
    events_3_conditions integer,
    events_4_conditions integer,
    events_5_conditions integer,
    reversal_rate_3 numeric,
    reversal_rate_4 numeric,
    reversal_rate_5 numeric,
    avg_reversal_magnitude_3 numeric,
    avg_reversal_magnitude_4 numeric,
    avg_reversal_magnitude_5 numeric,
    best_level character varying(30),
    best_level_reversal_rate numeric,
    best_level_avg_magnitude numeric,
    best_level_event_count integer,
    results_by_level jsonb,
    results_by_combo jsonb,
    run_duration_seconds integer
);


--
-- Name: phase_change_backtest_results_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.phase_change_backtest_results_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: phase_change_backtest_results_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.phase_change_backtest_results_id_seq OWNED BY public.phase_change_backtest_results.id;


--
-- Name: playbook_conversations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.playbook_conversations (
    id integer NOT NULL,
    session_date date NOT NULL,
    triggered_at timestamp with time zone DEFAULT now() NOT NULL,
    intent character varying(10) NOT NULL,
    market_snapshot jsonb NOT NULL,
    user_prompt text NOT NULL,
    ai_response text NOT NULL,
    input_tokens integer,
    output_tokens integer,
    cost_usd numeric(8,5),
    model character varying(60),
    CONSTRAINT playbook_conversations_intent_check CHECK (((intent)::text = ANY ((ARRAY['LONG'::character varying, 'SHORT'::character varying, 'UNSURE'::character varying])::text[])))
);


--
-- Name: playbook_conversations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.playbook_conversations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: playbook_conversations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.playbook_conversations_id_seq OWNED BY public.playbook_conversations.id;


--
-- Name: post_loss_cooldowns; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.post_loss_cooldowns (
    id integer NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    end_time timestamp with time zone NOT NULL,
    dismissed_at timestamp with time zone
);


--
-- Name: post_loss_cooldowns_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.post_loss_cooldowns_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: post_loss_cooldowns_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.post_loss_cooldowns_id_seq OWNED BY public.post_loss_cooldowns.id;


--
-- Name: premarket_walkthroughs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.premarket_walkthroughs (
    id integer NOT NULL,
    trade_date date NOT NULL,
    regime text,
    overnight_read text,
    open_notes text,
    signals_notes text,
    layer1_lean text,
    layer2_lean text,
    layer3_lean text,
    layer4_lean text,
    committed_plan text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: premarket_walkthroughs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.premarket_walkthroughs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: premarket_walkthroughs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.premarket_walkthroughs_id_seq OWNED BY public.premarket_walkthroughs.id;


--
-- Name: price_bar_ingests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bar_ingests (
    id integer NOT NULL,
    filename text NOT NULL,
    contract text NOT NULL,
    symbol text NOT NULL,
    bars_inserted integer DEFAULT 0 NOT NULL,
    date_from date,
    date_to date,
    ingested_at timestamp without time zone DEFAULT now() NOT NULL,
    file_size bigint
);


--
-- Name: price_bar_ingests_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.price_bar_ingests_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: price_bar_ingests_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.price_bar_ingests_id_seq OWNED BY public.price_bar_ingests.id;


--
-- Name: price_bars; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars (
    id bigint NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
)
PARTITION BY RANGE (ts);


--
-- Name: price_bars_new_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.price_bars_new_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: price_bars_new_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.price_bars_new_id_seq OWNED BY public.price_bars.id;


--
-- Name: price_bars_2022_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2022_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_01; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_01 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_02; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_02 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_03; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_03 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_04; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_04 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_05; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_05 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_06; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_06 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_07; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_07 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_08; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_08 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_09; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_09 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_10; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_10 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_11; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_11 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2023_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2023_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_01; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_01 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_02; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_02 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_03; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_03 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_04; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_04 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_05; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_05 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_06; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_06 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_07; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_07 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_08; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_08 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_09; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_09 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_10; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_10 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_11; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_11 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2024_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2024_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_01; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_01 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_02; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_02 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_03; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_03 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_04; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_04 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_05; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_05 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_06; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_06 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_07; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_07 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_08; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_08 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_09; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_09 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_10; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_10 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_11; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_11 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2025_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2025_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_01; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_01 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_02; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_02 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_03; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_03 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_04; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_04 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_05; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_05 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_06; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_06 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_07; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_07 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_08; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_08 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_09; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_09 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_10; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_10 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_11; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_11 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2026_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2026_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_01; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_01 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_02; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_02 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_03; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_03 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_04; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_04 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_05; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_05 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_06; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_06 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_07; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_07 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_08; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_08 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_09; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_09 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_10; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_10 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_11; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_11 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_2027_12; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_2027_12 (
    id bigint DEFAULT nextval('public.price_bars_new_id_seq'::regclass) NOT NULL,
    symbol text NOT NULL,
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_contract_calendar; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_contract_calendar (
    symbol text NOT NULL,
    trade_date date NOT NULL,
    contract text NOT NULL,
    bar_count integer DEFAULT 0 NOT NULL,
    day_volume bigint
);


--
-- Name: price_bars_dedup_hist; Type: MATERIALIZED VIEW; Schema: public; Owner: -
--

CREATE MATERIALIZED VIEW public.price_bars_dedup_hist AS
 SELECT (array_agg(pb.id ORDER BY pb.ts))[1] AS id,
    pb.symbol,
    pb.contract,
    date_trunc('minute'::text, pb.ts) AS ts,
    ((array_agg(pb.open ORDER BY pb.ts))[1])::numeric(12,4) AS open,
    (max(pb.high))::numeric(12,4) AS high,
    (min(pb.low))::numeric(12,4) AS low,
    ((array_agg(pb.close ORDER BY pb.ts DESC))[1])::numeric(12,4) AS close,
    (sum(pb.volume))::integer AS volume,
    (sum(pb.num_trades))::integer AS num_trades,
    (sum(pb.bid_volume))::integer AS bid_volume,
    (sum(pb.ask_volume))::integer AS ask_volume
   FROM (public.price_bars pb
     JOIN public.price_bars_contract_calendar cc ON (((cc.symbol = pb.symbol) AND (cc.trade_date = (pb.ts)::date) AND (cc.contract = pb.contract))))
  WHERE ((pb.ts)::date < CURRENT_DATE)
  GROUP BY pb.symbol, pb.contract, (date_trunc('minute'::text, pb.ts))
  WITH NO DATA;


--
-- Name: price_bars_dedup_hist_v2; Type: MATERIALIZED VIEW; Schema: public; Owner: -
--

CREATE MATERIALIZED VIEW public.price_bars_dedup_hist_v2 AS
 WITH day_rank AS (
         SELECT price_bars.symbol,
            (price_bars.ts)::date AS d,
            price_bars.contract,
            row_number() OVER (PARTITION BY price_bars.symbol, ((price_bars.ts)::date) ORDER BY (sum(price_bars.volume)) DESC, (count(*)) DESC, price_bars.contract DESC) AS rn
           FROM public.price_bars
          WHERE ((price_bars.ts)::date < CURRENT_DATE)
          GROUP BY price_bars.symbol, ((price_bars.ts)::date), price_bars.contract
        ), agg AS (
         SELECT pb.symbol,
            pb.contract,
            date_trunc('minute'::text, pb.ts) AS ts,
            ((array_agg(pb.open ORDER BY pb.ts))[1])::numeric(12,4) AS open,
            (max(pb.high))::numeric(12,4) AS high,
            (min(pb.low))::numeric(12,4) AS low,
            ((array_agg(pb.close ORDER BY pb.ts DESC))[1])::numeric(12,4) AS close,
            (sum(pb.volume))::integer AS volume,
            (sum(pb.num_trades))::integer AS num_trades,
            (sum(pb.bid_volume))::integer AS bid_volume,
            (sum(pb.ask_volume))::integer AS ask_volume,
            (array_agg(pb.id ORDER BY pb.ts))[1] AS id
           FROM public.price_bars pb
          WHERE ((pb.ts)::date < CURRENT_DATE)
          GROUP BY pb.symbol, pb.contract, (date_trunc('minute'::text, pb.ts))
        )
 SELECT DISTINCT ON (a.symbol, a.ts) a.id,
    a.symbol,
    a.contract,
    a.ts,
    a.open,
    a.high,
    a.low,
    a.close,
    a.volume,
    a.num_trades,
    a.bid_volume,
    a.ask_volume
   FROM ((agg a
     LEFT JOIN public.price_bars_contract_calendar cc ON (((cc.symbol = a.symbol) AND (cc.trade_date = (a.ts)::date))))
     LEFT JOIN day_rank dr ON (((dr.symbol = a.symbol) AND (dr.d = (a.ts)::date) AND (dr.contract = a.contract))))
  ORDER BY a.symbol, a.ts, (a.contract = cc.contract) DESC NULLS LAST, COALESCE(dr.rn, (2147483647)::bigint), a.contract DESC
  WITH NO DATA;


--
-- Name: price_bars_es; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_es (
    contract text NOT NULL,
    ts timestamp without time zone NOT NULL,
    open numeric(12,4) NOT NULL,
    high numeric(12,4) NOT NULL,
    low numeric(12,4) NOT NULL,
    close numeric(12,4) NOT NULL,
    volume integer DEFAULT 0 NOT NULL,
    num_trades integer DEFAULT 0 NOT NULL,
    bid_volume integer DEFAULT 0 NOT NULL,
    ask_volume integer DEFAULT 0 NOT NULL
);


--
-- Name: price_bars_es_front; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.price_bars_es_front AS
 SELECT c.trade_date,
    b.contract,
    b.ts,
    b.open,
    b.high,
    b.low,
    b.close,
    b.volume,
    b.num_trades,
    b.bid_volume,
    b.ask_volume
   FROM (public.price_bars_es b
     JOIN public.es_front_calendar c ON (((c.trade_date = ((b.ts + '06:00:00'::interval))::date) AND (c.contract = b.contract))));


--
-- Name: price_bars_nq_history_rebuild_backup_20261019; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_nq_history_rebuild_backup_20261019 (
    id bigint,
    symbol text,
    contract text,
    ts timestamp without time zone,
    open numeric(12,4),
    high numeric(12,4),
    low numeric(12,4),
    close numeric(12,4),
    volume integer,
    num_trades integer,
    bid_volume integer,
    ask_volume integer
);


--
-- Name: price_bars_nq_rawfix_backup_20261110; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_nq_rawfix_backup_20261110 (
    id bigint,
    symbol text,
    contract text,
    ts timestamp without time zone,
    open numeric(12,4),
    high numeric(12,4),
    low numeric(12,4),
    close numeric(12,4),
    volume integer,
    num_trades integer,
    bid_volume integer,
    ask_volume integer,
    fix_action text
);


--
-- Name: price_bars_nqh26_sep_nov2025_backup_20261005; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_bars_nqh26_sep_nov2025_backup_20261005 (
    id bigint,
    symbol text,
    contract text,
    ts timestamp without time zone,
    open numeric(12,4),
    high numeric(12,4),
    low numeric(12,4),
    close numeric(12,4),
    volume integer,
    num_trades integer,
    bid_volume integer,
    ask_volume integer
);


--
-- Name: price_bars_primary; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.price_bars_primary AS
 SELECT price_bars_dedup_hist.id,
    price_bars_dedup_hist.symbol,
    price_bars_dedup_hist.contract,
    price_bars_dedup_hist.ts,
    price_bars_dedup_hist.open,
    price_bars_dedup_hist.high,
    price_bars_dedup_hist.low,
    price_bars_dedup_hist.close,
    price_bars_dedup_hist.volume,
    price_bars_dedup_hist.num_trades,
    price_bars_dedup_hist.bid_volume,
    price_bars_dedup_hist.ask_volume
   FROM public.price_bars_dedup_hist
UNION ALL
 SELECT (array_agg(pb.id ORDER BY pb.ts))[1] AS id,
    pb.symbol,
    pb.contract,
    date_trunc('minute'::text, pb.ts) AS ts,
    ((array_agg(pb.open ORDER BY pb.ts))[1])::numeric(12,4) AS open,
    (max(pb.high))::numeric(12,4) AS high,
    (min(pb.low))::numeric(12,4) AS low,
    ((array_agg(pb.close ORDER BY pb.ts DESC))[1])::numeric(12,4) AS close,
    (sum(pb.volume))::integer AS volume,
    (sum(pb.num_trades))::integer AS num_trades,
    (sum(pb.bid_volume))::integer AS bid_volume,
    (sum(pb.ask_volume))::integer AS ask_volume
   FROM (public.price_bars pb
     JOIN public.price_bars_contract_calendar cc ON (((cc.symbol = pb.symbol) AND (cc.trade_date = (pb.ts)::date) AND (cc.contract = pb.contract))))
  WHERE (pb.ts > ( SELECT COALESCE(max(price_bars_dedup_hist.ts), '1970-01-01 00:00:00'::timestamp without time zone) AS "coalesce"
           FROM public.price_bars_dedup_hist))
  GROUP BY pb.symbol, pb.contract, (date_trunc('minute'::text, pb.ts));


--
-- Name: price_bars_primary_orig_backup; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.price_bars_primary_orig_backup AS
 SELECT (array_agg(pb.id ORDER BY pb.ts))[1] AS id,
    pb.symbol,
    pb.contract,
    date_trunc('minute'::text, pb.ts) AS ts,
    ((array_agg(pb.open ORDER BY pb.ts))[1])::numeric(12,4) AS open,
    (max(pb.high))::numeric(12,4) AS high,
    (min(pb.low))::numeric(12,4) AS low,
    ((array_agg(pb.close ORDER BY pb.ts DESC))[1])::numeric(12,4) AS close,
    (sum(pb.volume))::integer AS volume,
    (sum(pb.num_trades))::integer AS num_trades,
    (sum(pb.bid_volume))::integer AS bid_volume,
    (sum(pb.ask_volume))::integer AS ask_volume
   FROM (public.price_bars pb
     JOIN public.price_bars_contract_calendar cc ON (((cc.symbol = pb.symbol) AND (cc.trade_date = (pb.ts)::date) AND (cc.contract = pb.contract))))
  GROUP BY pb.symbol, pb.contract, (date_trunc('minute'::text, pb.ts));


--
-- Name: process_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.process_log (
    id integer NOT NULL,
    process_name character varying(50) NOT NULL,
    scheduled_time character varying(50),
    started_at timestamp without time zone,
    completed_at timestamp without time zone,
    status character varying(20),
    records_affected integer DEFAULT 0,
    error_message text,
    metadata jsonb,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: process_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.process_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: process_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.process_log_id_seq OWNED BY public.process_log.id;


--
-- Name: profit_lock_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.profit_lock_config (
    id integer DEFAULT 1 NOT NULL,
    lock_threshold numeric DEFAULT 400,
    giveback_pct numeric DEFAULT 0.40,
    floor_after_arm numeric DEFAULT 120,
    upanddone_threshold numeric DEFAULT 400,
    enabled boolean DEFAULT true,
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: profit_lock_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.profit_lock_events (
    id integer NOT NULL,
    event_date date NOT NULL,
    event_type text NOT NULL,
    event_at timestamp with time zone DEFAULT now(),
    peak_pnl numeric,
    current_pnl numeric,
    threshold numeric,
    user_choice text,
    kept_trading boolean,
    final_pnl numeric,
    notes text
);


--
-- Name: profit_lock_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.profit_lock_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: profit_lock_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.profit_lock_events_id_seq OWNED BY public.profit_lock_events.id;


--
-- Name: quiet_wakeup_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quiet_wakeup_days (
    trade_date date NOT NULL,
    state character varying(24) NOT NULL,
    history_last date,
    contract character varying(10),
    minutes_evaluated integer DEFAULT 0 NOT NULL,
    events integer DEFAULT 0 NOT NULL,
    last_eval timestamp without time zone,
    last_error text,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: quiet_wakeup_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quiet_wakeup_events (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    part character varying(4) NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    dir smallint NOT NULL,
    contract character varying(10),
    px_t numeric(10,2) NOT NULL,
    z15 double precision,
    eff double precision,
    sigma double precision,
    q double precision,
    origin character varying(6) NOT NULL,
    pin_drop boolean,
    adr20 numeric(9,2),
    stop_px numeric(10,2),
    target_px numeric(10,2),
    expires_at timestamp without time zone,
    decision_hash character varying(16) NOT NULL,
    detected_at timestamp without time zone NOT NULL,
    late_sec numeric(9,1),
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone,
    ride_a smallint,
    usd numeric(9,2),
    outcome_at timestamp without time zone
);


--
-- Name: quiet_wakeup_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.quiet_wakeup_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: quiet_wakeup_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.quiet_wakeup_events_id_seq OWNED BY public.quiet_wakeup_events.id;


--
-- Name: real_setups; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.real_setups AS
 SELECT id,
    trade_date,
    setup_type,
    fired_at,
    expires_at,
    resolved_at,
    status,
    resolution,
    entry_zone_low,
    entry_zone_high,
    stop_level,
    t1_level,
    t1_label,
    structural_level_touched,
    structural_level_type,
    price_at_detection,
    price_at_resolution,
    historical_win_rate,
    historical_sessions,
    historical_avg_pnl,
    historical_t1_hit_rate,
    historical_source,
    nl30_at_detection,
    structural_state_at_detection,
    confluence_score_at_detection,
    actual_outcome,
    actual_pnl,
    created_at,
    updated_at,
    invalidation_timing,
    resolution_method,
    overnight_bias,
    mae_points,
    mfe_points,
    bars_to_resolution,
    resolution_bar_time,
    replay_resolution,
    size_multiplier,
    suppression_reason,
    touch_quality,
    touch_quality_vol_z,
    origin_status,
    is_rth,
    runner_trail_width,
    breakeven_armed_at,
    runner_peak_price,
    runner_trail_price,
    confluence_levels_at_detection,
    exhaustion_signal_at_detection,
    bar6_checkpoint,
    bar6_exit_recommended,
    extend_target_level,
    extend_decision,
    delta_confirmation_state,
    cluster_attributed_setups,
    hivol_lopace_at_detection,
    regime_pos_10d,
    regime_label_10d,
    regime_pos_20d,
    regime_label_20d,
    regime_pos_30d,
    regime_label_30d,
    regime_pos_45d,
    regime_label_45d,
    regime_pos_60d,
    regime_label_60d,
    regime_pos_90d,
    regime_label_90d,
    regime_pos_180d,
    regime_label_180d,
    va_width_pctile_60d,
    va_overlap_streak,
    ib_range_pctile_60d,
    selected_over,
    day_type_at_fire,
    vol_bucket_at_fire,
    session,
    minutes_from_open,
    bet_class,
    wider_target_mult,
    ib_window_stale_basis,
    size_factors_at_detection,
    vol_building_signal,
    or_range_at_detection,
    rvol_20d_at_detection,
    slow_deep_exit_speed,
    slow_deep_exit_recommended,
    post_entry_exit_signals,
    step_trail_shadow,
    pitch_catch_shadow,
    direction_gate_shadow,
    momentum_against_fade_shadow,
    cluster_touch_id,
    is_cluster_primary,
    stale_entry_price_basis,
    breakeven_stop_shadow,
    entry_orderflow_shadow,
    ml_extended_label,
    ml_pd_features,
    ml_intraday_features,
    ml_extended_label_5x,
    ml_extended_label_10x,
    breakeven_stop_eligible,
    breakeven_stop_live,
    t1_floor_runner_shadow,
    late_fill_past_expiry_basis,
    touch_orderflow_pressure_shadow,
    bad_bars_basis,
    pnl_source,
    broker_pnl,
    rotation_65pt_gate_shadow,
    stale_levels_basis
   FROM public.active_setups
  WHERE (((origin_status)::text = ANY ((ARRAY['ACTIVE'::character varying, 'SHADOW'::character varying])::text[])) AND ((resolution_method IS NULL) OR (((resolution_method)::text <> 'RECOVERY_MTM'::text) AND (((resolution_method)::text <> 'MARK_TO_MARKET'::text) OR ((expires_at IS NOT NULL) AND (resolved_at <= (expires_at + '00:05:00'::interval)))))) AND (ib_window_stale_basis IS NOT TRUE) AND (stale_entry_price_basis IS NOT TRUE) AND (late_fill_past_expiry_basis IS NOT TRUE) AND (bad_bars_basis IS NOT TRUE) AND (stale_levels_basis IS NOT TRUE));


--
-- Name: real_primary_setups; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.real_primary_setups AS
 SELECT id,
    trade_date,
    setup_type,
    fired_at,
    expires_at,
    resolved_at,
    status,
    resolution,
    entry_zone_low,
    entry_zone_high,
    stop_level,
    t1_level,
    t1_label,
    structural_level_touched,
    structural_level_type,
    price_at_detection,
    price_at_resolution,
    historical_win_rate,
    historical_sessions,
    historical_avg_pnl,
    historical_t1_hit_rate,
    historical_source,
    nl30_at_detection,
    structural_state_at_detection,
    confluence_score_at_detection,
    actual_outcome,
    actual_pnl,
    created_at,
    updated_at,
    invalidation_timing,
    resolution_method,
    overnight_bias,
    mae_points,
    mfe_points,
    bars_to_resolution,
    resolution_bar_time,
    replay_resolution,
    size_multiplier,
    suppression_reason,
    touch_quality,
    touch_quality_vol_z,
    origin_status,
    is_rth,
    runner_trail_width,
    breakeven_armed_at,
    runner_peak_price,
    runner_trail_price,
    confluence_levels_at_detection,
    exhaustion_signal_at_detection,
    bar6_checkpoint,
    bar6_exit_recommended,
    extend_target_level,
    extend_decision,
    delta_confirmation_state,
    cluster_attributed_setups,
    hivol_lopace_at_detection,
    regime_pos_10d,
    regime_label_10d,
    regime_pos_20d,
    regime_label_20d,
    regime_pos_30d,
    regime_label_30d,
    regime_pos_45d,
    regime_label_45d,
    regime_pos_60d,
    regime_label_60d,
    regime_pos_90d,
    regime_label_90d,
    regime_pos_180d,
    regime_label_180d,
    va_width_pctile_60d,
    va_overlap_streak,
    ib_range_pctile_60d,
    selected_over,
    day_type_at_fire,
    vol_bucket_at_fire,
    session,
    minutes_from_open,
    bet_class,
    wider_target_mult,
    ib_window_stale_basis,
    size_factors_at_detection,
    vol_building_signal,
    or_range_at_detection,
    rvol_20d_at_detection,
    slow_deep_exit_speed,
    slow_deep_exit_recommended,
    post_entry_exit_signals,
    step_trail_shadow,
    pitch_catch_shadow,
    direction_gate_shadow,
    momentum_against_fade_shadow,
    cluster_touch_id,
    is_cluster_primary,
    stale_entry_price_basis,
    breakeven_stop_shadow,
    entry_orderflow_shadow,
    ml_extended_label,
    ml_pd_features,
    ml_intraday_features,
    ml_extended_label_5x,
    ml_extended_label_10x,
    breakeven_stop_eligible,
    breakeven_stop_live,
    t1_floor_runner_shadow,
    late_fill_past_expiry_basis,
    touch_orderflow_pressure_shadow,
    bad_bars_basis,
    pnl_source,
    broker_pnl,
    rotation_65pt_gate_shadow,
    stale_levels_basis
   FROM public.real_setups
  WHERE (is_cluster_primary IS TRUE);


--
-- Name: regime_outlook; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.regime_outlook (
    trade_date date NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    model_version text NOT NULL,
    features jsonb NOT NULL,
    pred_log double precision NOT NULL,
    atr20_pts double precision NOT NULL,
    expected_range_pts double precision NOT NULL,
    ratio_to_atr20 double precision NOT NULL,
    bucket text NOT NULL,
    cutoffs jsonb NOT NULL,
    realized_range_pts double precision,
    realized_ratio double precision,
    realized_bucket text,
    CONSTRAINT regime_outlook_bucket_check CHECK ((bucket = ANY (ARRAY['QUIET'::text, 'NORMAL'::text, 'BUSY'::text])))
);


--
-- Name: research_looks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.research_looks (
    id integer NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    family text NOT NULL,
    data_window text NOT NULL,
    window_kind character varying(10) NOT NULL,
    tests integer DEFAULT 1 NOT NULL,
    label text NOT NULL,
    script text,
    prereg text,
    claim_slug text,
    outcome text,
    ref text,
    notes jsonb,
    CONSTRAINT research_looks_tests_check CHECK ((tests >= 0)),
    CONSTRAINT research_looks_window_kind_check CHECK (((window_kind)::text = ANY ((ARRAY['EXPLORE'::character varying, 'SEALED'::character varying, 'FORWARD'::character varying])::text[])))
);


--
-- Name: research_looks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.research_looks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: research_looks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.research_looks_id_seq OWNED BY public.research_looks.id;


--
-- Name: retail_eve_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.retail_eve_events (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    report_date date,
    contract character varying(16),
    p_ref double precision,
    live_price double precision,
    price_age_s double precision,
    adr20_full double precision,
    adr20_cash double precision,
    adr20_book double precision,
    n_adr_sessions integer,
    adr_source character varying(32),
    side character varying(10) NOT NULL,
    reason character varying(24),
    stop_points double precision,
    fired_at timestamp without time zone,
    expires_at timestamp without time zone,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: retail_eve_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.retail_eve_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: retail_eve_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.retail_eve_events_id_seq OWNED BY public.retail_eve_events.id;


--
-- Name: risk_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.risk_settings (
    id integer NOT NULL,
    account_size numeric DEFAULT 50000,
    risk_pct_per_trade numeric DEFAULT 2.0,
    instrument character varying DEFAULT 'MNQ'::character varying,
    lookback_days integer DEFAULT 60,
    daily_loss_limit_pct numeric DEFAULT 2.0,
    updated_at timestamp without time zone DEFAULT now(),
    acd_or_minutes integer DEFAULT 5,
    acd_a_multiplier numeric DEFAULT 0.25,
    acd_sustain_minutes integer DEFAULT 5,
    acd_best_params_period character varying(20) DEFAULT 'last-30d'::character varying,
    acd_best_params_ev numeric
);


--
-- Name: risk_settings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.risk_settings_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: risk_settings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.risk_settings_id_seq OWNED BY public.risk_settings.id;


--
-- Name: rotation_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rotation_events (
    id bigint NOT NULL,
    symbol text DEFAULT 'NQ'::text NOT NULL,
    session text NOT NULL,
    trade_date date NOT NULL,
    leg_no integer NOT NULL,
    pivot_type text NOT NULL,
    pivot_ts timestamp without time zone NOT NULL,
    confirm_ts timestamp without time zone NOT NULL,
    pivot_price numeric NOT NULL,
    confirm_price numeric NOT NULL,
    minutes_to_confirm integer,
    atr20 numeric,
    tod_min integer,
    dow integer,
    roll_gap_day boolean DEFAULT false NOT NULL,
    prior_leg_pts numeric,
    prior_leg_minutes integer,
    vol_win_sum numeric,
    vol_z numeric,
    flow12 numeric,
    prior_leg_flow numeric,
    vwap_dist_atr numeric,
    stack_n integer,
    stack_long integer,
    near_levels jsonb,
    out_ret_15 numeric,
    out_ret_30 numeric,
    out_ret_60 numeric,
    out_ret_120 numeric,
    out_ret_240 numeric,
    out_mfe_240 numeric,
    out_mae_240 numeric,
    out_full_240 boolean,
    out_leg_pts numeric,
    out_leg_minutes integer,
    out_leg_complete boolean,
    built_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT rotation_events_pivot_type_check CHECK ((pivot_type = ANY (ARRAY['HIGH'::text, 'LOW'::text]))),
    CONSTRAINT rotation_events_session_check CHECK ((session = ANY (ARRAY['RTH'::text, 'GLOBEX'::text])))
);


--
-- Name: rotation_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.rotation_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: rotation_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.rotation_events_id_seq OWNED BY public.rotation_events.id;


--
-- Name: rule_overrides_backup_20260716; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rule_overrides_backup_20260716 (
    id integer,
    override_date date,
    override_time timestamp without time zone,
    rule_violated character varying(50),
    confluence_score integer,
    session_outcome numeric,
    created_at timestamp without time zone
);


--
-- Name: session_analysis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_analysis (
    id integer NOT NULL,
    trade_date date NOT NULL,
    session_type character varying(30),
    open_type character varying(30),
    close_type character varying(30),
    open_price double precision,
    close_price double precision,
    session_high double precision,
    session_low double precision,
    range_pt double precision,
    atr_ratio double precision,
    gap_pt double precision,
    gap_filled boolean,
    close_vs_open double precision,
    close_pct_of_range integer,
    vwap double precision,
    close_vs_vwap double precision,
    poc double precision,
    close_vs_poc double precision,
    rotations_65pt integer,
    compressions integer DEFAULT 0,
    volume_climaxes integer DEFAULT 0,
    failed_breakouts integer DEFAULT 0,
    stop_sweeps integer DEFAULT 0,
    vwap_crosses integer DEFAULT 0,
    patterns jsonb DEFAULT '[]'::jsonb,
    metrics jsonb DEFAULT '{}'::jsonb,
    summary text,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: session_analysis_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.session_analysis_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: session_analysis_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.session_analysis_id_seq OWNED BY public.session_analysis.id;


--
-- Name: session_analysis_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_analysis_repair_backup_20261027 (
    id integer,
    trade_date date,
    session_type character varying(30),
    open_type character varying(30),
    close_type character varying(30),
    open_price double precision,
    close_price double precision,
    session_high double precision,
    session_low double precision,
    range_pt double precision,
    atr_ratio double precision,
    gap_pt double precision,
    gap_filled boolean,
    close_vs_open double precision,
    close_pct_of_range integer,
    vwap double precision,
    close_vs_vwap double precision,
    poc double precision,
    close_vs_poc double precision,
    rotations_65pt integer,
    compressions integer,
    volume_climaxes integer,
    failed_breakouts integer,
    stop_sweeps integer,
    vwap_crosses integer,
    patterns jsonb,
    metrics jsonb,
    summary text,
    created_at timestamp with time zone
);


--
-- Name: session_analysis_rotation_fields_backup_20260916; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_analysis_rotation_fields_backup_20260916 (
    trade_date date,
    avg_rotation_size double precision,
    max_rotation_size double precision,
    rotation_trend character varying(20)
);


--
-- Name: session_patterns; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_patterns (
    id integer NOT NULL,
    trade_date date NOT NULL,
    pattern_type character varying(50) NOT NULL,
    et_minute integer,
    duration_min integer,
    direction character varying(10),
    magnitude double precision,
    context jsonb DEFAULT '{}'::jsonb,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: session_patterns_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.session_patterns_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: session_patterns_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.session_patterns_id_seq OWNED BY public.session_patterns.id;


--
-- Name: session_patterns_repair_backup_20261027; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_patterns_repair_backup_20261027 (
    id integer,
    trade_date date,
    pattern_type character varying(50),
    et_minute integer,
    duration_min integer,
    direction character varying(10),
    magnitude double precision,
    context jsonb,
    created_at timestamp with time zone
);


--
-- Name: session_patterns_rotation_cluster_backup_20260916; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.session_patterns_rotation_cluster_backup_20260916 (
    id integer,
    trade_date date,
    pattern_type character varying(50),
    et_minute integer,
    duration_min integer,
    direction character varying(10),
    magnitude double precision,
    context jsonb,
    created_at timestamp with time zone
);


--
-- Name: settings_todos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.settings_todos (
    id integer NOT NULL,
    category character varying(100) NOT NULL,
    priority integer NOT NULL,
    title character varying(255) NOT NULL,
    impact character varying(255),
    description text,
    completed boolean DEFAULT false,
    is_custom boolean DEFAULT false,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: settings_todos_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.settings_todos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: settings_todos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.settings_todos_id_seq OWNED BY public.settings_todos.id;


--
-- Name: setup_correlation_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_correlation_cache (
    id integer NOT NULL,
    bias_dir character varying(10) NOT NULL,
    setup_key character varying(30) NOT NULL,
    tested integer,
    profitable integer,
    avg_pts integer,
    max_pts integer,
    hit_rate numeric,
    computed_at timestamp without time zone DEFAULT now(),
    prior_hit_rate numeric,
    prior_avg_pts integer,
    changed boolean DEFAULT false
);


--
-- Name: setup_correlation_cache_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.setup_correlation_cache_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: setup_correlation_cache_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.setup_correlation_cache_id_seq OWNED BY public.setup_correlation_cache.id;


--
-- Name: setup_daytype_winrates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_daytype_winrates (
    setup_type text NOT NULL,
    day_type text NOT NULL,
    n integer NOT NULL,
    decided_n integer NOT NULL,
    target_hit integer NOT NULL,
    stop_hit integer NOT NULL,
    expired integer NOT NULL,
    win_rate numeric,
    limited_sample boolean DEFAULT true NOT NULL,
    computed_date date NOT NULL
);


--
-- Name: setup_move_stats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_move_stats (
    id integer NOT NULL,
    calculated_date date DEFAULT CURRENT_DATE NOT NULL,
    setup_type character varying(30) NOT NULL,
    avg_move_30d numeric,
    sessions_30d integer,
    avg_move_90d numeric,
    sessions_90d integer,
    avg_move_alltime numeric,
    sessions_alltime integer,
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: setup_move_stats_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.setup_move_stats_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: setup_move_stats_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.setup_move_stats_id_seq OWNED BY public.setup_move_stats.id;


--
-- Name: setup_move_stats_session_pnl_fix_backup_20260719; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_move_stats_session_pnl_fix_backup_20260719 (
    id integer,
    calculated_date date,
    setup_type character varying(30),
    avg_move_30d numeric,
    sessions_30d integer,
    avg_move_90d numeric,
    sessions_90d integer,
    avg_move_alltime numeric,
    sessions_alltime integer,
    updated_at timestamp without time zone
);


--
-- Name: setup_outcome_backtest; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_outcome_backtest (
    id integer NOT NULL,
    setup_id integer,
    trade_date date NOT NULL,
    setup_type character varying(40) NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    entry_price numeric,
    stop_price numeric,
    t1_price numeric,
    level_at_entry character varying(40),
    nl30_at_entry integer,
    structural_state character varying(30),
    confluence_score integer,
    day_type character varying(20),
    hit_t1 boolean,
    hit_stop boolean,
    hit_t1_first boolean,
    mfe_points numeric,
    mae_points numeric,
    bars_to_resolution integer,
    computed_pnl_1contract numeric,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: setup_outcome_backtest_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.setup_outcome_backtest_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: setup_outcome_backtest_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.setup_outcome_backtest_id_seq OWNED BY public.setup_outcome_backtest.id;


--
-- Name: setup_status_manual_override_backup_20260809; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_status_manual_override_backup_20260809 (
    id integer,
    run_date date,
    window_days integer,
    signal_type character varying(30),
    signal_name character varying(60),
    sample_size integer,
    win_rate numeric,
    ev_per_trade numeric,
    total_pnl numeric,
    avg_mfe numeric,
    p50_mfe numeric,
    p75_mfe numeric,
    avg_mae numeric,
    p50_mae numeric,
    p75_mae numeric,
    p90_mae numeric,
    avg_duration_min numeric,
    current_stop numeric,
    current_target numeric,
    optimal_stop numeric,
    optimal_target numeric,
    optimal_ev numeric,
    stop_blowthrough_pct numeric,
    t1_overshoot_avg numeric,
    mfe_range_pct numeric,
    mae_range_pct numeric,
    recommendation character varying(20),
    notes text,
    created_at timestamp without time zone
);


--
-- Name: setup_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.setup_types (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    description text,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: setup_types_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.setup_types_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: setup_types_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.setup_types_id_seq OWNED BY public.setup_types.id;


--
-- Name: sierra_chart_reconciliation_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sierra_chart_reconciliation_log (
    id integer NOT NULL,
    checked_at timestamp without time zone DEFAULT now() NOT NULL,
    trigger character varying(20) NOT NULL,
    reconciliation_clean boolean,
    unknown_to_app_count integer,
    stale_in_app_count integer,
    invariant_checked boolean,
    invariant_match boolean,
    broker_net numeric,
    expected_net numeric,
    report jsonb NOT NULL,
    CONSTRAINT sierra_chart_reconciliation_log_trigger_check CHECK (((trigger)::text = ANY ((ARRAY['LOGON'::character varying, 'TERMINAL_TRANSITION'::character varying, 'PERIODIC'::character varying, 'MANUAL'::character varying, 'POSITION_SAMPLE'::character varying])::text[])))
);


--
-- Name: sierra_chart_reconciliation_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.sierra_chart_reconciliation_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: sierra_chart_reconciliation_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.sierra_chart_reconciliation_log_id_seq OWNED BY public.sierra_chart_reconciliation_log.id;


--
-- Name: statbook_outlook; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.statbook_outlook (
    id integer NOT NULL,
    root character varying(6) NOT NULL,
    trade_date date NOT NULL,
    checkpoint character varying(8) NOT NULL,
    made_at timestamp without time zone NOT NULL,
    codes jsonb NOT NULL,
    matched_on text[] NOT NULL,
    dropped text[] NOT NULL,
    n_match integer NOT NULL,
    n_base integer NOT NULL,
    probs jsonb NOT NULL,
    base jsonb NOT NULL,
    outcome jsonb,
    brier jsonb,
    graded_at timestamp without time zone
);


--
-- Name: statbook_outlook_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.statbook_outlook_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: statbook_outlook_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.statbook_outlook_id_seq OWNED BY public.statbook_outlook.id;


--
-- Name: structure_model_rows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.structure_model_rows (
    trade_date date NOT NULL,
    decision_min smallint NOT NULL,
    model_version character varying(60) NOT NULL,
    code_hash character varying(16) NOT NULL,
    predicted_at timestamp without time zone DEFAULT LOCALTIMESTAMP NOT NULL,
    adr double precision NOT NULL,
    features jsonb NOT NULL,
    pred_ln double precision NOT NULL,
    base_ln double precision NOT NULL,
    y double precision,
    realized_pts double precision,
    labelled_at timestamp without time zone,
    base2_ln double precision
);


--
-- Name: swing10_fade_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.swing10_fade_tags (
    setup_id integer NOT NULL,
    trade_date date NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    setup_type character varying(60) NOT NULL,
    origin_status character varying(12),
    direction smallint NOT NULL,
    px numeric(10,2),
    atr1 numeric(9,3),
    wall_atr double precision,
    wall_behind_atr double precision,
    cut_wall_atr double precision,
    cut_behind_atr double precision,
    tight boolean NOT NULL,
    tight_behind boolean NOT NULL,
    lvl_dist_atr double precision,
    in_pd smallint,
    in_on smallint,
    atr15_rank double precision,
    impulse_atr double precision,
    lv_t character varying(4),
    imp_t character varying(4),
    atr15_t character varying(4),
    no_wall_ahead boolean DEFAULT false NOT NULL,
    no_wall_behind boolean DEFAULT false NOT NULL,
    open_window boolean NOT NULL,
    is_forward boolean NOT NULL,
    code_version character varying(12) NOT NULL,
    computed_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: table_growth; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.table_growth (
    id bigint NOT NULL,
    captured_at timestamp with time zone DEFAULT now() NOT NULL,
    relname character varying(100) NOT NULL,
    mb numeric,
    est_rows bigint,
    seq_scan bigint,
    seq_tup_read bigint,
    idx_scan bigint,
    n_dead_tup bigint
);


--
-- Name: table_growth_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.table_growth_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: table_growth_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.table_growth_id_seq OWNED BY public.table_growth.id;


--
-- Name: tell_context_fires; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tell_context_fires (
    tell_trade_id bigint NOT NULL,
    trade_date date NOT NULL,
    book character varying(4) NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    entry_price numeric(10,2) NOT NULL,
    sig_idx integer NOT NULL,
    label character varying(8) NOT NULL,
    reason text,
    rth_minutes integer,
    val numeric(10,2),
    poc numeric(10,2),
    vah numeric(10,2),
    location numeric(7,3),
    tail character varying(10),
    near_edge character varying(6),
    shape_letter character varying(1),
    multi_hump boolean,
    humps integer,
    va_mid numeric(5,2),
    poc_pos numeric(5,2),
    bimodality numeric(5,2),
    up_broken boolean,
    down_broken boolean,
    opposite_broken boolean,
    nearest_lvn jsonb,
    lvns_within_near jsonb,
    context jsonb NOT NULL,
    code_version character varying(16) NOT NULL,
    computed_at timestamp without time zone NOT NULL,
    late_min numeric(8,1)
);


--
-- Name: tell_flow_calls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tell_flow_calls (
    tell_id bigint NOT NULL,
    trade_date date NOT NULL,
    entry_at timestamp without time zone NOT NULL,
    t_e_sec numeric(10,3) NOT NULL,
    tell_dir smallint NOT NULL,
    entry_price numeric(10,2) NOT NULL,
    struct_side smallint,
    call_side smallint,
    pause_p_sec integer,
    pause_side smallint,
    pause_score double precision,
    pause_woken boolean,
    u numeric(9,3),
    move60_u double precision,
    move_day_u double precision,
    forward boolean NOT NULL,
    logged_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: tell_shadow_trades; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tell_shadow_trades (
    tell_trade_id bigint NOT NULL,
    book character varying(1) NOT NULL,
    trade_date date NOT NULL,
    direction smallint NOT NULL,
    label character varying(8),
    watcher_state character varying(20),
    followed_a boolean NOT NULL,
    guard text,
    entry_idx integer,
    exit_idx integer,
    entry_price numeric(10,2),
    stop_price numeric(10,2),
    status character varying(6) NOT NULL,
    exit_reason character varying(12),
    exit_points numeric(8,2),
    net_dollars numeric(9,2),
    broke boolean,
    mfe_points numeric(8,2),
    parity_ok boolean,
    code_version character varying(16) NOT NULL,
    computed_at timestamp without time zone DEFAULT LOCALTIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT LOCALTIMESTAMP NOT NULL
);


--
-- Name: tell_watcher_states; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tell_watcher_states (
    trade_date date NOT NULL,
    bar_idx integer NOT NULL,
    bar_end_et timestamp without time zone NOT NULL,
    state character varying(20) NOT NULL,
    prev_state character varying(20) NOT NULL,
    evidence jsonb NOT NULL,
    code_version character varying(16) NOT NULL,
    computed_at timestamp without time zone DEFAULT LOCALTIMESTAMP NOT NULL
);


--
-- Name: trade_annotations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_annotations (
    id integer NOT NULL,
    trade_date date NOT NULL,
    trade_ids integer[] NOT NULL,
    annotation_text text,
    setup_type character varying(120),
    context_marker character varying(20) DEFAULT 'planned'::character varying NOT NULL,
    image_path text,
    correction_text text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: trade_annotations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trade_annotations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trade_annotations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trade_annotations_id_seq OWNED BY public.trade_annotations.id;


--
-- Name: trade_feedback; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_feedback (
    id integer NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    setup_id integer,
    setup_type text NOT NULL,
    action text NOT NULL,
    direction text,
    entry_price numeric,
    exit_price numeric,
    pnl numeric,
    contracts integer DEFAULT 1,
    tags text[] DEFAULT '{}'::text[],
    note text,
    created_at timestamp with time zone DEFAULT now(),
    closed_at timestamp with time zone,
    CONSTRAINT trade_feedback_action_check CHECK ((action = ANY (ARRAY['TAKEN'::text, 'PASSED'::text]))),
    CONSTRAINT trade_feedback_direction_check CHECK ((direction = ANY (ARRAY['LONG'::text, 'SHORT'::text])))
);


--
-- Name: trade_feedback_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trade_feedback_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trade_feedback_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trade_feedback_id_seq OWNED BY public.trade_feedback.id;


--
-- Name: trade_screenshots_backup_20260716; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_screenshots_backup_20260716 (
    id integer,
    trade_id integer,
    filename character varying(255),
    file_path text,
    upload_time timestamp without time zone,
    caption text
);


--
-- Name: trade_timeline_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events (
    id integer NOT NULL,
    trade_date date DEFAULT CURRENT_DATE NOT NULL,
    event_time timestamp without time zone NOT NULL,
    event_type character varying(20) NOT NULL,
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: trade_timeline_events_cascade_breaker_repair_backup_20260816; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_cascade_breaker_repair_backup_20260816 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trade_timeline_events_duplicate_backup_20260717; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_duplicate_backup_20260717 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trade_timeline_events_formation_gate_repair_backup_20260908; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_formation_gate_repair_backup_20260908 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trade_timeline_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trade_timeline_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trade_timeline_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trade_timeline_events_id_seq OWNED BY public.trade_timeline_events.id;


--
-- Name: trade_timeline_events_opening_drive_15min_duplicate_backup_2026; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_opening_drive_15min_duplicate_backup_2026 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trade_timeline_events_or_rename_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_or_rename_backup_20260812 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trade_timeline_events_or_rename_race_duplicate_backup_20260812; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trade_timeline_events_or_rename_race_duplicate_backup_20260812 (
    id integer,
    trade_date date,
    event_time timestamp without time zone,
    event_type character varying(20),
    setup_type character varying(60),
    setup_id integer,
    direction character varying(5),
    entry_zone numeric,
    stop_level numeric,
    t1_level numeric,
    t1_label character varying(100),
    structural_level character varying(60),
    resolution character varying(20),
    price_at_resolution numeric,
    historical_win_rate numeric,
    historical_sessions integer,
    window_duration_minutes integer,
    signal_type character varying(20),
    signal_price numeric,
    signal_quality character varying(10),
    alert_type character varying(60),
    conditions_met integer,
    notes text,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: trades_backup_20260716; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trades_backup_20260716 (
    id integer,
    log_date date,
    entry_time timestamp without time zone,
    exit_time timestamp without time zone,
    symbol character varying(20),
    direction character varying(10),
    quantity integer,
    entry_price numeric(10,2),
    exit_price numeric(10,2),
    stop_loss numeric(10,2),
    target numeric(10,2),
    pnl numeric(10,2),
    fees numeric(10,2),
    setup_type character varying(100),
    trade_notes text,
    mistakes text,
    emotional_state character varying(50),
    risk_reward_ratio numeric(5,2),
    tags text[],
    custom_fields jsonb,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    acd_signal character varying(20),
    acd_number_line_at_entry integer,
    acd_monthly_bias character varying(20),
    wyckoff_setup character varying(30),
    spring_volume_type character varying(10),
    support_resistance_level numeric,
    follow_through boolean,
    level_proximity jsonb
);


--
-- Name: trades_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trades_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trades_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trades_id_seq OWNED BY public.trades.id;


--
-- Name: trades_level_proximity_backup_20260717; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trades_level_proximity_backup_20260717 (
    id integer,
    level_proximity jsonb
);


--
-- Name: trades_level_proximity_backup_20260717_pre_atr_scale; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trades_level_proximity_backup_20260717_pre_atr_scale (
    id integer,
    level_proximity jsonb
);


--
-- Name: trading_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trading_sessions (
    id integer NOT NULL,
    session_date date DEFAULT CURRENT_DATE,
    opening_account_value numeric,
    daily_loss_limit_pct numeric DEFAULT 2.0,
    session_closed boolean DEFAULT false,
    closed_reason character varying,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: trading_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trading_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trading_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trading_sessions_id_seq OWNED BY public.trading_sessions.id;


--
-- Name: tripwire_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tripwire_events (
    id integer NOT NULL,
    trade_date date NOT NULL,
    level character varying(10) NOT NULL,
    fired_at timestamp without time zone DEFAULT (now() AT TIME ZONE 'America/New_York'::text) NOT NULL,
    elapsed_min integer NOT NULL,
    vol_rank numeric,
    legs_rank numeric,
    vol_ratio numeric,
    legs integer,
    notified boolean DEFAULT false NOT NULL,
    notify_note text
);


--
-- Name: tripwire_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.tripwire_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: tripwire_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.tripwire_events_id_seq OWNED BY public.tripwire_events.id;


--
-- Name: turn_signal_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.turn_signal_events (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    track character varying(4) NOT NULL,
    bar_idx integer NOT NULL,
    kind character varying(14) NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    bar_end_sec double precision,
    signal_close numeric,
    etr numeric,
    ext_adr numeric,
    nfast smallint,
    zroc numeric,
    zr_proxy numeric,
    strict boolean,
    hook_delay integer,
    linked_kind character varying(14),
    linked_bar integer,
    linked_delay integer,
    held boolean,
    linked_ext numeric,
    qualified boolean DEFAULT false NOT NULL,
    ext_cut numeric,
    taken boolean DEFAULT false NOT NULL,
    decision_hash character varying(20),
    detected_at timestamp without time zone,
    late_min numeric,
    entry_open numeric,
    fwd30 numeric,
    net_nostop numeric,
    net_stop25 numeric,
    mfe30 numeric,
    mae30 numeric,
    outcome_at timestamp without time zone,
    exit_note character varying(40),
    active_setup_id bigint,
    order_state character varying(16)
);


--
-- Name: turn_signal_events_backup_20261109; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.turn_signal_events_backup_20261109 (
    id bigint,
    trade_date date,
    track character varying(4),
    bar_idx integer,
    kind character varying(14),
    direction smallint,
    fired_at timestamp without time zone,
    bar_end_sec double precision,
    signal_close numeric,
    etr numeric,
    ext_adr numeric,
    nfast smallint,
    zroc numeric,
    zr_proxy numeric,
    strict boolean,
    hook_delay integer,
    linked_kind character varying(14),
    linked_bar integer,
    linked_delay integer,
    held boolean,
    linked_ext numeric,
    qualified boolean,
    ext_cut numeric,
    taken boolean,
    decision_hash character varying(20),
    detected_at timestamp without time zone,
    late_min numeric,
    entry_open numeric,
    fwd30 numeric,
    net_nostop numeric,
    net_stop25 numeric,
    mfe30 numeric,
    mae30 numeric,
    outcome_at timestamp without time zone,
    exit_note character varying(40),
    active_setup_id bigint,
    order_state character varying(16)
);


--
-- Name: turn_signal_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.turn_signal_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: turn_signal_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.turn_signal_events_id_seq OWNED BY public.turn_signal_events.id;


--
-- Name: user_regime_calls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_regime_calls (
    id integer NOT NULL,
    session_kind text NOT NULL,
    session_key date NOT NULL,
    window_type text NOT NULL,
    logged_at timestamp with time zone DEFAULT now() NOT NULL,
    last_bar_ts timestamp without time zone,
    call text NOT NULL,
    word text NOT NULL,
    confidence smallint NOT NULL,
    note text,
    context jsonb,
    side text,
    CONSTRAINT user_regime_calls_call_check CHECK ((call = ANY (ARRAY['TRADE'::text, 'SIT_OUT'::text]))),
    CONSTRAINT user_regime_calls_confidence_check CHECK (((confidence >= 1) AND (confidence <= 3))),
    CONSTRAINT user_regime_calls_session_kind_check CHECK ((session_kind = ANY (ARRAY['RTH'::text, 'GLOBEX'::text]))),
    CONSTRAINT user_regime_calls_side_check CHECK ((((call = 'SIT_OUT'::text) AND (side = 'NONE'::text)) OR ((call = 'TRADE'::text) AND (side = ANY (ARRAY['LONG'::text, 'SHORT'::text, 'EITHER'::text]))) OR (side IS NULL))),
    CONSTRAINT user_regime_calls_window_type_check CHECK ((window_type = ANY (ARRAY['PRE_OPEN'::text, 'INTRADAY_SHIFT'::text]))),
    CONSTRAINT user_regime_calls_word_check CHECK ((word = ANY (ARRAY['BALANCED'::text, 'PUSH_UP'::text, 'PUSH_DOWN'::text, 'TUSSLE'::text, 'DEFENDED'::text, 'THIN'::text, 'EVENT'::text, 'OTHER'::text])))
);


--
-- Name: user_regime_calls_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_regime_calls_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_regime_calls_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_regime_calls_id_seq OWNED BY public.user_regime_calls.id;


--
-- Name: vacuum_forward_labels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vacuum_forward_labels (
    event_id integer NOT NULL,
    trade_date date NOT NULL,
    track character varying(4),
    fired_at timestamp without time zone,
    forward boolean NOT NULL,
    bar_check boolean NOT NULL,
    es_z double precision,
    nq_z double precision,
    es_label character varying(8),
    etr_rel double precision,
    etr_day_share double precision,
    etr_daylow boolean,
    note text,
    computed_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    flip_net double precision,
    flip_done boolean DEFAULT false NOT NULL
);


--
-- Name: vacuum_forward_labels_causal_backup_20261112; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vacuum_forward_labels_causal_backup_20261112 (
    event_id integer,
    trade_date date,
    track character varying(4),
    fired_at timestamp without time zone,
    forward boolean,
    bar_check boolean,
    es_z double precision,
    nq_z double precision,
    es_label character varying(8),
    etr_rel double precision,
    etr_day_share double precision,
    etr_daylow boolean,
    note text,
    computed_at timestamp without time zone,
    flip_net double precision,
    flip_done boolean
);


--
-- Name: vacuum_live_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vacuum_live_events (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    track character varying(4) NOT NULL,
    bar_idx integer NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    bar_end_sec numeric(10,3),
    signal_close numeric(10,2) NOT NULL,
    entry_open numeric(10,2),
    zroc numeric(7,3),
    roc10 numeric(9,2),
    etr numeric(8,2),
    dur numeric(9,2),
    zr_proxy numeric(7,3),
    taken boolean NOT NULL,
    decision_hash character varying(16) NOT NULL,
    detected_at timestamp without time zone NOT NULL,
    late_min numeric(8,1),
    fwd30 numeric(9,2),
    net_nostop numeric(9,2),
    net_stop25 numeric(9,2),
    mfe30 numeric(9,2),
    mae30 numeric(9,2),
    outcome_at timestamp without time zone,
    ctx jsonb,
    exit_note character varying(24),
    active_setup_id integer,
    order_state character varying(24),
    b6_status character varying(14),
    b6_close numeric(10,2),
    b6_net_a numeric(9,2),
    b6_net_b numeric(9,2),
    b6_net_c numeric(9,2),
    b6_src character varying(8),
    b6_at timestamp without time zone,
    otf_state smallint,
    otf_class character varying(8),
    side_class character varying(8),
    ib_high numeric(10,2),
    ib_low numeric(10,2),
    sess_vwap numeric(10,2),
    ctx_src character varying(8),
    ctx_at timestamp without time zone,
    sh_stop numeric(10,2),
    sh_net numeric(9,2),
    sh_exit_bar integer,
    sh_held_min numeric(7,1),
    sh_stopped boolean,
    sh_at timestamp without time zone,
    gap_o0 numeric(10,2),
    gap_pc numeric(10,2),
    gap_failed_now boolean,
    gap_extended_now boolean,
    gap_open_level boolean,
    gap_logged_at timestamp without time zone
);


--
-- Name: vacuum_live_events_backup_20261109; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vacuum_live_events_backup_20261109 (
    id bigint,
    trade_date date,
    track character varying(4),
    bar_idx integer,
    direction smallint,
    fired_at timestamp without time zone,
    bar_end_sec numeric(10,3),
    signal_close numeric(10,2),
    entry_open numeric(10,2),
    zroc numeric(7,3),
    roc10 numeric(9,2),
    etr numeric(8,2),
    dur numeric(9,2),
    zr_proxy numeric(7,3),
    taken boolean,
    decision_hash character varying(16),
    detected_at timestamp without time zone,
    late_min numeric(8,1),
    fwd30 numeric(9,2),
    net_nostop numeric(9,2),
    net_stop25 numeric(9,2),
    mfe30 numeric(9,2),
    mae30 numeric(9,2),
    outcome_at timestamp without time zone,
    ctx jsonb,
    exit_note character varying(24),
    active_setup_id integer,
    order_state character varying(24)
);


--
-- Name: vacuum_live_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vacuum_live_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vacuum_live_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vacuum_live_events_id_seq OWNED BY public.vacuum_live_events.id;


--
-- Name: vacuum_roc3_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vacuum_roc3_events (
    id bigint NOT NULL,
    trade_date date NOT NULL,
    track character varying(4) NOT NULL,
    bar_idx integer NOT NULL,
    direction smallint NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    bar_end_sec numeric(10,3),
    signal_close numeric(10,2) NOT NULL,
    entry_open numeric(10,2),
    zroc numeric(7,3),
    roc3 numeric(9,2),
    etr numeric(8,2),
    dur numeric(9,2),
    zr_proxy numeric(7,3),
    taken boolean NOT NULL,
    decision_hash character varying(16) NOT NULL,
    detected_at timestamp without time zone NOT NULL,
    late_min numeric(8,1),
    fwd30 numeric(9,2),
    net_nostop numeric(9,2),
    net_stop25 numeric(9,2),
    mfe30 numeric(9,2),
    mae30 numeric(9,2),
    outcome_at timestamp without time zone,
    exit_note character varying(24),
    ctx jsonb
);


--
-- Name: vacuum_roc3_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vacuum_roc3_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vacuum_roc3_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vacuum_roc3_events_id_seq OWNED BY public.vacuum_roc3_events.id;


--
-- Name: value_area_regime_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.value_area_regime_snapshots (
    id integer NOT NULL,
    snapshot_date date NOT NULL,
    lookback_days integer NOT NULL,
    vah numeric(10,2),
    val numeric(10,2),
    poc numeric(10,2),
    total_vol numeric(14,2),
    computed_at timestamp without time zone DEFAULT now()
);


--
-- Name: value_area_regime_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.value_area_regime_snapshots_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: value_area_regime_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.value_area_regime_snapshots_id_seq OWNED BY public.value_area_regime_snapshots.id;


--
-- Name: vol_backtest_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vol_backtest_cache (
    id integer NOT NULL,
    run_at timestamp without time zone DEFAULT now(),
    session_count integer NOT NULL,
    results jsonb NOT NULL
);


--
-- Name: vol_backtest_cache_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vol_backtest_cache_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vol_backtest_cache_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vol_backtest_cache_id_seq OWNED BY public.vol_backtest_cache.id;


--
-- Name: vol_clock_shadow_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vol_clock_shadow_events (
    id bigint NOT NULL,
    setup_id integer NOT NULL,
    order_placement_id integer,
    position_slot smallint,
    setup_type character varying(60) NOT NULL,
    unit_dir character varying(80) NOT NULL,
    session_date date NOT NULL,
    session_track character varying(4) NOT NULL,
    direction smallint NOT NULL,
    fill_ts timestamp without time zone NOT NULL,
    fill_price numeric(12,4) NOT NULL,
    stop_level numeric(12,4) NOT NULL,
    risk_pts numeric(10,4) NOT NULL,
    state character varying(20) NOT NULL,
    decision_minute timestamp without time zone NOT NULL,
    last_bar_ts timestamp without time zone,
    crossing_bar_ts timestamp without time zone,
    price_at_decision numeric(12,4),
    s_pts double precision,
    d_pts double precision,
    m_min integer,
    denom_src character varying(16),
    denom_n integer,
    sigma_elapsed double precision,
    mfe_pts double precision,
    mfe_r double precision,
    elapsed_min double precision,
    stale_minutes double precision,
    decision_latency_sec double precision,
    reason character varying(64),
    rule_name character varying(24) DEFAULT 'B_K20_M010'::character varying NOT NULL,
    code_version character varying(32) NOT NULL,
    observed_at timestamp without time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT vol_clock_shadow_events_direction_check CHECK ((direction = ANY (ARRAY['-1'::integer, 1]))),
    CONSTRAINT vol_clock_shadow_events_session_track_check CHECK (((session_track)::text = ANY ((ARRAY['RTH'::character varying, 'GLX'::character varying])::text[]))),
    CONSTRAINT vol_clock_shadow_events_state_check CHECK (((state)::text = ANY ((ARRAY['NOT_YET'::character varying, 'WOULD_CLOSE'::character varying, 'NO_DENOM'::character varying, 'STALE'::character varying, 'NO_RISK'::character varying, 'MISSED_WHILE_STALE'::character varying, 'CLOSED_BY_SYSTEM'::character varying])::text[])))
);


--
-- Name: vol_clock_shadow_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vol_clock_shadow_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vol_clock_shadow_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vol_clock_shadow_events_id_seq OWNED BY public.vol_clock_shadow_events.id;


--
-- Name: vol_control_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vol_control_events (
    id integer NOT NULL,
    root character varying(4) NOT NULL,
    trade_date date NOT NULL,
    fired_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    state character varying(20) NOT NULL,
    action character varying(10) NOT NULL,
    dir smallint,
    adr20 double precision,
    s double precision,
    q20 double precision,
    q80 double precision,
    es_last_date date,
    why text,
    detected_at timestamp without time zone DEFAULT (now())::timestamp without time zone NOT NULL,
    setup_id integer,
    link_status character varying(24),
    linked_at timestamp without time zone
);


--
-- Name: vol_control_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vol_control_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vol_control_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vol_control_events_id_seq OWNED BY public.vol_control_events.id;


--
-- Name: volume_at_price_30m; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_30m (
    bar_start timestamp without time zone NOT NULL,
    price numeric(9,2) NOT NULL,
    vol integer NOT NULL
);


--
-- Name: volume_at_price_30m_ba; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_30m_ba (
    bar_start timestamp without time zone NOT NULL,
    price numeric(9,2) NOT NULL,
    bid_vol integer NOT NULL,
    ask_vol integer NOT NULL
);


--
-- Name: volume_at_price_30m_ba_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_30m_ba_days (
    trade_date date NOT NULL,
    bid_volume bigint NOT NULL,
    ask_volume bigint NOT NULL,
    loaded_at timestamp without time zone DEFAULT now()
);


--
-- Name: volume_at_price_30m_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_30m_days (
    trade_date date NOT NULL,
    tick_volume bigint NOT NULL,
    loaded_at timestamp without time zone DEFAULT now()
);


--
-- Name: volume_at_price_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_daily (
    trade_date date NOT NULL,
    price numeric(9,2) NOT NULL,
    vol_all integer NOT NULL,
    vol_rth integer NOT NULL
);


--
-- Name: volume_at_price_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.volume_at_price_days (
    trade_date date NOT NULL,
    tick_volume bigint NOT NULL,
    db_volume bigint NOT NULL,
    source text,
    loaded_at timestamp without time zone DEFAULT now()
);


--
-- Name: weekly_assessments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.weekly_assessments (
    id integer NOT NULL,
    week_start date NOT NULL,
    week_end date NOT NULL,
    total_trades integer,
    winning_days integer,
    losing_days integer,
    total_pnl numeric,
    best_day_pnl numeric,
    worst_day_pnl numeric,
    avg_daily_pnl numeric,
    setups_fired integer,
    setups_taken integer,
    setups_hit_t1 integer,
    coaching_themes text,
    assessment_text text,
    process_grade character varying(2),
    days_with_morning_prep integer,
    days_with_trades integer,
    created_at timestamp without time zone DEFAULT now(),
    report_text text
);


--
-- Name: weekly_assessments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.weekly_assessments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: weekly_assessments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.weekly_assessments_id_seq OWNED BY public.weekly_assessments.id;


--
-- Name: weekly_ib_structure; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.weekly_ib_structure (
    id integer NOT NULL,
    week_start date NOT NULL,
    monday_high numeric,
    monday_low numeric,
    normal_week_upper numeric,
    normal_week_lower numeric,
    normal_var_upper numeric,
    normal_var_lower numeric,
    week_high numeric,
    week_low numeric,
    week_close numeric,
    week_type character varying(30),
    direction character varying(5),
    acd_number_line_monday integer,
    monthly_pivot_bias character varying(15),
    notes text,
    updated_at timestamp without time zone DEFAULT now()
);


--
-- Name: weekly_ib_structure_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.weekly_ib_structure_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: weekly_ib_structure_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.weekly_ib_structure_id_seq OWNED BY public.weekly_ib_structure.id;


--
-- Name: price_bars_2022_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2022_12 FOR VALUES FROM ('2022-12-01 00:00:00') TO ('2023-01-01 00:00:00');


--
-- Name: price_bars_2023_01; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_01 FOR VALUES FROM ('2023-01-01 00:00:00') TO ('2023-02-01 00:00:00');


--
-- Name: price_bars_2023_02; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_02 FOR VALUES FROM ('2023-02-01 00:00:00') TO ('2023-03-01 00:00:00');


--
-- Name: price_bars_2023_03; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_03 FOR VALUES FROM ('2023-03-01 00:00:00') TO ('2023-04-01 00:00:00');


--
-- Name: price_bars_2023_04; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_04 FOR VALUES FROM ('2023-04-01 00:00:00') TO ('2023-05-01 00:00:00');


--
-- Name: price_bars_2023_05; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_05 FOR VALUES FROM ('2023-05-01 00:00:00') TO ('2023-06-01 00:00:00');


--
-- Name: price_bars_2023_06; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_06 FOR VALUES FROM ('2023-06-01 00:00:00') TO ('2023-07-01 00:00:00');


--
-- Name: price_bars_2023_07; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_07 FOR VALUES FROM ('2023-07-01 00:00:00') TO ('2023-08-01 00:00:00');


--
-- Name: price_bars_2023_08; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_08 FOR VALUES FROM ('2023-08-01 00:00:00') TO ('2023-09-01 00:00:00');


--
-- Name: price_bars_2023_09; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_09 FOR VALUES FROM ('2023-09-01 00:00:00') TO ('2023-10-01 00:00:00');


--
-- Name: price_bars_2023_10; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_10 FOR VALUES FROM ('2023-10-01 00:00:00') TO ('2023-11-01 00:00:00');


--
-- Name: price_bars_2023_11; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_11 FOR VALUES FROM ('2023-11-01 00:00:00') TO ('2023-12-01 00:00:00');


--
-- Name: price_bars_2023_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2023_12 FOR VALUES FROM ('2023-12-01 00:00:00') TO ('2024-01-01 00:00:00');


--
-- Name: price_bars_2024_01; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_01 FOR VALUES FROM ('2024-01-01 00:00:00') TO ('2024-02-01 00:00:00');


--
-- Name: price_bars_2024_02; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_02 FOR VALUES FROM ('2024-02-01 00:00:00') TO ('2024-03-01 00:00:00');


--
-- Name: price_bars_2024_03; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_03 FOR VALUES FROM ('2024-03-01 00:00:00') TO ('2024-04-01 00:00:00');


--
-- Name: price_bars_2024_04; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_04 FOR VALUES FROM ('2024-04-01 00:00:00') TO ('2024-05-01 00:00:00');


--
-- Name: price_bars_2024_05; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_05 FOR VALUES FROM ('2024-05-01 00:00:00') TO ('2024-06-01 00:00:00');


--
-- Name: price_bars_2024_06; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_06 FOR VALUES FROM ('2024-06-01 00:00:00') TO ('2024-07-01 00:00:00');


--
-- Name: price_bars_2024_07; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_07 FOR VALUES FROM ('2024-07-01 00:00:00') TO ('2024-08-01 00:00:00');


--
-- Name: price_bars_2024_08; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_08 FOR VALUES FROM ('2024-08-01 00:00:00') TO ('2024-09-01 00:00:00');


--
-- Name: price_bars_2024_09; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_09 FOR VALUES FROM ('2024-09-01 00:00:00') TO ('2024-10-01 00:00:00');


--
-- Name: price_bars_2024_10; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_10 FOR VALUES FROM ('2024-10-01 00:00:00') TO ('2024-11-01 00:00:00');


--
-- Name: price_bars_2024_11; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_11 FOR VALUES FROM ('2024-11-01 00:00:00') TO ('2024-12-01 00:00:00');


--
-- Name: price_bars_2024_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2024_12 FOR VALUES FROM ('2024-12-01 00:00:00') TO ('2025-01-01 00:00:00');


--
-- Name: price_bars_2025_01; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_01 FOR VALUES FROM ('2025-01-01 00:00:00') TO ('2025-02-01 00:00:00');


--
-- Name: price_bars_2025_02; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_02 FOR VALUES FROM ('2025-02-01 00:00:00') TO ('2025-03-01 00:00:00');


--
-- Name: price_bars_2025_03; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_03 FOR VALUES FROM ('2025-03-01 00:00:00') TO ('2025-04-01 00:00:00');


--
-- Name: price_bars_2025_04; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_04 FOR VALUES FROM ('2025-04-01 00:00:00') TO ('2025-05-01 00:00:00');


--
-- Name: price_bars_2025_05; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_05 FOR VALUES FROM ('2025-05-01 00:00:00') TO ('2025-06-01 00:00:00');


--
-- Name: price_bars_2025_06; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_06 FOR VALUES FROM ('2025-06-01 00:00:00') TO ('2025-07-01 00:00:00');


--
-- Name: price_bars_2025_07; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_07 FOR VALUES FROM ('2025-07-01 00:00:00') TO ('2025-08-01 00:00:00');


--
-- Name: price_bars_2025_08; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_08 FOR VALUES FROM ('2025-08-01 00:00:00') TO ('2025-09-01 00:00:00');


--
-- Name: price_bars_2025_09; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_09 FOR VALUES FROM ('2025-09-01 00:00:00') TO ('2025-10-01 00:00:00');


--
-- Name: price_bars_2025_10; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_10 FOR VALUES FROM ('2025-10-01 00:00:00') TO ('2025-11-01 00:00:00');


--
-- Name: price_bars_2025_11; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_11 FOR VALUES FROM ('2025-11-01 00:00:00') TO ('2025-12-01 00:00:00');


--
-- Name: price_bars_2025_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2025_12 FOR VALUES FROM ('2025-12-01 00:00:00') TO ('2026-01-01 00:00:00');


--
-- Name: price_bars_2026_01; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_01 FOR VALUES FROM ('2026-01-01 00:00:00') TO ('2026-02-01 00:00:00');


--
-- Name: price_bars_2026_02; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_02 FOR VALUES FROM ('2026-02-01 00:00:00') TO ('2026-03-01 00:00:00');


--
-- Name: price_bars_2026_03; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_03 FOR VALUES FROM ('2026-03-01 00:00:00') TO ('2026-04-01 00:00:00');


--
-- Name: price_bars_2026_04; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_04 FOR VALUES FROM ('2026-04-01 00:00:00') TO ('2026-05-01 00:00:00');


--
-- Name: price_bars_2026_05; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_05 FOR VALUES FROM ('2026-05-01 00:00:00') TO ('2026-06-01 00:00:00');


--
-- Name: price_bars_2026_06; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_06 FOR VALUES FROM ('2026-06-01 00:00:00') TO ('2026-07-01 00:00:00');


--
-- Name: price_bars_2026_07; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_07 FOR VALUES FROM ('2026-07-01 00:00:00') TO ('2026-08-01 00:00:00');


--
-- Name: price_bars_2026_08; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_08 FOR VALUES FROM ('2026-08-01 00:00:00') TO ('2026-09-01 00:00:00');


--
-- Name: price_bars_2026_09; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_09 FOR VALUES FROM ('2026-09-01 00:00:00') TO ('2026-10-01 00:00:00');


--
-- Name: price_bars_2026_10; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_10 FOR VALUES FROM ('2026-10-01 00:00:00') TO ('2026-11-01 00:00:00');


--
-- Name: price_bars_2026_11; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_11 FOR VALUES FROM ('2026-11-01 00:00:00') TO ('2026-12-01 00:00:00');


--
-- Name: price_bars_2026_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2026_12 FOR VALUES FROM ('2026-12-01 00:00:00') TO ('2027-01-01 00:00:00');


--
-- Name: price_bars_2027_01; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_01 FOR VALUES FROM ('2027-01-01 00:00:00') TO ('2027-02-01 00:00:00');


--
-- Name: price_bars_2027_02; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_02 FOR VALUES FROM ('2027-02-01 00:00:00') TO ('2027-03-01 00:00:00');


--
-- Name: price_bars_2027_03; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_03 FOR VALUES FROM ('2027-03-01 00:00:00') TO ('2027-04-01 00:00:00');


--
-- Name: price_bars_2027_04; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_04 FOR VALUES FROM ('2027-04-01 00:00:00') TO ('2027-05-01 00:00:00');


--
-- Name: price_bars_2027_05; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_05 FOR VALUES FROM ('2027-05-01 00:00:00') TO ('2027-06-01 00:00:00');


--
-- Name: price_bars_2027_06; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_06 FOR VALUES FROM ('2027-06-01 00:00:00') TO ('2027-07-01 00:00:00');


--
-- Name: price_bars_2027_07; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_07 FOR VALUES FROM ('2027-07-01 00:00:00') TO ('2027-08-01 00:00:00');


--
-- Name: price_bars_2027_08; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_08 FOR VALUES FROM ('2027-08-01 00:00:00') TO ('2027-09-01 00:00:00');


--
-- Name: price_bars_2027_09; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_09 FOR VALUES FROM ('2027-09-01 00:00:00') TO ('2027-10-01 00:00:00');


--
-- Name: price_bars_2027_10; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_10 FOR VALUES FROM ('2027-10-01 00:00:00') TO ('2027-11-01 00:00:00');


--
-- Name: price_bars_2027_11; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_11 FOR VALUES FROM ('2027-11-01 00:00:00') TO ('2027-12-01 00:00:00');


--
-- Name: price_bars_2027_12; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ATTACH PARTITION public.price_bars_2027_12 FOR VALUES FROM ('2027-12-01 00:00:00') TO ('2028-01-01 00:00:00');


--
-- Name: account_settings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_settings ALTER COLUMN id SET DEFAULT nextval('public.account_settings_id_seq'::regclass);


--
-- Name: acd_backtest_results id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_backtest_results ALTER COLUMN id SET DEFAULT nextval('public.acd_backtest_results_id_seq'::regclass);


--
-- Name: acd_daily_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_daily_log ALTER COLUMN id SET DEFAULT nextval('public.acd_daily_log_id_seq'::regclass);


--
-- Name: acd_monthly_pivot id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_monthly_pivot ALTER COLUMN id SET DEFAULT nextval('public.acd_monthly_pivot_id_seq'::regclass);


--
-- Name: acd_setup_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_setup_events ALTER COLUMN id SET DEFAULT nextval('public.acd_setup_events_id_seq'::regclass);


--
-- Name: acd_weekly_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_weekly_log ALTER COLUMN id SET DEFAULT nextval('public.acd_weekly_log_id_seq'::regclass);


--
-- Name: active_setups id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups ALTER COLUMN id SET DEFAULT nextval('public.active_setups_id_seq'::regclass);


--
-- Name: ai_cost_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_cost_log ALTER COLUMN id SET DEFAULT nextval('public.ai_cost_log_id_seq'::regclass);


--
-- Name: amt_tell_alarms id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_alarms ALTER COLUMN id SET DEFAULT nextval('public.amt_tell_alarms_id_seq'::regclass);


--
-- Name: amt_tell_trades id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_trades ALTER COLUMN id SET DEFAULT nextval('public.amt_tell_trades_id_seq'::regclass);


--
-- Name: argon_vacuum_shadow id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow ALTER COLUMN id SET DEFAULT nextval('public.argon_vacuum_shadow_id_seq'::regclass);


--
-- Name: argon_vacuum_shadow_alarms id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow_alarms ALTER COLUMN id SET DEFAULT nextval('public.argon_vacuum_shadow_alarms_id_seq'::regclass);


--
-- Name: auction_history id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_history ALTER COLUMN id SET DEFAULT nextval('public.auction_history_id_seq'::regclass);


--
-- Name: auction_reads id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_reads ALTER COLUMN id SET DEFAULT nextval('public.auction_reads_id_seq'::regclass);


--
-- Name: break_run_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_events ALTER COLUMN id SET DEFAULT nextval('public.break_run_events_id_seq'::regclass);


--
-- Name: break_run_forward id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_forward ALTER COLUMN id SET DEFAULT nextval('public.break_run_forward_id_seq'::regclass);


--
-- Name: condition_memory id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.condition_memory ALTER COLUMN id SET DEFAULT nextval('public.condition_memory_id_seq'::regclass);


--
-- Name: crude_api_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crude_api_events ALTER COLUMN id SET DEFAULT nextval('public.crude_api_events_id_seq'::regclass);


--
-- Name: custom_field_definitions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_field_definitions ALTER COLUMN id SET DEFAULT nextval('public.custom_field_definitions_id_seq'::regclass);


--
-- Name: daily_ai_reviews id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_ai_reviews ALTER COLUMN id SET DEFAULT nextval('public.daily_ai_reviews_id_seq'::regclass);


--
-- Name: daily_coaching id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_coaching ALTER COLUMN id SET DEFAULT nextval('public.daily_coaching_id_seq'::regclass);


--
-- Name: daily_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_logs ALTER COLUMN id SET DEFAULT nextval('public.daily_logs_id_seq'::regclass);


--
-- Name: daily_performance_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_performance_log ALTER COLUMN id SET DEFAULT nextval('public.daily_performance_log_id_seq'::regclass);


--
-- Name: day_state_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_state_log ALTER COLUMN id SET DEFAULT nextval('public.day_state_log_id_seq'::regclass);


--
-- Name: daytype_accuracy_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daytype_accuracy_log ALTER COLUMN id SET DEFAULT nextval('public.daytype_accuracy_log_id_seq'::regclass);


--
-- Name: developing_value_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.developing_value_log ALTER COLUMN id SET DEFAULT nextval('public.developing_value_log_id_seq'::regclass);


--
-- Name: dynamic_edges_mining id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dynamic_edges_mining ALTER COLUMN id SET DEFAULT nextval('public.dynamic_edges_mining_id_seq'::regclass);


--
-- Name: edge_test_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.edge_test_log ALTER COLUMN id SET DEFAULT nextval('public.edge_test_log_id_seq'::regclass);


--
-- Name: engine_reads id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.engine_reads ALTER COLUMN id SET DEFAULT nextval('public.engine_reads_id_seq'::regclass);


--
-- Name: entry_drift_guard_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entry_drift_guard_log ALTER COLUMN id SET DEFAULT nextval('public.entry_drift_guard_log_id_seq'::regclass);


--
-- Name: event_window_profile id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_window_profile ALTER COLUMN id SET DEFAULT nextval('public.event_window_profile_id_seq'::regclass);


--
-- Name: expiry_week_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.expiry_week_events ALTER COLUMN id SET DEFAULT nextval('public.expiry_week_events_id_seq'::regclass);


--
-- Name: forecast_models id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.forecast_models ALTER COLUMN id SET DEFAULT nextval('public.forecast_models_id_seq'::regclass);


--
-- Name: gap_reversal_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gap_reversal_events ALTER COLUMN id SET DEFAULT nextval('public.gap_reversal_events_id_seq'::regclass);


--
-- Name: gated_candidates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gated_candidates ALTER COLUMN id SET DEFAULT nextval('public.gated_candidates_id_seq'::regclass);


--
-- Name: gold_auction_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_auction_events ALTER COLUMN id SET DEFAULT nextval('public.gold_auction_events_id_seq'::regclass);


--
-- Name: gold_month_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_month_events ALTER COLUMN id SET DEFAULT nextval('public.gold_month_events_id_seq'::regclass);


--
-- Name: grind_live_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grind_live_events ALTER COLUMN id SET DEFAULT nextval('public.grind_live_events_id_seq'::regclass);


--
-- Name: import_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_log ALTER COLUMN id SET DEFAULT nextval('public.import_log_id_seq'::regclass);


--
-- Name: job_timings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_timings ALTER COLUMN id SET DEFAULT nextval('public.job_timings_id_seq'::regclass);


--
-- Name: lab_trials id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lab_trials ALTER COLUMN id SET DEFAULT nextval('public.lab_trials_id_seq'::regclass);


--
-- Name: learning_digest_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.learning_digest_events ALTER COLUMN id SET DEFAULT nextval('public.learning_digest_events_id_seq'::regclass);


--
-- Name: level_regime_performance id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_regime_performance ALTER COLUMN id SET DEFAULT nextval('public.level_regime_performance_id_seq'::regclass);


--
-- Name: level_touches id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_touches ALTER COLUMN id SET DEFAULT nextval('public.level_touches_id_seq'::regclass);


--
-- Name: live_attestations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_attestations ALTER COLUMN id SET DEFAULT nextval('public.live_attestations_id_seq'::regclass);


--
-- Name: live_reads id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_reads ALTER COLUMN id SET DEFAULT nextval('public.live_reads_id_seq'::regclass);


--
-- Name: macro_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.macro_events ALTER COLUMN id SET DEFAULT nextval('public.macro_events_id_seq'::regclass);


--
-- Name: mining_candidate_history id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidate_history ALTER COLUMN id SET DEFAULT nextval('public.mining_candidate_history_id_seq'::regclass);


--
-- Name: mining_candidates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidates ALTER COLUMN id SET DEFAULT nextval('public.mining_candidates_id_seq'::regclass);


--
-- Name: ml_models id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_models ALTER COLUMN id SET DEFAULT nextval('public.ml_models_id_seq'::regclass);


--
-- Name: ml_verdicts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_verdicts ALTER COLUMN id SET DEFAULT nextval('public.ml_verdicts_id_seq'::regclass);


--
-- Name: monte_carlo_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monte_carlo_runs ALTER COLUMN id SET DEFAULT nextval('public.monte_carlo_runs_id_seq'::regclass);


--
-- Name: morning_briefs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.morning_briefs ALTER COLUMN id SET DEFAULT nextval('public.morning_briefs_id_seq'::regclass);


--
-- Name: noise_band_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.noise_band_events ALTER COLUMN id SET DEFAULT nextval('public.noise_band_events_id_seq'::regclass);


--
-- Name: oob_orb_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oob_orb_events ALTER COLUMN id SET DEFAULT nextval('public.oob_orb_events_id_seq'::regclass);


--
-- Name: open_half_hour_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.open_half_hour_events ALTER COLUMN id SET DEFAULT nextval('public.open_half_hour_events_id_seq'::regclass);


--
-- Name: order_placements id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements ALTER COLUMN id SET DEFAULT nextval('public.order_placements_id_seq'::regclass);


--
-- Name: order_placements_invariant_baseline id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements_invariant_baseline ALTER COLUMN id SET DEFAULT nextval('public.order_placements_invariant_baseline_id_seq'::regclass);


--
-- Name: order_placements_updates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements_updates ALTER COLUMN id SET DEFAULT nextval('public.order_placements_updates_id_seq'::regclass);


--
-- Name: ovn_profit_lock_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ovn_profit_lock_events ALTER COLUMN id SET DEFAULT nextval('public.ovn_profit_lock_events_id_seq'::regclass);


--
-- Name: pattern_discoveries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_discoveries ALTER COLUMN id SET DEFAULT nextval('public.pattern_discoveries_id_seq'::regclass);


--
-- Name: pattern_stats id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_stats ALTER COLUMN id SET DEFAULT nextval('public.pattern_stats_id_seq'::regclass);


--
-- Name: payrolls_am_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payrolls_am_events ALTER COLUMN id SET DEFAULT nextval('public.payrolls_am_events_id_seq'::regclass);


--
-- Name: perf_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.perf_snapshots ALTER COLUMN id SET DEFAULT nextval('public.perf_snapshots_id_seq'::regclass);


--
-- Name: performance_audit id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_audit ALTER COLUMN id SET DEFAULT nextval('public.performance_audit_id_seq'::regclass);


--
-- Name: phase_change_alerts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.phase_change_alerts ALTER COLUMN id SET DEFAULT nextval('public.phase_change_alerts_id_seq'::regclass);


--
-- Name: phase_change_backtest_results id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.phase_change_backtest_results ALTER COLUMN id SET DEFAULT nextval('public.phase_change_backtest_results_id_seq'::regclass);


--
-- Name: playbook_conversations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_conversations ALTER COLUMN id SET DEFAULT nextval('public.playbook_conversations_id_seq'::regclass);


--
-- Name: post_loss_cooldowns id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.post_loss_cooldowns ALTER COLUMN id SET DEFAULT nextval('public.post_loss_cooldowns_id_seq'::regclass);


--
-- Name: premarket_walkthroughs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.premarket_walkthroughs ALTER COLUMN id SET DEFAULT nextval('public.premarket_walkthroughs_id_seq'::regclass);


--
-- Name: price_bar_ingests id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bar_ingests ALTER COLUMN id SET DEFAULT nextval('public.price_bar_ingests_id_seq'::regclass);


--
-- Name: price_bars id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars ALTER COLUMN id SET DEFAULT nextval('public.price_bars_new_id_seq'::regclass);


--
-- Name: process_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.process_log ALTER COLUMN id SET DEFAULT nextval('public.process_log_id_seq'::regclass);


--
-- Name: profit_lock_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profit_lock_events ALTER COLUMN id SET DEFAULT nextval('public.profit_lock_events_id_seq'::regclass);


--
-- Name: quiet_wakeup_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quiet_wakeup_events ALTER COLUMN id SET DEFAULT nextval('public.quiet_wakeup_events_id_seq'::regclass);


--
-- Name: research_looks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.research_looks ALTER COLUMN id SET DEFAULT nextval('public.research_looks_id_seq'::regclass);


--
-- Name: retail_eve_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.retail_eve_events ALTER COLUMN id SET DEFAULT nextval('public.retail_eve_events_id_seq'::regclass);


--
-- Name: risk_settings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.risk_settings ALTER COLUMN id SET DEFAULT nextval('public.risk_settings_id_seq'::regclass);


--
-- Name: rotation_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rotation_events ALTER COLUMN id SET DEFAULT nextval('public.rotation_events_id_seq'::regclass);


--
-- Name: session_analysis id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.session_analysis ALTER COLUMN id SET DEFAULT nextval('public.session_analysis_id_seq'::regclass);


--
-- Name: session_patterns id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.session_patterns ALTER COLUMN id SET DEFAULT nextval('public.session_patterns_id_seq'::regclass);


--
-- Name: settings_todos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.settings_todos ALTER COLUMN id SET DEFAULT nextval('public.settings_todos_id_seq'::regclass);


--
-- Name: setup_correlation_cache id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_correlation_cache ALTER COLUMN id SET DEFAULT nextval('public.setup_correlation_cache_id_seq'::regclass);


--
-- Name: setup_move_stats id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_move_stats ALTER COLUMN id SET DEFAULT nextval('public.setup_move_stats_id_seq'::regclass);


--
-- Name: setup_outcome_backtest id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_outcome_backtest ALTER COLUMN id SET DEFAULT nextval('public.setup_outcome_backtest_id_seq'::regclass);


--
-- Name: setup_types id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_types ALTER COLUMN id SET DEFAULT nextval('public.setup_types_id_seq'::regclass);


--
-- Name: sierra_chart_reconciliation_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sierra_chart_reconciliation_log ALTER COLUMN id SET DEFAULT nextval('public.sierra_chart_reconciliation_log_id_seq'::regclass);


--
-- Name: statbook_outlook id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.statbook_outlook ALTER COLUMN id SET DEFAULT nextval('public.statbook_outlook_id_seq'::regclass);


--
-- Name: table_growth id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.table_growth ALTER COLUMN id SET DEFAULT nextval('public.table_growth_id_seq'::regclass);


--
-- Name: trade_annotations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_annotations ALTER COLUMN id SET DEFAULT nextval('public.trade_annotations_id_seq'::regclass);


--
-- Name: trade_feedback id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_feedback ALTER COLUMN id SET DEFAULT nextval('public.trade_feedback_id_seq'::regclass);


--
-- Name: trade_timeline_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_timeline_events ALTER COLUMN id SET DEFAULT nextval('public.trade_timeline_events_id_seq'::regclass);


--
-- Name: trades id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trades ALTER COLUMN id SET DEFAULT nextval('public.trades_id_seq'::regclass);


--
-- Name: trading_sessions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trading_sessions ALTER COLUMN id SET DEFAULT nextval('public.trading_sessions_id_seq'::regclass);


--
-- Name: tripwire_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tripwire_events ALTER COLUMN id SET DEFAULT nextval('public.tripwire_events_id_seq'::regclass);


--
-- Name: turn_signal_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.turn_signal_events ALTER COLUMN id SET DEFAULT nextval('public.turn_signal_events_id_seq'::regclass);


--
-- Name: user_regime_calls id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_regime_calls ALTER COLUMN id SET DEFAULT nextval('public.user_regime_calls_id_seq'::regclass);


--
-- Name: vacuum_live_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_live_events ALTER COLUMN id SET DEFAULT nextval('public.vacuum_live_events_id_seq'::regclass);


--
-- Name: vacuum_roc3_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_roc3_events ALTER COLUMN id SET DEFAULT nextval('public.vacuum_roc3_events_id_seq'::regclass);


--
-- Name: value_area_regime_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.value_area_regime_snapshots ALTER COLUMN id SET DEFAULT nextval('public.value_area_regime_snapshots_id_seq'::regclass);


--
-- Name: vol_backtest_cache id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_backtest_cache ALTER COLUMN id SET DEFAULT nextval('public.vol_backtest_cache_id_seq'::regclass);


--
-- Name: vol_clock_shadow_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_clock_shadow_events ALTER COLUMN id SET DEFAULT nextval('public.vol_clock_shadow_events_id_seq'::regclass);


--
-- Name: vol_control_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_control_events ALTER COLUMN id SET DEFAULT nextval('public.vol_control_events_id_seq'::regclass);


--
-- Name: weekly_assessments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_assessments ALTER COLUMN id SET DEFAULT nextval('public.weekly_assessments_id_seq'::regclass);


--
-- Name: weekly_ib_structure id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_ib_structure ALTER COLUMN id SET DEFAULT nextval('public.weekly_ib_structure_id_seq'::regclass);


--
-- Name: account_settings account_settings_account_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_settings
    ADD CONSTRAINT account_settings_account_id_key UNIQUE (account_id);


--
-- Name: account_settings account_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_settings
    ADD CONSTRAINT account_settings_pkey PRIMARY KEY (id);


--
-- Name: acd_backtest_results acd_backtest_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_backtest_results
    ADD CONSTRAINT acd_backtest_results_pkey PRIMARY KEY (id);


--
-- Name: acd_daily_log acd_daily_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_daily_log
    ADD CONSTRAINT acd_daily_log_pkey PRIMARY KEY (id);


--
-- Name: acd_daily_log acd_daily_log_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_daily_log
    ADD CONSTRAINT acd_daily_log_trade_date_key UNIQUE (trade_date);


--
-- Name: acd_monthly_pivot acd_monthly_pivot_month_year_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_monthly_pivot
    ADD CONSTRAINT acd_monthly_pivot_month_year_key UNIQUE (month_year);


--
-- Name: acd_monthly_pivot acd_monthly_pivot_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_monthly_pivot
    ADD CONSTRAINT acd_monthly_pivot_pkey PRIMARY KEY (id);


--
-- Name: acd_setup_events acd_setup_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_setup_events
    ADD CONSTRAINT acd_setup_events_pkey PRIMARY KEY (id);


--
-- Name: acd_setup_events acd_setup_events_trade_date_setup_type_fired_time_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_setup_events
    ADD CONSTRAINT acd_setup_events_trade_date_setup_type_fired_time_key UNIQUE (trade_date, setup_type, fired_time);


--
-- Name: acd_weekly_log acd_weekly_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_weekly_log
    ADD CONSTRAINT acd_weekly_log_pkey PRIMARY KEY (id);


--
-- Name: acd_weekly_log acd_weekly_log_week_start_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.acd_weekly_log
    ADD CONSTRAINT acd_weekly_log_week_start_key UNIQUE (week_start);


--
-- Name: active_setups_backfill_resolution_bar_time_backup_20260820 active_setups_backfill_resolution_bar_time_backup_20260820_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups_backfill_resolution_bar_time_backup_20260820
    ADD CONSTRAINT active_setups_backfill_resolution_bar_time_backup_20260820_pkey PRIMARY KEY (id);


--
-- Name: active_setups active_setups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups
    ADD CONSTRAINT active_setups_pkey PRIMARY KEY (id);


--
-- Name: active_setups_resolution_bar_time_backup_20260727 active_setups_resolution_bar_time_backup_20260727_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups_resolution_bar_time_backup_20260727
    ADD CONSTRAINT active_setups_resolution_bar_time_backup_20260727_pkey PRIMARY KEY (id);


--
-- Name: active_setups_resolved_at_tz_bug_backup_20260727 active_setups_resolved_at_tz_bug_backup_20260727_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups_resolved_at_tz_bug_backup_20260727
    ADD CONSTRAINT active_setups_resolved_at_tz_bug_backup_20260727_pkey PRIMARY KEY (id);


--
-- Name: active_setups_stale_levels_flag_backup_20261027 active_setups_stale_levels_flag_backup_20261027_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_setups_stale_levels_flag_backup_20261027
    ADD CONSTRAINT active_setups_stale_levels_flag_backup_20261027_pkey PRIMARY KEY (id);


--
-- Name: ai_cost_log ai_cost_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_cost_log
    ADD CONSTRAINT ai_cost_log_pkey PRIMARY KEY (id);


--
-- Name: amt_daily_state amt_daily_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_daily_state
    ADD CONSTRAINT amt_daily_state_pkey PRIMARY KEY (trade_date);


--
-- Name: amt_tell_alarms amt_tell_alarms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_alarms
    ADD CONSTRAINT amt_tell_alarms_pkey PRIMARY KEY (id);


--
-- Name: amt_tell_flip_tags amt_tell_flip_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_flip_tags
    ADD CONSTRAINT amt_tell_flip_tags_pkey PRIMARY KEY (tell_trade_id);


--
-- Name: amt_tell_session_stats amt_tell_session_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_session_stats
    ADD CONSTRAINT amt_tell_session_stats_pkey PRIMARY KEY (trade_date, bar_rule);


--
-- Name: amt_tell_sessions amt_tell_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_sessions
    ADD CONSTRAINT amt_tell_sessions_pkey PRIMARY KEY (trade_date, bar_rule);


--
-- Name: amt_tell_trades amt_tell_trades_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_trades
    ADD CONSTRAINT amt_tell_trades_pkey PRIMARY KEY (id);


--
-- Name: amt_tell_trades amt_tell_trades_uq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.amt_tell_trades
    ADD CONSTRAINT amt_tell_trades_uq UNIQUE (trade_date, bar_rule, book, sig_idx);


--
-- Name: argon_vacuum_shadow_alarms argon_vacuum_shadow_alarms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow_alarms
    ADD CONSTRAINT argon_vacuum_shadow_alarms_pkey PRIMARY KEY (id);


--
-- Name: argon_vacuum_shadow argon_vacuum_shadow_arm_trade_date_bar_idx_direction_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow
    ADD CONSTRAINT argon_vacuum_shadow_arm_trade_date_bar_idx_direction_key UNIQUE (arm, trade_date, bar_idx, direction);


--
-- Name: argon_vacuum_shadow argon_vacuum_shadow_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow
    ADD CONSTRAINT argon_vacuum_shadow_pkey PRIMARY KEY (id);


--
-- Name: argon_vacuum_shadow_sessions argon_vacuum_shadow_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.argon_vacuum_shadow_sessions
    ADD CONSTRAINT argon_vacuum_shadow_sessions_pkey PRIMARY KEY (trade_date);


--
-- Name: auction_history auction_history_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_history
    ADD CONSTRAINT auction_history_date_key UNIQUE (date);


--
-- Name: auction_history auction_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_history
    ADD CONSTRAINT auction_history_pkey PRIMARY KEY (id);


--
-- Name: auction_reads auction_reads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_reads
    ADD CONSTRAINT auction_reads_pkey PRIMARY KEY (id);


--
-- Name: auction_reads auction_reads_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auction_reads
    ADD CONSTRAINT auction_reads_trade_date_key UNIQUE (trade_date);


--
-- Name: break_run_events break_run_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_events
    ADD CONSTRAINT break_run_events_pkey PRIMARY KEY (id);


--
-- Name: break_run_events break_run_events_root_trade_date_range_kind_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_events
    ADD CONSTRAINT break_run_events_root_trade_date_range_kind_key UNIQUE (root, trade_date, range_kind);


--
-- Name: break_run_forward break_run_forward_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_forward
    ADD CONSTRAINT break_run_forward_pkey PRIMARY KEY (id);


--
-- Name: break_run_forward break_run_forward_root_trade_date_cell_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.break_run_forward
    ADD CONSTRAINT break_run_forward_root_trade_date_cell_key UNIQUE (root, trade_date, cell);


--
-- Name: capitulation_exit_shadow capitulation_exit_shadow_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.capitulation_exit_shadow
    ADD CONSTRAINT capitulation_exit_shadow_pkey PRIMARY KEY (setup_id);


--
-- Name: combo_stats combo_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.combo_stats
    ADD CONSTRAINT combo_stats_pkey PRIMARY KEY (combo_id);


--
-- Name: condition_memory condition_memory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.condition_memory
    ADD CONSTRAINT condition_memory_pkey PRIMARY KEY (id);


--
-- Name: condition_memory condition_memory_structural_state_nl30_bucket_opening_call__key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.condition_memory
    ADD CONSTRAINT condition_memory_structural_state_nl30_bucket_opening_call__key UNIQUE (structural_state, nl30_bucket, opening_call, a_signal_quality, confluence_bucket, counter_trend);


--
-- Name: crude_api_events crude_api_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crude_api_events
    ADD CONSTRAINT crude_api_events_pkey PRIMARY KEY (id);


--
-- Name: crude_api_events crude_api_events_root_trade_date_attempt_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crude_api_events
    ADD CONSTRAINT crude_api_events_root_trade_date_attempt_key UNIQUE (root, trade_date, attempt);


--
-- Name: custom_field_definitions custom_field_definitions_field_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_field_definitions
    ADD CONSTRAINT custom_field_definitions_field_name_key UNIQUE (field_name);


--
-- Name: custom_field_definitions custom_field_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_field_definitions
    ADD CONSTRAINT custom_field_definitions_pkey PRIMARY KEY (id);


--
-- Name: daily_ai_reviews daily_ai_reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_ai_reviews
    ADD CONSTRAINT daily_ai_reviews_pkey PRIMARY KEY (id);


--
-- Name: daily_ai_reviews daily_ai_reviews_review_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_ai_reviews
    ADD CONSTRAINT daily_ai_reviews_review_date_key UNIQUE (review_date);


--
-- Name: daily_charts daily_charts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_charts
    ADD CONSTRAINT daily_charts_pkey PRIMARY KEY (log_date);


--
-- Name: daily_coaching daily_coaching_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_coaching
    ADD CONSTRAINT daily_coaching_pkey PRIMARY KEY (id);


--
-- Name: daily_coaching daily_coaching_session_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_coaching
    ADD CONSTRAINT daily_coaching_session_date_key UNIQUE (session_date);


--
-- Name: daily_logs daily_logs_log_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_logs
    ADD CONSTRAINT daily_logs_log_date_key UNIQUE (log_date);


--
-- Name: daily_logs daily_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_logs
    ADD CONSTRAINT daily_logs_pkey PRIMARY KEY (id);


--
-- Name: daily_performance_log daily_performance_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_performance_log
    ADD CONSTRAINT daily_performance_log_pkey PRIMARY KEY (id);


--
-- Name: daily_performance_log daily_performance_log_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_performance_log
    ADD CONSTRAINT daily_performance_log_trade_date_key UNIQUE (trade_date);


--
-- Name: daily_rth_stats daily_rth_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_rth_stats
    ADD CONSTRAINT daily_rth_stats_pkey PRIMARY KEY (trade_date);


--
-- Name: day_regime_log day_regime_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_regime_log
    ADD CONSTRAINT day_regime_log_pkey PRIMARY KEY (trade_date);


--
-- Name: day_state_log day_state_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_state_log
    ADD CONSTRAINT day_state_log_pkey PRIMARY KEY (id);


--
-- Name: day_state_log day_state_log_uq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_state_log
    ADD CONSTRAINT day_state_log_uq UNIQUE (kind, session_key, bar_time, state);


--
-- Name: daytype_accuracy_log daytype_accuracy_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daytype_accuracy_log
    ADD CONSTRAINT daytype_accuracy_log_pkey PRIMARY KEY (id);


--
-- Name: daytype_accuracy_log daytype_accuracy_log_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daytype_accuracy_log
    ADD CONSTRAINT daytype_accuracy_log_trade_date_key UNIQUE (trade_date);


--
-- Name: defended_break_tags defended_break_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.defended_break_tags
    ADD CONSTRAINT defended_break_tags_pkey PRIMARY KEY (source_id);


--
-- Name: developing_value_log developing_value_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.developing_value_log
    ADD CONSTRAINT developing_value_log_pkey PRIMARY KEY (id);


--
-- Name: developing_value_log developing_value_log_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.developing_value_log
    ADD CONSTRAINT developing_value_log_trade_date_key UNIQUE (trade_date);


--
-- Name: dll_daily_events dll_daily_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dll_daily_events
    ADD CONSTRAINT dll_daily_events_pkey PRIMARY KEY (account_id, log_date);


--
-- Name: dynamic_edges_mining dynamic_edges_mining_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dynamic_edges_mining
    ADD CONSTRAINT dynamic_edges_mining_pkey PRIMARY KEY (id);


--
-- Name: edge_test_days edge_test_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.edge_test_days
    ADD CONSTRAINT edge_test_days_pkey PRIMARY KEY (root, trade_date);


--
-- Name: edge_test_log edge_test_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.edge_test_log
    ADD CONSTRAINT edge_test_log_pkey PRIMARY KEY (id);


--
-- Name: edge_test_log edge_test_log_root_trade_date_kind_side_event_num_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.edge_test_log
    ADD CONSTRAINT edge_test_log_root_trade_date_kind_side_event_num_key UNIQUE (root, trade_date, kind, side, event, num);


--
-- Name: engine_reads engine_reads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.engine_reads
    ADD CONSTRAINT engine_reads_pkey PRIMARY KEY (id);


--
-- Name: engine_reads engine_reads_trade_date_read_type_signal_value_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.engine_reads
    ADD CONSTRAINT engine_reads_trade_date_read_type_signal_value_key UNIQUE (trade_date, read_type, signal_value);


--
-- Name: entry_drift_guard_log entry_drift_guard_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entry_drift_guard_log
    ADD CONSTRAINT entry_drift_guard_log_pkey PRIMARY KEY (id);


--
-- Name: es_front_calendar es_front_calendar_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.es_front_calendar
    ADD CONSTRAINT es_front_calendar_pkey PRIMARY KEY (trade_date);


--
-- Name: event_calendar event_calendar_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_calendar
    ADD CONSTRAINT event_calendar_pkey PRIMARY KEY (event_date, event_type);


--
-- Name: event_window_profile event_window_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_window_profile
    ADD CONSTRAINT event_window_profile_pkey PRIMARY KEY (id);


--
-- Name: expiry_week_events expiry_week_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.expiry_week_events
    ADD CONSTRAINT expiry_week_events_pkey PRIMARY KEY (id);


--
-- Name: expiry_week_events expiry_week_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.expiry_week_events
    ADD CONSTRAINT expiry_week_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: fire_sim_outcomes fire_sim_outcomes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_sim_outcomes
    ADD CONSTRAINT fire_sim_outcomes_pkey PRIMARY KEY (setup_id, sim_version);


--
-- Name: fire_vx_tags fire_vx_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_vx_tags
    ADD CONSTRAINT fire_vx_tags_pkey PRIMARY KEY (setup_id);


--
-- Name: forecast_models forecast_models_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.forecast_models
    ADD CONSTRAINT forecast_models_pkey PRIMARY KEY (id);


--
-- Name: forecast_models forecast_models_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.forecast_models
    ADD CONSTRAINT forecast_models_version_key UNIQUE (version);


--
-- Name: forecast_points forecast_points_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.forecast_points
    ADD CONSTRAINT forecast_points_pkey PRIMARY KEY (trade_date, bar_idx);


--
-- Name: forecast_tags forecast_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.forecast_tags
    ADD CONSTRAINT forecast_tags_pkey PRIMARY KEY (kind, ref_id);


--
-- Name: gap_reversal_events gap_reversal_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gap_reversal_events
    ADD CONSTRAINT gap_reversal_events_pkey PRIMARY KEY (id);


--
-- Name: gap_reversal_events gap_reversal_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gap_reversal_events
    ADD CONSTRAINT gap_reversal_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: gated_candidates gated_candidates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gated_candidates
    ADD CONSTRAINT gated_candidates_pkey PRIMARY KEY (id);


--
-- Name: gold_auction_events gold_auction_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_auction_events
    ADD CONSTRAINT gold_auction_events_pkey PRIMARY KEY (id);


--
-- Name: gold_auction_events gold_auction_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_auction_events
    ADD CONSTRAINT gold_auction_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: gold_month_events gold_month_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_month_events
    ADD CONSTRAINT gold_month_events_pkey PRIMARY KEY (id);


--
-- Name: gold_month_events gold_month_events_trade_date_level_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gold_month_events
    ADD CONSTRAINT gold_month_events_trade_date_level_name_key UNIQUE (trade_date, level_name);


--
-- Name: grind_live_days grind_live_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grind_live_days
    ADD CONSTRAINT grind_live_days_pkey PRIMARY KEY (trade_date);


--
-- Name: grind_live_events grind_live_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grind_live_events
    ADD CONSTRAINT grind_live_events_pkey PRIMARY KEY (id);


--
-- Name: grind_live_events grind_live_events_trade_date_t_sec_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grind_live_events
    ADD CONSTRAINT grind_live_events_trade_date_t_sec_key UNIQUE (trade_date, t_sec);


--
-- Name: import_log import_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_log
    ADD CONSTRAINT import_log_pkey PRIMARY KEY (id);


--
-- Name: iv_daily_history iv_daily_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.iv_daily_history
    ADD CONSTRAINT iv_daily_history_pkey PRIMARY KEY (trade_date, symbol);


--
-- Name: job_timings job_timings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_timings
    ADD CONSTRAINT job_timings_pkey PRIMARY KEY (id);


--
-- Name: lab_trials lab_trials_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lab_trials
    ADD CONSTRAINT lab_trials_pkey PRIMARY KEY (id);


--
-- Name: learning_digest_events learning_digest_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.learning_digest_events
    ADD CONSTRAINT learning_digest_events_pkey PRIMARY KEY (id);


--
-- Name: level_confluence_tags level_confluence_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_confluence_tags
    ADD CONSTRAINT level_confluence_tags_pkey PRIMARY KEY (setup, source_id);


--
-- Name: level_prices_cmp_stored level_prices_cmp_stored_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_prices_cmp_stored
    ADD CONSTRAINT level_prices_cmp_stored_pkey PRIMARY KEY (trade_date, level_name);


--
-- Name: level_prices_cmp_tick level_prices_cmp_tick_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_prices_cmp_tick
    ADD CONSTRAINT level_prices_cmp_tick_pkey PRIMARY KEY (trade_date, level_name);


--
-- Name: level_prices level_prices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_prices
    ADD CONSTRAINT level_prices_pkey PRIMARY KEY (trade_date, level_name);


--
-- Name: level_regime_performance level_regime_performance_level_name_vol_regime_dir_regime_r_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_regime_performance
    ADD CONSTRAINT level_regime_performance_level_name_vol_regime_dir_regime_r_key UNIQUE (level_name, vol_regime, dir_regime, range_regime);


--
-- Name: level_regime_performance level_regime_performance_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_regime_performance
    ADD CONSTRAINT level_regime_performance_pkey PRIMARY KEY (id);


--
-- Name: level_touches level_touches_episode_uq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_touches
    ADD CONSTRAINT level_touches_episode_uq UNIQUE (trade_date, session, level_name, touched_at);


--
-- Name: level_touches level_touches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.level_touches
    ADD CONSTRAINT level_touches_pkey PRIMARY KEY (id);


--
-- Name: live_attestations live_attestations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_attestations
    ADD CONSTRAINT live_attestations_pkey PRIMARY KEY (id);


--
-- Name: live_attestations live_attestations_trade_date_check_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_attestations
    ADD CONSTRAINT live_attestations_trade_date_check_name_key UNIQUE (trade_date, check_name);


--
-- Name: live_reads live_reads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_reads
    ADD CONSTRAINT live_reads_pkey PRIMARY KEY (id);


--
-- Name: macro_events macro_events_event_date_event_type_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.macro_events
    ADD CONSTRAINT macro_events_event_date_event_type_key UNIQUE (event_date, event_type);


--
-- Name: macro_events macro_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.macro_events
    ADD CONSTRAINT macro_events_pkey PRIMARY KEY (id);


--
-- Name: mining_candidate_history mining_candidate_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidate_history
    ADD CONSTRAINT mining_candidate_history_pkey PRIMARY KEY (id);


--
-- Name: mining_candidates mining_candidates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidates
    ADD CONSTRAINT mining_candidates_pkey PRIMARY KEY (id);


--
-- Name: mining_candidates mining_candidates_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidates
    ADD CONSTRAINT mining_candidates_slug_key UNIQUE (slug);


--
-- Name: ml_models ml_models_model_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_models
    ADD CONSTRAINT ml_models_model_version_key UNIQUE (model_version);


--
-- Name: ml_models ml_models_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_models
    ADD CONSTRAINT ml_models_pkey PRIMARY KEY (id);


--
-- Name: ml_verdicts ml_verdicts_active_setup_id_model_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_verdicts
    ADD CONSTRAINT ml_verdicts_active_setup_id_model_version_key UNIQUE (active_setup_id, model_version);


--
-- Name: ml_verdicts ml_verdicts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_verdicts
    ADD CONSTRAINT ml_verdicts_pkey PRIMARY KEY (id);


--
-- Name: monte_carlo_runs monte_carlo_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monte_carlo_runs
    ADD CONSTRAINT monte_carlo_runs_pkey PRIMARY KEY (id);


--
-- Name: morning_briefs morning_briefs_brief_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.morning_briefs
    ADD CONSTRAINT morning_briefs_brief_date_key UNIQUE (brief_date);


--
-- Name: morning_briefs morning_briefs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.morning_briefs
    ADD CONSTRAINT morning_briefs_pkey PRIMARY KEY (id);


--
-- Name: noise_band_events noise_band_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.noise_band_events
    ADD CONSTRAINT noise_band_events_pkey PRIMARY KEY (id);


--
-- Name: noise_band_events noise_band_events_root_trade_date_check_min_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.noise_band_events
    ADD CONSTRAINT noise_band_events_root_trade_date_check_min_key UNIQUE (root, trade_date, check_min);


--
-- Name: oob_orb_events oob_orb_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oob_orb_events
    ADD CONSTRAINT oob_orb_events_pkey PRIMARY KEY (id);


--
-- Name: oob_orb_events oob_orb_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oob_orb_events
    ADD CONSTRAINT oob_orb_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: open_half_hour_events open_half_hour_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.open_half_hour_events
    ADD CONSTRAINT open_half_hour_events_pkey PRIMARY KEY (id);


--
-- Name: open_half_hour_events open_half_hour_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.open_half_hour_events
    ADD CONSTRAINT open_half_hour_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: open_half_hour_forward open_half_hour_forward_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.open_half_hour_forward
    ADD CONSTRAINT open_half_hour_forward_pkey PRIMARY KEY (root, trade_date);


--
-- Name: open_half_hour_push open_half_hour_push_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.open_half_hour_push
    ADD CONSTRAINT open_half_hour_push_pkey PRIMARY KEY (root, trade_date);


--
-- Name: order_placements_invariant_baseline order_placements_invariant_baseline_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements_invariant_baseline
    ADD CONSTRAINT order_placements_invariant_baseline_pkey PRIMARY KEY (id);


--
-- Name: order_placements order_placements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements
    ADD CONSTRAINT order_placements_pkey PRIMARY KEY (id);


--
-- Name: order_placements_updates order_placements_updates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements_updates
    ADD CONSTRAINT order_placements_updates_pkey PRIMARY KEY (id);


--
-- Name: overnight_checkpoint_stats overnight_checkpoint_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.overnight_checkpoint_stats
    ADD CONSTRAINT overnight_checkpoint_stats_pkey PRIMARY KEY (trade_date, checkpoint_min);


--
-- Name: ovn_profit_lock_events ovn_profit_lock_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ovn_profit_lock_events
    ADD CONSTRAINT ovn_profit_lock_events_pkey PRIMARY KEY (id);


--
-- Name: ovn_profit_lock_state ovn_profit_lock_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ovn_profit_lock_state
    ADD CONSTRAINT ovn_profit_lock_state_pkey PRIMARY KEY (setup_id);


--
-- Name: pattern_discoveries pattern_discoveries_pattern_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_discoveries
    ADD CONSTRAINT pattern_discoveries_pattern_key_key UNIQUE (pattern_key);


--
-- Name: pattern_discoveries pattern_discoveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_discoveries
    ADD CONSTRAINT pattern_discoveries_pkey PRIMARY KEY (id);


--
-- Name: pattern_stats pattern_stats_calculated_date_lookback_days_structural_stat_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_stats
    ADD CONSTRAINT pattern_stats_calculated_date_lookback_days_structural_stat_key UNIQUE (calculated_date, lookback_days, structural_state);


--
-- Name: pattern_stats pattern_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pattern_stats
    ADD CONSTRAINT pattern_stats_pkey PRIMARY KEY (id);


--
-- Name: payrolls_am_events payrolls_am_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payrolls_am_events
    ADD CONSTRAINT payrolls_am_events_pkey PRIMARY KEY (id);


--
-- Name: payrolls_am_events payrolls_am_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payrolls_am_events
    ADD CONSTRAINT payrolls_am_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: perf_snapshots perf_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.perf_snapshots
    ADD CONSTRAINT perf_snapshots_pkey PRIMARY KEY (id);


--
-- Name: performance_audit performance_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_audit
    ADD CONSTRAINT performance_audit_pkey PRIMARY KEY (id);


--
-- Name: performance_audit performance_audit_run_date_window_days_signal_type_signal_n_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_audit
    ADD CONSTRAINT performance_audit_run_date_window_days_signal_type_signal_n_key UNIQUE (run_date, window_days, signal_type, signal_name);


--
-- Name: phase_change_alerts phase_change_alerts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.phase_change_alerts
    ADD CONSTRAINT phase_change_alerts_pkey PRIMARY KEY (id);


--
-- Name: phase_change_backtest_results phase_change_backtest_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.phase_change_backtest_results
    ADD CONSTRAINT phase_change_backtest_results_pkey PRIMARY KEY (id);


--
-- Name: playbook_conversations playbook_conversations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_conversations
    ADD CONSTRAINT playbook_conversations_pkey PRIMARY KEY (id);


--
-- Name: post_loss_cooldowns post_loss_cooldowns_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.post_loss_cooldowns
    ADD CONSTRAINT post_loss_cooldowns_pkey PRIMARY KEY (id);


--
-- Name: premarket_walkthroughs premarket_walkthroughs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.premarket_walkthroughs
    ADD CONSTRAINT premarket_walkthroughs_pkey PRIMARY KEY (id);


--
-- Name: premarket_walkthroughs premarket_walkthroughs_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.premarket_walkthroughs
    ADD CONSTRAINT premarket_walkthroughs_trade_date_key UNIQUE (trade_date);


--
-- Name: price_bar_ingests price_bar_ingests_filename_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bar_ingests
    ADD CONSTRAINT price_bar_ingests_filename_key UNIQUE (filename);


--
-- Name: price_bar_ingests price_bar_ingests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bar_ingests
    ADD CONSTRAINT price_bar_ingests_pkey PRIMARY KEY (id);


--
-- Name: price_bars price_bars_new_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars
    ADD CONSTRAINT price_bars_new_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2022_12 price_bars_2022_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2022_12
    ADD CONSTRAINT price_bars_2022_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_01 price_bars_2023_01_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_01
    ADD CONSTRAINT price_bars_2023_01_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_02 price_bars_2023_02_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_02
    ADD CONSTRAINT price_bars_2023_02_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_03 price_bars_2023_03_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_03
    ADD CONSTRAINT price_bars_2023_03_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_04 price_bars_2023_04_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_04
    ADD CONSTRAINT price_bars_2023_04_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_05 price_bars_2023_05_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_05
    ADD CONSTRAINT price_bars_2023_05_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_06 price_bars_2023_06_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_06
    ADD CONSTRAINT price_bars_2023_06_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_07 price_bars_2023_07_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_07
    ADD CONSTRAINT price_bars_2023_07_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_08 price_bars_2023_08_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_08
    ADD CONSTRAINT price_bars_2023_08_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_09 price_bars_2023_09_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_09
    ADD CONSTRAINT price_bars_2023_09_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_10 price_bars_2023_10_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_10
    ADD CONSTRAINT price_bars_2023_10_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_11 price_bars_2023_11_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_11
    ADD CONSTRAINT price_bars_2023_11_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2023_12 price_bars_2023_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2023_12
    ADD CONSTRAINT price_bars_2023_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_01 price_bars_2024_01_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_01
    ADD CONSTRAINT price_bars_2024_01_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_02 price_bars_2024_02_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_02
    ADD CONSTRAINT price_bars_2024_02_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_03 price_bars_2024_03_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_03
    ADD CONSTRAINT price_bars_2024_03_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_04 price_bars_2024_04_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_04
    ADD CONSTRAINT price_bars_2024_04_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_05 price_bars_2024_05_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_05
    ADD CONSTRAINT price_bars_2024_05_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_06 price_bars_2024_06_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_06
    ADD CONSTRAINT price_bars_2024_06_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_07 price_bars_2024_07_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_07
    ADD CONSTRAINT price_bars_2024_07_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_08 price_bars_2024_08_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_08
    ADD CONSTRAINT price_bars_2024_08_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_09 price_bars_2024_09_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_09
    ADD CONSTRAINT price_bars_2024_09_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_10 price_bars_2024_10_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_10
    ADD CONSTRAINT price_bars_2024_10_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_11 price_bars_2024_11_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_11
    ADD CONSTRAINT price_bars_2024_11_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2024_12 price_bars_2024_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2024_12
    ADD CONSTRAINT price_bars_2024_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_01 price_bars_2025_01_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_01
    ADD CONSTRAINT price_bars_2025_01_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_02 price_bars_2025_02_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_02
    ADD CONSTRAINT price_bars_2025_02_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_03 price_bars_2025_03_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_03
    ADD CONSTRAINT price_bars_2025_03_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_04 price_bars_2025_04_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_04
    ADD CONSTRAINT price_bars_2025_04_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_05 price_bars_2025_05_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_05
    ADD CONSTRAINT price_bars_2025_05_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_06 price_bars_2025_06_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_06
    ADD CONSTRAINT price_bars_2025_06_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_07 price_bars_2025_07_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_07
    ADD CONSTRAINT price_bars_2025_07_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_08 price_bars_2025_08_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_08
    ADD CONSTRAINT price_bars_2025_08_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_09 price_bars_2025_09_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_09
    ADD CONSTRAINT price_bars_2025_09_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_10 price_bars_2025_10_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_10
    ADD CONSTRAINT price_bars_2025_10_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_11 price_bars_2025_11_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_11
    ADD CONSTRAINT price_bars_2025_11_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2025_12 price_bars_2025_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2025_12
    ADD CONSTRAINT price_bars_2025_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_01 price_bars_2026_01_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_01
    ADD CONSTRAINT price_bars_2026_01_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_02 price_bars_2026_02_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_02
    ADD CONSTRAINT price_bars_2026_02_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_03 price_bars_2026_03_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_03
    ADD CONSTRAINT price_bars_2026_03_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_04 price_bars_2026_04_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_04
    ADD CONSTRAINT price_bars_2026_04_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_05 price_bars_2026_05_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_05
    ADD CONSTRAINT price_bars_2026_05_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_06 price_bars_2026_06_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_06
    ADD CONSTRAINT price_bars_2026_06_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_07 price_bars_2026_07_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_07
    ADD CONSTRAINT price_bars_2026_07_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_08 price_bars_2026_08_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_08
    ADD CONSTRAINT price_bars_2026_08_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_09 price_bars_2026_09_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_09
    ADD CONSTRAINT price_bars_2026_09_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_10 price_bars_2026_10_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_10
    ADD CONSTRAINT price_bars_2026_10_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_11 price_bars_2026_11_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_11
    ADD CONSTRAINT price_bars_2026_11_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2026_12 price_bars_2026_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2026_12
    ADD CONSTRAINT price_bars_2026_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_01 price_bars_2027_01_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_01
    ADD CONSTRAINT price_bars_2027_01_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_02 price_bars_2027_02_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_02
    ADD CONSTRAINT price_bars_2027_02_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_03 price_bars_2027_03_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_03
    ADD CONSTRAINT price_bars_2027_03_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_04 price_bars_2027_04_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_04
    ADD CONSTRAINT price_bars_2027_04_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_05 price_bars_2027_05_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_05
    ADD CONSTRAINT price_bars_2027_05_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_06 price_bars_2027_06_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_06
    ADD CONSTRAINT price_bars_2027_06_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_07 price_bars_2027_07_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_07
    ADD CONSTRAINT price_bars_2027_07_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_08 price_bars_2027_08_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_08
    ADD CONSTRAINT price_bars_2027_08_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_09 price_bars_2027_09_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_09
    ADD CONSTRAINT price_bars_2027_09_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_10 price_bars_2027_10_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_10
    ADD CONSTRAINT price_bars_2027_10_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_11 price_bars_2027_11_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_11
    ADD CONSTRAINT price_bars_2027_11_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_2027_12 price_bars_2027_12_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_2027_12
    ADD CONSTRAINT price_bars_2027_12_pkey PRIMARY KEY (contract, ts);


--
-- Name: price_bars_contract_calendar price_bars_contract_calendar_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_contract_calendar
    ADD CONSTRAINT price_bars_contract_calendar_pkey PRIMARY KEY (symbol, trade_date);


--
-- Name: price_bars_es price_bars_es_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_bars_es
    ADD CONSTRAINT price_bars_es_pkey PRIMARY KEY (contract, ts);


--
-- Name: process_log process_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.process_log
    ADD CONSTRAINT process_log_pkey PRIMARY KEY (id);


--
-- Name: profit_lock_config profit_lock_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profit_lock_config
    ADD CONSTRAINT profit_lock_config_pkey PRIMARY KEY (id);


--
-- Name: profit_lock_events profit_lock_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profit_lock_events
    ADD CONSTRAINT profit_lock_events_pkey PRIMARY KEY (id);


--
-- Name: quiet_wakeup_days quiet_wakeup_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quiet_wakeup_days
    ADD CONSTRAINT quiet_wakeup_days_pkey PRIMARY KEY (trade_date);


--
-- Name: quiet_wakeup_events quiet_wakeup_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quiet_wakeup_events
    ADD CONSTRAINT quiet_wakeup_events_pkey PRIMARY KEY (id);


--
-- Name: quiet_wakeup_events quiet_wakeup_events_trade_date_part_fired_at_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quiet_wakeup_events
    ADD CONSTRAINT quiet_wakeup_events_trade_date_part_fired_at_key UNIQUE (trade_date, part, fired_at);


--
-- Name: regime_outlook regime_outlook_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.regime_outlook
    ADD CONSTRAINT regime_outlook_pkey PRIMARY KEY (trade_date);


--
-- Name: research_looks research_looks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.research_looks
    ADD CONSTRAINT research_looks_pkey PRIMARY KEY (id);


--
-- Name: research_looks research_looks_ref_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.research_looks
    ADD CONSTRAINT research_looks_ref_key UNIQUE (ref);


--
-- Name: retail_eve_events retail_eve_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.retail_eve_events
    ADD CONSTRAINT retail_eve_events_pkey PRIMARY KEY (id);


--
-- Name: retail_eve_events retail_eve_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.retail_eve_events
    ADD CONSTRAINT retail_eve_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: risk_settings risk_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.risk_settings
    ADD CONSTRAINT risk_settings_pkey PRIMARY KEY (id);


--
-- Name: rotation_events rotation_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rotation_events
    ADD CONSTRAINT rotation_events_pkey PRIMARY KEY (id);


--
-- Name: rotation_events rotation_events_symbol_session_trade_date_pivot_ts_pivot_ty_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rotation_events
    ADD CONSTRAINT rotation_events_symbol_session_trade_date_pivot_ts_pivot_ty_key UNIQUE (symbol, session, trade_date, pivot_ts, pivot_type);


--
-- Name: session_analysis session_analysis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.session_analysis
    ADD CONSTRAINT session_analysis_pkey PRIMARY KEY (id);


--
-- Name: session_analysis session_analysis_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.session_analysis
    ADD CONSTRAINT session_analysis_trade_date_key UNIQUE (trade_date);


--
-- Name: session_patterns session_patterns_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.session_patterns
    ADD CONSTRAINT session_patterns_pkey PRIMARY KEY (id);


--
-- Name: settings_todos settings_todos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.settings_todos
    ADD CONSTRAINT settings_todos_pkey PRIMARY KEY (id);


--
-- Name: setup_correlation_cache setup_correlation_cache_bias_dir_setup_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_correlation_cache
    ADD CONSTRAINT setup_correlation_cache_bias_dir_setup_key_key UNIQUE (bias_dir, setup_key);


--
-- Name: setup_correlation_cache setup_correlation_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_correlation_cache
    ADD CONSTRAINT setup_correlation_cache_pkey PRIMARY KEY (id);


--
-- Name: setup_daytype_winrates setup_daytype_winrates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_daytype_winrates
    ADD CONSTRAINT setup_daytype_winrates_pkey PRIMARY KEY (setup_type, day_type, computed_date);


--
-- Name: setup_move_stats setup_move_stats_calculated_date_setup_type_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_move_stats
    ADD CONSTRAINT setup_move_stats_calculated_date_setup_type_key UNIQUE (calculated_date, setup_type);


--
-- Name: setup_move_stats setup_move_stats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_move_stats
    ADD CONSTRAINT setup_move_stats_pkey PRIMARY KEY (id);


--
-- Name: setup_outcome_backtest setup_outcome_backtest_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_outcome_backtest
    ADD CONSTRAINT setup_outcome_backtest_pkey PRIMARY KEY (id);


--
-- Name: setup_outcome_backtest setup_outcome_backtest_setup_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_outcome_backtest
    ADD CONSTRAINT setup_outcome_backtest_setup_id_key UNIQUE (setup_id);


--
-- Name: setup_types setup_types_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_types
    ADD CONSTRAINT setup_types_name_key UNIQUE (name);


--
-- Name: setup_types setup_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_types
    ADD CONSTRAINT setup_types_pkey PRIMARY KEY (id);


--
-- Name: sierra_chart_reconciliation_log sierra_chart_reconciliation_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sierra_chart_reconciliation_log
    ADD CONSTRAINT sierra_chart_reconciliation_log_pkey PRIMARY KEY (id);


--
-- Name: statbook_outlook statbook_outlook_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.statbook_outlook
    ADD CONSTRAINT statbook_outlook_pkey PRIMARY KEY (id);


--
-- Name: statbook_outlook statbook_outlook_root_trade_date_checkpoint_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.statbook_outlook
    ADD CONSTRAINT statbook_outlook_root_trade_date_checkpoint_key UNIQUE (root, trade_date, checkpoint);


--
-- Name: structure_model_rows structure_model_rows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.structure_model_rows
    ADD CONSTRAINT structure_model_rows_pkey PRIMARY KEY (trade_date, decision_min);


--
-- Name: swing10_fade_tags swing10_fade_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swing10_fade_tags
    ADD CONSTRAINT swing10_fade_tags_pkey PRIMARY KEY (setup_id);


--
-- Name: table_growth table_growth_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.table_growth
    ADD CONSTRAINT table_growth_pkey PRIMARY KEY (id);


--
-- Name: tell_context_fires tell_context_fires_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tell_context_fires
    ADD CONSTRAINT tell_context_fires_pkey PRIMARY KEY (tell_trade_id);


--
-- Name: tell_flow_calls tell_flow_calls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tell_flow_calls
    ADD CONSTRAINT tell_flow_calls_pkey PRIMARY KEY (tell_id);


--
-- Name: tell_shadow_trades tell_shadow_trades_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tell_shadow_trades
    ADD CONSTRAINT tell_shadow_trades_pkey PRIMARY KEY (tell_trade_id, book);


--
-- Name: tell_watcher_states tell_watcher_states_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tell_watcher_states
    ADD CONSTRAINT tell_watcher_states_pkey PRIMARY KEY (trade_date, bar_idx);


--
-- Name: trade_annotations trade_annotations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_annotations
    ADD CONSTRAINT trade_annotations_pkey PRIMARY KEY (id);


--
-- Name: trade_feedback trade_feedback_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_feedback
    ADD CONSTRAINT trade_feedback_pkey PRIMARY KEY (id);


--
-- Name: trade_feedback trade_feedback_trade_date_setup_type_setup_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_feedback
    ADD CONSTRAINT trade_feedback_trade_date_setup_type_setup_id_key UNIQUE (trade_date, setup_type, setup_id);


--
-- Name: trade_timeline_events trade_timeline_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_timeline_events
    ADD CONSTRAINT trade_timeline_events_pkey PRIMARY KEY (id);


--
-- Name: trade_timeline_events trade_timeline_events_setup_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_timeline_events
    ADD CONSTRAINT trade_timeline_events_setup_id_key UNIQUE (setup_id);


--
-- Name: trades trades_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trades
    ADD CONSTRAINT trades_pkey PRIMARY KEY (id);


--
-- Name: trading_sessions trading_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trading_sessions
    ADD CONSTRAINT trading_sessions_pkey PRIMARY KEY (id);


--
-- Name: tripwire_events tripwire_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tripwire_events
    ADD CONSTRAINT tripwire_events_pkey PRIMARY KEY (id);


--
-- Name: tripwire_events tripwire_events_trade_date_level_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tripwire_events
    ADD CONSTRAINT tripwire_events_trade_date_level_key UNIQUE (trade_date, level);


--
-- Name: turn_signal_events turn_signal_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.turn_signal_events
    ADD CONSTRAINT turn_signal_events_pkey PRIMARY KEY (id);


--
-- Name: turn_signal_events turn_signal_events_uq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.turn_signal_events
    ADD CONSTRAINT turn_signal_events_uq UNIQUE (trade_date, track, bar_idx, kind, direction);


--
-- Name: dynamic_edges_mining uniq_edge_run; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dynamic_edges_mining
    ADD CONSTRAINT uniq_edge_run UNIQUE (setup_type, dimension, segment, run_date);


--
-- Name: user_regime_calls user_regime_calls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_regime_calls
    ADD CONSTRAINT user_regime_calls_pkey PRIMARY KEY (id);


--
-- Name: vacuum_forward_labels vacuum_forward_labels_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_forward_labels
    ADD CONSTRAINT vacuum_forward_labels_pkey PRIMARY KEY (event_id);


--
-- Name: vacuum_live_events vacuum_live_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_live_events
    ADD CONSTRAINT vacuum_live_events_pkey PRIMARY KEY (id);


--
-- Name: vacuum_live_events vacuum_live_events_trade_date_track_bar_idx_direction_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_live_events
    ADD CONSTRAINT vacuum_live_events_trade_date_track_bar_idx_direction_key UNIQUE (trade_date, track, bar_idx, direction);


--
-- Name: vacuum_roc3_events vacuum_roc3_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_roc3_events
    ADD CONSTRAINT vacuum_roc3_events_pkey PRIMARY KEY (id);


--
-- Name: vacuum_roc3_events vacuum_roc3_events_trade_date_track_bar_idx_direction_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_roc3_events
    ADD CONSTRAINT vacuum_roc3_events_trade_date_track_bar_idx_direction_key UNIQUE (trade_date, track, bar_idx, direction);


--
-- Name: value_area_regime_snapshots value_area_regime_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.value_area_regime_snapshots
    ADD CONSTRAINT value_area_regime_snapshots_pkey PRIMARY KEY (id);


--
-- Name: value_area_regime_snapshots value_area_regime_snapshots_snapshot_date_lookback_days_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.value_area_regime_snapshots
    ADD CONSTRAINT value_area_regime_snapshots_snapshot_date_lookback_days_key UNIQUE (snapshot_date, lookback_days);


--
-- Name: vol_backtest_cache vol_backtest_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_backtest_cache
    ADD CONSTRAINT vol_backtest_cache_pkey PRIMARY KEY (id);


--
-- Name: vol_clock_shadow_events vol_clock_shadow_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_clock_shadow_events
    ADD CONSTRAINT vol_clock_shadow_events_pkey PRIMARY KEY (id);


--
-- Name: vol_control_events vol_control_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_control_events
    ADD CONSTRAINT vol_control_events_pkey PRIMARY KEY (id);


--
-- Name: vol_control_events vol_control_events_root_trade_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_control_events
    ADD CONSTRAINT vol_control_events_root_trade_date_key UNIQUE (root, trade_date);


--
-- Name: volume_at_price_30m_ba_days volume_at_price_30m_ba_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_30m_ba_days
    ADD CONSTRAINT volume_at_price_30m_ba_days_pkey PRIMARY KEY (trade_date);


--
-- Name: volume_at_price_30m_ba volume_at_price_30m_ba_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_30m_ba
    ADD CONSTRAINT volume_at_price_30m_ba_pkey PRIMARY KEY (bar_start, price);


--
-- Name: volume_at_price_30m_days volume_at_price_30m_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_30m_days
    ADD CONSTRAINT volume_at_price_30m_days_pkey PRIMARY KEY (trade_date);


--
-- Name: volume_at_price_30m volume_at_price_30m_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_30m
    ADD CONSTRAINT volume_at_price_30m_pkey PRIMARY KEY (bar_start, price);


--
-- Name: volume_at_price_daily volume_at_price_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_daily
    ADD CONSTRAINT volume_at_price_daily_pkey PRIMARY KEY (trade_date, price);


--
-- Name: volume_at_price_days volume_at_price_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.volume_at_price_days
    ADD CONSTRAINT volume_at_price_days_pkey PRIMARY KEY (trade_date);


--
-- Name: weekly_assessments weekly_assessments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_assessments
    ADD CONSTRAINT weekly_assessments_pkey PRIMARY KEY (id);


--
-- Name: weekly_assessments weekly_assessments_week_start_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_assessments
    ADD CONSTRAINT weekly_assessments_week_start_key UNIQUE (week_start);


--
-- Name: weekly_ib_structure weekly_ib_structure_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_ib_structure
    ADD CONSTRAINT weekly_ib_structure_pkey PRIMARY KEY (id);


--
-- Name: weekly_ib_structure weekly_ib_structure_week_start_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.weekly_ib_structure
    ADD CONSTRAINT weekly_ib_structure_week_start_key UNIQUE (week_start);


--
-- Name: active_setups_backfill_resolu_trade_date_setup_type_coalesc_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX active_setups_backfill_resolu_trade_date_setup_type_coalesc_idx ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (trade_date, setup_type, COALESCE(status, ''::character varying)) WHERE ((status)::text = ANY ((ARRAY['ACTIVE'::character varying, 'SHADOW'::character varying])::text[]));


--
-- Name: active_setups_backfill_resolu_trade_date_setup_type_fired_a_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX active_setups_backfill_resolu_trade_date_setup_type_fired_a_idx ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (trade_date, setup_type, fired_at);


--
-- Name: active_setups_backfill_resolution_bar_time_back_trade_date_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_backfill_resolution_bar_time_back_trade_date_idx1 ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (trade_date) WHERE ((mae_points IS NULL) AND (entry_zone_low IS NOT NULL) AND (stop_level IS NOT NULL) AND (t1_level IS NOT NULL));


--
-- Name: active_setups_backfill_resolution_bar_time_backu_trade_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_backfill_resolution_bar_time_backu_trade_date_idx ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (trade_date);


--
-- Name: active_setups_backfill_resolution_bar_time_backup_20_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_backfill_resolution_bar_time_backup_20_status_idx ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (status);


--
-- Name: active_setups_backfill_resolution_bar_time_backup__fired_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_backfill_resolution_bar_time_backup__fired_at_idx ON public.active_setups_backfill_resolution_bar_time_backup_20260820 USING btree (fired_at);


--
-- Name: active_setups_resolution_bar__trade_date_setup_type_coalesc_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX active_setups_resolution_bar__trade_date_setup_type_coalesc_idx ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (trade_date, setup_type, COALESCE(status, ''::character varying)) WHERE ((status)::text = ANY ((ARRAY['ACTIVE'::character varying, 'SHADOW'::character varying])::text[]));


--
-- Name: active_setups_resolution_bar__trade_date_setup_type_fired_a_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX active_setups_resolution_bar__trade_date_setup_type_fired_a_idx ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (trade_date, setup_type, fired_at);


--
-- Name: active_setups_resolution_bar_time_backup_20260727_fired_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_resolution_bar_time_backup_20260727_fired_at_idx ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (fired_at);


--
-- Name: active_setups_resolution_bar_time_backup_20260727_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_resolution_bar_time_backup_20260727_status_idx ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (status);


--
-- Name: active_setups_resolution_bar_time_backup_2026072_trade_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_resolution_bar_time_backup_2026072_trade_date_idx ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (trade_date);


--
-- Name: active_setups_resolution_bar_time_backup_202607_trade_date_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX active_setups_resolution_bar_time_backup_202607_trade_date_idx1 ON public.active_setups_resolution_bar_time_backup_20260727 USING btree (trade_date) WHERE ((mae_points IS NULL) AND (entry_zone_low IS NOT NULL) AND (stop_level IS NOT NULL) AND (t1_level IS NOT NULL));


--
-- Name: engine_reads_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX engine_reads_date_idx ON public.engine_reads USING btree (trade_date);


--
-- Name: engine_reads_outcome_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX engine_reads_outcome_idx ON public.engine_reads USING btree (read_type, signal_value, outcome);


--
-- Name: engine_reads_type_signal_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX engine_reads_type_signal_idx ON public.engine_reads USING btree (read_type, signal_value);


--
-- Name: idx_acd_setup_events_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_acd_setup_events_date ON public.acd_setup_events USING btree (trade_date);


--
-- Name: idx_acd_setup_events_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_acd_setup_events_type ON public.acd_setup_events USING btree (setup_type);


--
-- Name: idx_amt_daily_state_fwd; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_amt_daily_state_fwd ON public.amt_daily_state USING btree (is_forward, trade_date);


--
-- Name: idx_amt_tell_alarms_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_amt_tell_alarms_at ON public.amt_tell_alarms USING btree (at DESC);


--
-- Name: idx_amt_tell_flip_tags_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_amt_tell_flip_tags_date ON public.amt_tell_flip_tags USING btree (trade_date);


--
-- Name: idx_amt_tell_trades_active_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_amt_tell_trades_active_setup ON public.amt_tell_trades USING btree (active_setup_id) WHERE (active_setup_id IS NOT NULL);


--
-- Name: idx_amt_tell_trades_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_amt_tell_trades_date ON public.amt_tell_trades USING btree (trade_date DESC, bar_rule, book);


--
-- Name: idx_as_fired_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_fired_at ON public.active_setups USING btree (fired_at);


--
-- Name: idx_as_mae_null; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_mae_null ON public.active_setups USING btree (trade_date) WHERE ((mae_points IS NULL) AND (entry_zone_low IS NOT NULL) AND (stop_level IS NOT NULL) AND (t1_level IS NOT NULL));


--
-- Name: idx_as_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_status ON public.active_setups USING btree (status);


--
-- Name: idx_as_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_trade_date ON public.active_setups USING btree (trade_date);


--
-- Name: idx_as_unique_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_as_unique_setup ON public.active_setups USING btree (trade_date, setup_type, COALESCE(status, ''::character varying)) WHERE (((status)::text = ANY ((ARRAY['ACTIVE'::character varying, 'SHADOW'::character varying])::text[])) AND (NOT (((origin_status)::text = 'SHADOW'::text) AND (COALESCE(suppression_reason, ''::text) ~~ 'GUARD\_%'::text))));


--
-- Name: idx_as_unique_touch_instant; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_as_unique_touch_instant ON public.active_setups USING btree (trade_date, setup_type, fired_at);


--
-- Name: idx_avs_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_avs_date ON public.argon_vacuum_shadow USING btree (trade_date, arm);


--
-- Name: idx_ces_fired; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ces_fired ON public.capitulation_exit_shadow USING btree (fired_at);


--
-- Name: idx_cm_last_seen; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cm_last_seen ON public.condition_memory USING btree (last_seen);


--
-- Name: idx_cm_structural_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cm_structural_state ON public.condition_memory USING btree (structural_state);


--
-- Name: idx_cm_sufficient_data; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cm_sufficient_data ON public.condition_memory USING btree (sufficient_data);


--
-- Name: idx_crude_api_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_crude_api_events_pending ON public.crude_api_events USING btree (trade_date, id) WHERE (link_status IS NULL);


--
-- Name: idx_daily_logs_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_daily_logs_date ON public.daily_logs USING btree (log_date);


--
-- Name: idx_day_state_log_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_day_state_log_session ON public.day_state_log USING btree (kind, session_key, bar_time);


--
-- Name: idx_dc_session_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dc_session_date ON public.daily_coaching USING btree (session_date);


--
-- Name: idx_dpl_nl30; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dpl_nl30 ON public.daily_performance_log USING btree (nl30_at_open);


--
-- Name: idx_dpl_structural_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dpl_structural_state ON public.daily_performance_log USING btree (structural_state);


--
-- Name: idx_dpl_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dpl_trade_date ON public.daily_performance_log USING btree (trade_date);


--
-- Name: idx_edgl_checked; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edgl_checked ON public.entry_drift_guard_log USING btree (checked_at);


--
-- Name: idx_expiry_week_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_expiry_week_events_pending ON public.expiry_week_events USING btree (trade_date, id) WHERE ((setup_id IS NULL) AND (link_status IS NULL));


--
-- Name: idx_fire_sim_outcomes_setup_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fire_sim_outcomes_setup_type ON public.fire_sim_outcomes USING btree (setup_type);


--
-- Name: idx_fire_sim_outcomes_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fire_sim_outcomes_trade_date ON public.fire_sim_outcomes USING btree (trade_date);


--
-- Name: idx_fire_vx_tags_regime; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fire_vx_tags_regime ON public.fire_vx_tags USING btree (regime);


--
-- Name: idx_forecast_models_one_champion; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_forecast_models_one_champion ON public.forecast_models USING btree (horizon_min) WHERE ((role)::text = 'CHAMPION'::text);


--
-- Name: idx_forecast_tags_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_forecast_tags_date ON public.forecast_tags USING btree (trade_date);


--
-- Name: idx_gap_reversal_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gap_reversal_events_pending ON public.gap_reversal_events USING btree (trade_date, id) WHERE (link_status IS NULL);


--
-- Name: idx_gated_candidates_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gated_candidates_trade_date ON public.gated_candidates USING btree (trade_date);


--
-- Name: idx_gated_candidates_type_gate; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gated_candidates_type_gate ON public.gated_candidates USING btree (setup_type, gate_name);


--
-- Name: idx_gle_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gle_date ON public.grind_live_events USING btree (trade_date);


--
-- Name: idx_gold_auction_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gold_auction_events_pending ON public.gold_auction_events USING btree (trade_date, id) WHERE (link_status IS NULL);


--
-- Name: idx_gold_month_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_gold_month_events_pending ON public.gold_month_events USING btree (trade_date, id) WHERE ((setup_id IS NULL) AND (link_status IS NULL));


--
-- Name: idx_iv_daily_history_symbol_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_iv_daily_history_symbol_date ON public.iv_daily_history USING btree (symbol, trade_date);


--
-- Name: idx_job_timings_step; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_job_timings_step ON public.job_timings USING btree (job, step, started_at DESC);


--
-- Name: idx_lab_trials_unrolled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_lab_trials_unrolled ON public.lab_trials USING btree (domain, data_window) WHERE (look_id IS NULL);


--
-- Name: idx_lct_fired; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_lct_fired ON public.level_confluence_tags USING btree (fired_at);


--
-- Name: idx_learning_digest_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_learning_digest_created ON public.learning_digest_events USING btree (created_at DESC);


--
-- Name: idx_learning_digest_shown; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_learning_digest_shown ON public.learning_digest_events USING btree (shown) WHERE (NOT shown);


--
-- Name: idx_level_touches_date_outcome; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_level_touches_date_outcome ON public.level_touches USING btree (trade_date, outcome);


--
-- Name: idx_live_attestations_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_live_attestations_status ON public.live_attestations USING btree (status, trade_date);


--
-- Name: idx_live_reads_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_live_reads_date ON public.live_reads USING btree (trade_date);


--
-- Name: idx_mining_candidate_history_cid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mining_candidate_history_cid ON public.mining_candidate_history USING btree (candidate_id, at);


--
-- Name: idx_mining_candidates_cohort_stage; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mining_candidates_cohort_stage ON public.mining_candidates USING btree (cohort, stage);


--
-- Name: idx_mining_candidates_stage; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mining_candidates_stage ON public.mining_candidates USING btree (stage);


--
-- Name: idx_ml_models_one_checkpoint; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_ml_models_one_checkpoint ON public.ml_models USING btree (is_checkpoint) WHERE (is_checkpoint = true);


--
-- Name: idx_ml_verdicts_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ml_verdicts_model ON public.ml_verdicts USING btree (model_version);


--
-- Name: idx_ml_verdicts_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ml_verdicts_setup ON public.ml_verdicts USING btree (active_setup_id);


--
-- Name: idx_noise_band_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_noise_band_events_pending ON public.noise_band_events USING btree (trade_date, id) WHERE ((link_status IS NULL) OR ((link_status)::text = 'AWAIT_FLAT'::text));


--
-- Name: idx_oob_orb_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_oob_orb_events_pending ON public.oob_orb_events USING btree (trade_date, id) WHERE ((setup_id IS NULL) AND (link_status IS NULL));


--
-- Name: idx_order_placements_client_order_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_client_order_id ON public.order_placements USING btree (client_order_id);


--
-- Name: idx_order_placements_one_entry_per_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_one_entry_per_setup ON public.order_placements USING btree (setup_id) WHERE ((purpose)::text = 'ENTRY'::text);


--
-- Name: idx_order_placements_one_live_exit_per_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_one_live_exit_per_setup ON public.order_placements USING btree (setup_id) WHERE (((purpose)::text = 'EXIT'::text) AND ((status)::text = ANY ((ARRAY['PENDING_SUBMIT'::character varying, 'SUBMITTED'::character varying, 'ORDER_SENT'::character varying, 'PENDING_OPEN'::character varying, 'OPEN'::character varying, 'PARTIALLY_FILLED'::character varying, 'PENDING_CANCEL'::character varying, 'PENDING_CANCEL_REPLACE'::character varying, 'FILLED'::character varying])::text[])));


--
-- Name: idx_order_placements_one_live_stop_per_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_one_live_stop_per_setup ON public.order_placements USING btree (setup_id) WHERE (((purpose)::text = 'STOP'::text) AND ((status)::text <> ALL ((ARRAY['CANCELED'::character varying, 'REJECTED'::character varying, 'ERROR'::character varying])::text[])));


--
-- Name: idx_order_placements_one_target_per_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_one_target_per_setup ON public.order_placements USING btree (setup_id) WHERE ((purpose)::text = 'TARGET'::text);


--
-- Name: idx_order_placements_position_slot; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_order_placements_position_slot ON public.order_placements USING btree (position_slot) WHERE (((purpose)::text = 'ENTRY'::text) AND (position_open = true));


--
-- Name: idx_order_placements_server_order_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_placements_server_order_id ON public.order_placements USING btree (server_order_id);


--
-- Name: idx_order_placements_setup_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_placements_setup_id ON public.order_placements USING btree (setup_id);


--
-- Name: idx_order_placements_updates_client_order_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_placements_updates_client_order_id ON public.order_placements_updates USING btree (client_order_id);


--
-- Name: idx_ovn_profit_lock_events_setup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ovn_profit_lock_events_setup ON public.ovn_profit_lock_events USING btree (setup_id, id);


--
-- Name: idx_pa_type_name_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pa_type_name_run_id ON public.performance_audit USING btree (signal_type, signal_name, run_date DESC, id DESC);


--
-- Name: idx_pattern_disc_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pattern_disc_status ON public.pattern_discoveries USING btree (status);


--
-- Name: idx_pattern_disc_window_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pattern_disc_window_type ON public.pattern_discoveries USING btree (window_type);


--
-- Name: idx_payrolls_am_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payrolls_am_events_pending ON public.payrolls_am_events USING btree (trade_date, id) WHERE (link_status IS NULL);


--
-- Name: idx_pbdh_symbol_contract_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_pbdh_symbol_contract_ts ON public.price_bars_dedup_hist USING btree (symbol, contract, ts);


--
-- Name: idx_pbdh_symbol_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pbdh_symbol_ts ON public.price_bars_dedup_hist USING btree (symbol, ts);


--
-- Name: idx_pbdh_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pbdh_ts ON public.price_bars_dedup_hist USING btree (ts);


--
-- Name: idx_pbdh_v2_symbol_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_pbdh_v2_symbol_ts ON public.price_bars_dedup_hist_v2 USING btree (symbol, ts);


--
-- Name: idx_pc_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pc_date ON public.playbook_conversations USING btree (session_date);


--
-- Name: idx_pca_alert_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pca_alert_time ON public.phase_change_alerts USING btree (alert_time);


--
-- Name: idx_pca_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pca_trade_date ON public.phase_change_alerts USING btree (trade_date);


--
-- Name: idx_perf_snapshots_kind_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_perf_snapshots_kind_time ON public.perf_snapshots USING btree (kind, captured_at DESC);


--
-- Name: idx_perf_snapshots_sha; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_perf_snapshots_sha ON public.perf_snapshots USING btree (deploy_sha, session);


--
-- Name: idx_pl_process_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pl_process_name ON public.process_log USING btree (process_name);


--
-- Name: idx_pl_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pl_started_at ON public.process_log USING btree (started_at DESC);


--
-- Name: idx_ple_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ple_date ON public.profit_lock_events USING btree (event_date);


--
-- Name: idx_price_bars_es_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_bars_es_ts ON public.price_bars_es USING btree (ts);


--
-- Name: idx_price_bars_new_contract; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_bars_new_contract ON ONLY public.price_bars USING btree (contract);


--
-- Name: idx_price_bars_new_symbol_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_bars_new_symbol_date ON ONLY public.price_bars USING btree (symbol, ((ts)::date));


--
-- Name: idx_price_bars_new_symbol_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_bars_new_symbol_ts ON ONLY public.price_bars USING btree (symbol, ts);


--
-- Name: idx_price_bars_new_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_bars_new_ts ON ONLY public.price_bars USING btree (ts);


--
-- Name: idx_ps_calculated_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ps_calculated_date ON public.pattern_stats USING btree (calculated_date);


--
-- Name: idx_ps_degrading; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ps_degrading ON public.pattern_stats USING btree (degrading_alert);


--
-- Name: idx_qwe_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_qwe_date ON public.quiet_wakeup_events USING btree (trade_date);


--
-- Name: idx_research_looks_family_window; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_research_looks_family_window ON public.research_looks USING btree (family, data_window, logged_at);


--
-- Name: idx_research_looks_sealed_once; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_research_looks_sealed_once ON public.research_looks USING btree (family, data_window) WHERE ((window_kind)::text = 'SEALED'::text);


--
-- Name: idx_retail_eve_events_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_retail_eve_events_pending ON public.retail_eve_events USING btree (trade_date, id) WHERE (link_status IS NULL);


--
-- Name: idx_rotation_events_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rotation_events_date ON public.rotation_events USING btree (trade_date, session);


--
-- Name: idx_s10tags_fwd; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_s10tags_fwd ON public.swing10_fade_tags USING btree (is_forward, open_window, trade_date);


--
-- Name: idx_session_analysis_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_session_analysis_date ON public.session_analysis USING btree (trade_date);


--
-- Name: idx_session_patterns_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_session_patterns_date ON public.session_patterns USING btree (trade_date);


--
-- Name: idx_session_patterns_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_session_patterns_type ON public.session_patterns USING btree (pattern_type);


--
-- Name: idx_sierra_chart_reconciliation_log_checked_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sierra_chart_reconciliation_log_checked_at ON public.sierra_chart_reconciliation_log USING btree (checked_at);


--
-- Name: idx_sob_level; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sob_level ON public.setup_outcome_backtest USING btree (level_at_entry);


--
-- Name: idx_sob_setup_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sob_setup_type ON public.setup_outcome_backtest USING btree (setup_type);


--
-- Name: idx_sob_structural_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sob_structural_state ON public.setup_outcome_backtest USING btree (structural_state);


--
-- Name: idx_sob_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sob_trade_date ON public.setup_outcome_backtest USING btree (trade_date);


--
-- Name: idx_table_growth_rel; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_table_growth_rel ON public.table_growth USING btree (relname, captured_at DESC);


--
-- Name: idx_tcf_label; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tcf_label ON public.tell_context_fires USING btree (label);


--
-- Name: idx_tcf_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tcf_trade_date ON public.tell_context_fires USING btree (trade_date);


--
-- Name: idx_tfc_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tfc_date ON public.tell_flow_calls USING btree (trade_date);


--
-- Name: idx_trade_feedback_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trade_feedback_date ON public.trade_feedback USING btree (trade_date);


--
-- Name: idx_trade_feedback_tags; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trade_feedback_tags ON public.trade_feedback USING gin (tags);


--
-- Name: idx_trade_feedback_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trade_feedback_type ON public.trade_feedback USING btree (setup_type);


--
-- Name: idx_trades_account; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_account ON public.trades USING btree (((custom_fields ->> 'account'::text)));


--
-- Name: idx_trades_entry_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_entry_time ON public.trades USING btree (entry_time);


--
-- Name: idx_trades_exit_time_notnull; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_exit_time_notnull ON public.trades USING btree (entry_time DESC) WHERE (exit_time IS NOT NULL);


--
-- Name: idx_trades_log_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_log_date ON public.trades USING btree (log_date);


--
-- Name: idx_trades_setup_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_setup_type ON public.trades USING btree (setup_type);


--
-- Name: idx_trades_symbol; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trades_symbol ON public.trades USING btree (symbol);


--
-- Name: idx_tse_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tse_date ON public.turn_signal_events USING btree (trade_date);


--
-- Name: idx_tst_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tst_trade_date ON public.tell_shadow_trades USING btree (trade_date);


--
-- Name: idx_tte_event_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tte_event_time ON public.trade_timeline_events USING btree (event_time);


--
-- Name: idx_tte_trade_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tte_trade_date ON public.trade_timeline_events USING btree (trade_date);


--
-- Name: idx_urc_one_pre_open; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_urc_one_pre_open ON public.user_regime_calls USING btree (session_kind, session_key) WHERE (window_type = 'PRE_OPEN'::text);


--
-- Name: idx_urc_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_urc_session ON public.user_regime_calls USING btree (session_key, session_kind);


--
-- Name: idx_vars_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vars_date ON public.value_area_regime_snapshots USING btree (snapshot_date);


--
-- Name: idx_vcse_one_closed; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_vcse_one_closed ON public.vol_clock_shadow_events USING btree (setup_id) WHERE ((state)::text = 'CLOSED_BY_SYSTEM'::text);


--
-- Name: idx_vcse_one_missed_while_stale; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_vcse_one_missed_while_stale ON public.vol_clock_shadow_events USING btree (setup_id) WHERE ((state)::text = 'MISSED_WHILE_STALE'::text);


--
-- Name: idx_vcse_one_would_close; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_vcse_one_would_close ON public.vol_clock_shadow_events USING btree (setup_id) WHERE ((state)::text = 'WOULD_CLOSE'::text);


--
-- Name: idx_vcse_session_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vcse_session_state ON public.vol_clock_shadow_events USING btree (session_date, state);


--
-- Name: idx_vcse_setup_min_state; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_vcse_setup_min_state ON public.vol_clock_shadow_events USING btree (setup_id, decision_minute, state);


--
-- Name: idx_vcse_setup_observed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vcse_setup_observed ON public.vol_clock_shadow_events USING btree (setup_id, decision_minute DESC, id DESC);


--
-- Name: idx_vle_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vle_date ON public.vacuum_live_events USING btree (trade_date, track);


--
-- Name: idx_vr3_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vr3_date ON public.vacuum_roc3_events USING btree (trade_date, track);


--
-- Name: idx_wa_week_start; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wa_week_start ON public.weekly_assessments USING btree (week_start);


--
-- Name: level_prices_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX level_prices_date_idx ON public.level_prices USING btree (trade_date DESC);


--
-- Name: level_prices_name_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX level_prices_name_idx ON public.level_prices USING btree (level_name);


--
-- Name: price_bars_2022_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2022_12_contract_idx ON public.price_bars_2022_12 USING btree (contract);


--
-- Name: price_bars_2022_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2022_12_symbol_ts_idx ON public.price_bars_2022_12 USING btree (symbol, ts);


--
-- Name: price_bars_2022_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2022_12_symbol_ts_idx1 ON public.price_bars_2022_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2022_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2022_12_ts_idx ON public.price_bars_2022_12 USING btree (ts);


--
-- Name: price_bars_2023_01_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_01_contract_idx ON public.price_bars_2023_01 USING btree (contract);


--
-- Name: price_bars_2023_01_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_01_symbol_ts_idx ON public.price_bars_2023_01 USING btree (symbol, ts);


--
-- Name: price_bars_2023_01_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_01_symbol_ts_idx1 ON public.price_bars_2023_01 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_01_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_01_ts_idx ON public.price_bars_2023_01 USING btree (ts);


--
-- Name: price_bars_2023_02_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_02_contract_idx ON public.price_bars_2023_02 USING btree (contract);


--
-- Name: price_bars_2023_02_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_02_symbol_ts_idx ON public.price_bars_2023_02 USING btree (symbol, ts);


--
-- Name: price_bars_2023_02_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_02_symbol_ts_idx1 ON public.price_bars_2023_02 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_02_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_02_ts_idx ON public.price_bars_2023_02 USING btree (ts);


--
-- Name: price_bars_2023_03_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_03_contract_idx ON public.price_bars_2023_03 USING btree (contract);


--
-- Name: price_bars_2023_03_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_03_symbol_ts_idx ON public.price_bars_2023_03 USING btree (symbol, ts);


--
-- Name: price_bars_2023_03_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_03_symbol_ts_idx1 ON public.price_bars_2023_03 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_03_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_03_ts_idx ON public.price_bars_2023_03 USING btree (ts);


--
-- Name: price_bars_2023_04_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_04_contract_idx ON public.price_bars_2023_04 USING btree (contract);


--
-- Name: price_bars_2023_04_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_04_symbol_ts_idx ON public.price_bars_2023_04 USING btree (symbol, ts);


--
-- Name: price_bars_2023_04_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_04_symbol_ts_idx1 ON public.price_bars_2023_04 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_04_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_04_ts_idx ON public.price_bars_2023_04 USING btree (ts);


--
-- Name: price_bars_2023_05_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_05_contract_idx ON public.price_bars_2023_05 USING btree (contract);


--
-- Name: price_bars_2023_05_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_05_symbol_ts_idx ON public.price_bars_2023_05 USING btree (symbol, ts);


--
-- Name: price_bars_2023_05_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_05_symbol_ts_idx1 ON public.price_bars_2023_05 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_05_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_05_ts_idx ON public.price_bars_2023_05 USING btree (ts);


--
-- Name: price_bars_2023_06_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_06_contract_idx ON public.price_bars_2023_06 USING btree (contract);


--
-- Name: price_bars_2023_06_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_06_symbol_ts_idx ON public.price_bars_2023_06 USING btree (symbol, ts);


--
-- Name: price_bars_2023_06_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_06_symbol_ts_idx1 ON public.price_bars_2023_06 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_06_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_06_ts_idx ON public.price_bars_2023_06 USING btree (ts);


--
-- Name: price_bars_2023_07_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_07_contract_idx ON public.price_bars_2023_07 USING btree (contract);


--
-- Name: price_bars_2023_07_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_07_symbol_ts_idx ON public.price_bars_2023_07 USING btree (symbol, ts);


--
-- Name: price_bars_2023_07_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_07_symbol_ts_idx1 ON public.price_bars_2023_07 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_07_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_07_ts_idx ON public.price_bars_2023_07 USING btree (ts);


--
-- Name: price_bars_2023_08_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_08_contract_idx ON public.price_bars_2023_08 USING btree (contract);


--
-- Name: price_bars_2023_08_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_08_symbol_ts_idx ON public.price_bars_2023_08 USING btree (symbol, ts);


--
-- Name: price_bars_2023_08_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_08_symbol_ts_idx1 ON public.price_bars_2023_08 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_08_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_08_ts_idx ON public.price_bars_2023_08 USING btree (ts);


--
-- Name: price_bars_2023_09_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_09_contract_idx ON public.price_bars_2023_09 USING btree (contract);


--
-- Name: price_bars_2023_09_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_09_symbol_ts_idx ON public.price_bars_2023_09 USING btree (symbol, ts);


--
-- Name: price_bars_2023_09_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_09_symbol_ts_idx1 ON public.price_bars_2023_09 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_09_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_09_ts_idx ON public.price_bars_2023_09 USING btree (ts);


--
-- Name: price_bars_2023_10_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_10_contract_idx ON public.price_bars_2023_10 USING btree (contract);


--
-- Name: price_bars_2023_10_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_10_symbol_ts_idx ON public.price_bars_2023_10 USING btree (symbol, ts);


--
-- Name: price_bars_2023_10_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_10_symbol_ts_idx1 ON public.price_bars_2023_10 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_10_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_10_ts_idx ON public.price_bars_2023_10 USING btree (ts);


--
-- Name: price_bars_2023_11_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_11_contract_idx ON public.price_bars_2023_11 USING btree (contract);


--
-- Name: price_bars_2023_11_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_11_symbol_ts_idx ON public.price_bars_2023_11 USING btree (symbol, ts);


--
-- Name: price_bars_2023_11_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_11_symbol_ts_idx1 ON public.price_bars_2023_11 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_11_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_11_ts_idx ON public.price_bars_2023_11 USING btree (ts);


--
-- Name: price_bars_2023_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_12_contract_idx ON public.price_bars_2023_12 USING btree (contract);


--
-- Name: price_bars_2023_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_12_symbol_ts_idx ON public.price_bars_2023_12 USING btree (symbol, ts);


--
-- Name: price_bars_2023_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_12_symbol_ts_idx1 ON public.price_bars_2023_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2023_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2023_12_ts_idx ON public.price_bars_2023_12 USING btree (ts);


--
-- Name: price_bars_2024_01_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_01_contract_idx ON public.price_bars_2024_01 USING btree (contract);


--
-- Name: price_bars_2024_01_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_01_symbol_ts_idx ON public.price_bars_2024_01 USING btree (symbol, ts);


--
-- Name: price_bars_2024_01_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_01_symbol_ts_idx1 ON public.price_bars_2024_01 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_01_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_01_ts_idx ON public.price_bars_2024_01 USING btree (ts);


--
-- Name: price_bars_2024_02_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_02_contract_idx ON public.price_bars_2024_02 USING btree (contract);


--
-- Name: price_bars_2024_02_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_02_symbol_ts_idx ON public.price_bars_2024_02 USING btree (symbol, ts);


--
-- Name: price_bars_2024_02_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_02_symbol_ts_idx1 ON public.price_bars_2024_02 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_02_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_02_ts_idx ON public.price_bars_2024_02 USING btree (ts);


--
-- Name: price_bars_2024_03_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_03_contract_idx ON public.price_bars_2024_03 USING btree (contract);


--
-- Name: price_bars_2024_03_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_03_symbol_ts_idx ON public.price_bars_2024_03 USING btree (symbol, ts);


--
-- Name: price_bars_2024_03_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_03_symbol_ts_idx1 ON public.price_bars_2024_03 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_03_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_03_ts_idx ON public.price_bars_2024_03 USING btree (ts);


--
-- Name: price_bars_2024_04_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_04_contract_idx ON public.price_bars_2024_04 USING btree (contract);


--
-- Name: price_bars_2024_04_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_04_symbol_ts_idx ON public.price_bars_2024_04 USING btree (symbol, ts);


--
-- Name: price_bars_2024_04_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_04_symbol_ts_idx1 ON public.price_bars_2024_04 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_04_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_04_ts_idx ON public.price_bars_2024_04 USING btree (ts);


--
-- Name: price_bars_2024_05_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_05_contract_idx ON public.price_bars_2024_05 USING btree (contract);


--
-- Name: price_bars_2024_05_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_05_symbol_ts_idx ON public.price_bars_2024_05 USING btree (symbol, ts);


--
-- Name: price_bars_2024_05_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_05_symbol_ts_idx1 ON public.price_bars_2024_05 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_05_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_05_ts_idx ON public.price_bars_2024_05 USING btree (ts);


--
-- Name: price_bars_2024_06_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_06_contract_idx ON public.price_bars_2024_06 USING btree (contract);


--
-- Name: price_bars_2024_06_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_06_symbol_ts_idx ON public.price_bars_2024_06 USING btree (symbol, ts);


--
-- Name: price_bars_2024_06_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_06_symbol_ts_idx1 ON public.price_bars_2024_06 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_06_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_06_ts_idx ON public.price_bars_2024_06 USING btree (ts);


--
-- Name: price_bars_2024_07_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_07_contract_idx ON public.price_bars_2024_07 USING btree (contract);


--
-- Name: price_bars_2024_07_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_07_symbol_ts_idx ON public.price_bars_2024_07 USING btree (symbol, ts);


--
-- Name: price_bars_2024_07_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_07_symbol_ts_idx1 ON public.price_bars_2024_07 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_07_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_07_ts_idx ON public.price_bars_2024_07 USING btree (ts);


--
-- Name: price_bars_2024_08_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_08_contract_idx ON public.price_bars_2024_08 USING btree (contract);


--
-- Name: price_bars_2024_08_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_08_symbol_ts_idx ON public.price_bars_2024_08 USING btree (symbol, ts);


--
-- Name: price_bars_2024_08_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_08_symbol_ts_idx1 ON public.price_bars_2024_08 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_08_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_08_ts_idx ON public.price_bars_2024_08 USING btree (ts);


--
-- Name: price_bars_2024_09_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_09_contract_idx ON public.price_bars_2024_09 USING btree (contract);


--
-- Name: price_bars_2024_09_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_09_symbol_ts_idx ON public.price_bars_2024_09 USING btree (symbol, ts);


--
-- Name: price_bars_2024_09_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_09_symbol_ts_idx1 ON public.price_bars_2024_09 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_09_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_09_ts_idx ON public.price_bars_2024_09 USING btree (ts);


--
-- Name: price_bars_2024_10_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_10_contract_idx ON public.price_bars_2024_10 USING btree (contract);


--
-- Name: price_bars_2024_10_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_10_symbol_ts_idx ON public.price_bars_2024_10 USING btree (symbol, ts);


--
-- Name: price_bars_2024_10_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_10_symbol_ts_idx1 ON public.price_bars_2024_10 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_10_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_10_ts_idx ON public.price_bars_2024_10 USING btree (ts);


--
-- Name: price_bars_2024_11_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_11_contract_idx ON public.price_bars_2024_11 USING btree (contract);


--
-- Name: price_bars_2024_11_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_11_symbol_ts_idx ON public.price_bars_2024_11 USING btree (symbol, ts);


--
-- Name: price_bars_2024_11_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_11_symbol_ts_idx1 ON public.price_bars_2024_11 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_11_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_11_ts_idx ON public.price_bars_2024_11 USING btree (ts);


--
-- Name: price_bars_2024_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_12_contract_idx ON public.price_bars_2024_12 USING btree (contract);


--
-- Name: price_bars_2024_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_12_symbol_ts_idx ON public.price_bars_2024_12 USING btree (symbol, ts);


--
-- Name: price_bars_2024_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_12_symbol_ts_idx1 ON public.price_bars_2024_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2024_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2024_12_ts_idx ON public.price_bars_2024_12 USING btree (ts);


--
-- Name: price_bars_2025_01_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_01_contract_idx ON public.price_bars_2025_01 USING btree (contract);


--
-- Name: price_bars_2025_01_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_01_symbol_ts_idx ON public.price_bars_2025_01 USING btree (symbol, ts);


--
-- Name: price_bars_2025_01_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_01_symbol_ts_idx1 ON public.price_bars_2025_01 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_01_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_01_ts_idx ON public.price_bars_2025_01 USING btree (ts);


--
-- Name: price_bars_2025_02_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_02_contract_idx ON public.price_bars_2025_02 USING btree (contract);


--
-- Name: price_bars_2025_02_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_02_symbol_ts_idx ON public.price_bars_2025_02 USING btree (symbol, ts);


--
-- Name: price_bars_2025_02_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_02_symbol_ts_idx1 ON public.price_bars_2025_02 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_02_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_02_ts_idx ON public.price_bars_2025_02 USING btree (ts);


--
-- Name: price_bars_2025_03_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_03_contract_idx ON public.price_bars_2025_03 USING btree (contract);


--
-- Name: price_bars_2025_03_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_03_symbol_ts_idx ON public.price_bars_2025_03 USING btree (symbol, ts);


--
-- Name: price_bars_2025_03_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_03_symbol_ts_idx1 ON public.price_bars_2025_03 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_03_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_03_ts_idx ON public.price_bars_2025_03 USING btree (ts);


--
-- Name: price_bars_2025_04_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_04_contract_idx ON public.price_bars_2025_04 USING btree (contract);


--
-- Name: price_bars_2025_04_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_04_symbol_ts_idx ON public.price_bars_2025_04 USING btree (symbol, ts);


--
-- Name: price_bars_2025_04_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_04_symbol_ts_idx1 ON public.price_bars_2025_04 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_04_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_04_ts_idx ON public.price_bars_2025_04 USING btree (ts);


--
-- Name: price_bars_2025_05_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_05_contract_idx ON public.price_bars_2025_05 USING btree (contract);


--
-- Name: price_bars_2025_05_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_05_symbol_ts_idx ON public.price_bars_2025_05 USING btree (symbol, ts);


--
-- Name: price_bars_2025_05_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_05_symbol_ts_idx1 ON public.price_bars_2025_05 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_05_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_05_ts_idx ON public.price_bars_2025_05 USING btree (ts);


--
-- Name: price_bars_2025_06_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_06_contract_idx ON public.price_bars_2025_06 USING btree (contract);


--
-- Name: price_bars_2025_06_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_06_symbol_ts_idx ON public.price_bars_2025_06 USING btree (symbol, ts);


--
-- Name: price_bars_2025_06_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_06_symbol_ts_idx1 ON public.price_bars_2025_06 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_06_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_06_ts_idx ON public.price_bars_2025_06 USING btree (ts);


--
-- Name: price_bars_2025_07_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_07_contract_idx ON public.price_bars_2025_07 USING btree (contract);


--
-- Name: price_bars_2025_07_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_07_symbol_ts_idx ON public.price_bars_2025_07 USING btree (symbol, ts);


--
-- Name: price_bars_2025_07_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_07_symbol_ts_idx1 ON public.price_bars_2025_07 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_07_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_07_ts_idx ON public.price_bars_2025_07 USING btree (ts);


--
-- Name: price_bars_2025_08_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_08_contract_idx ON public.price_bars_2025_08 USING btree (contract);


--
-- Name: price_bars_2025_08_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_08_symbol_ts_idx ON public.price_bars_2025_08 USING btree (symbol, ts);


--
-- Name: price_bars_2025_08_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_08_symbol_ts_idx1 ON public.price_bars_2025_08 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_08_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_08_ts_idx ON public.price_bars_2025_08 USING btree (ts);


--
-- Name: price_bars_2025_09_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_09_contract_idx ON public.price_bars_2025_09 USING btree (contract);


--
-- Name: price_bars_2025_09_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_09_symbol_ts_idx ON public.price_bars_2025_09 USING btree (symbol, ts);


--
-- Name: price_bars_2025_09_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_09_symbol_ts_idx1 ON public.price_bars_2025_09 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_09_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_09_ts_idx ON public.price_bars_2025_09 USING btree (ts);


--
-- Name: price_bars_2025_10_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_10_contract_idx ON public.price_bars_2025_10 USING btree (contract);


--
-- Name: price_bars_2025_10_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_10_symbol_ts_idx ON public.price_bars_2025_10 USING btree (symbol, ts);


--
-- Name: price_bars_2025_10_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_10_symbol_ts_idx1 ON public.price_bars_2025_10 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_10_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_10_ts_idx ON public.price_bars_2025_10 USING btree (ts);


--
-- Name: price_bars_2025_11_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_11_contract_idx ON public.price_bars_2025_11 USING btree (contract);


--
-- Name: price_bars_2025_11_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_11_symbol_ts_idx ON public.price_bars_2025_11 USING btree (symbol, ts);


--
-- Name: price_bars_2025_11_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_11_symbol_ts_idx1 ON public.price_bars_2025_11 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_11_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_11_ts_idx ON public.price_bars_2025_11 USING btree (ts);


--
-- Name: price_bars_2025_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_12_contract_idx ON public.price_bars_2025_12 USING btree (contract);


--
-- Name: price_bars_2025_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_12_symbol_ts_idx ON public.price_bars_2025_12 USING btree (symbol, ts);


--
-- Name: price_bars_2025_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_12_symbol_ts_idx1 ON public.price_bars_2025_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2025_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2025_12_ts_idx ON public.price_bars_2025_12 USING btree (ts);


--
-- Name: price_bars_2026_01_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_01_contract_idx ON public.price_bars_2026_01 USING btree (contract);


--
-- Name: price_bars_2026_01_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_01_symbol_ts_idx ON public.price_bars_2026_01 USING btree (symbol, ts);


--
-- Name: price_bars_2026_01_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_01_symbol_ts_idx1 ON public.price_bars_2026_01 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_01_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_01_ts_idx ON public.price_bars_2026_01 USING btree (ts);


--
-- Name: price_bars_2026_02_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_02_contract_idx ON public.price_bars_2026_02 USING btree (contract);


--
-- Name: price_bars_2026_02_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_02_symbol_ts_idx ON public.price_bars_2026_02 USING btree (symbol, ts);


--
-- Name: price_bars_2026_02_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_02_symbol_ts_idx1 ON public.price_bars_2026_02 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_02_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_02_ts_idx ON public.price_bars_2026_02 USING btree (ts);


--
-- Name: price_bars_2026_03_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_03_contract_idx ON public.price_bars_2026_03 USING btree (contract);


--
-- Name: price_bars_2026_03_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_03_symbol_ts_idx ON public.price_bars_2026_03 USING btree (symbol, ts);


--
-- Name: price_bars_2026_03_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_03_symbol_ts_idx1 ON public.price_bars_2026_03 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_03_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_03_ts_idx ON public.price_bars_2026_03 USING btree (ts);


--
-- Name: price_bars_2026_04_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_04_contract_idx ON public.price_bars_2026_04 USING btree (contract);


--
-- Name: price_bars_2026_04_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_04_symbol_ts_idx ON public.price_bars_2026_04 USING btree (symbol, ts);


--
-- Name: price_bars_2026_04_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_04_symbol_ts_idx1 ON public.price_bars_2026_04 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_04_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_04_ts_idx ON public.price_bars_2026_04 USING btree (ts);


--
-- Name: price_bars_2026_05_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_05_contract_idx ON public.price_bars_2026_05 USING btree (contract);


--
-- Name: price_bars_2026_05_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_05_symbol_ts_idx ON public.price_bars_2026_05 USING btree (symbol, ts);


--
-- Name: price_bars_2026_05_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_05_symbol_ts_idx1 ON public.price_bars_2026_05 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_05_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_05_ts_idx ON public.price_bars_2026_05 USING btree (ts);


--
-- Name: price_bars_2026_06_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_06_contract_idx ON public.price_bars_2026_06 USING btree (contract);


--
-- Name: price_bars_2026_06_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_06_symbol_ts_idx ON public.price_bars_2026_06 USING btree (symbol, ts);


--
-- Name: price_bars_2026_06_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_06_symbol_ts_idx1 ON public.price_bars_2026_06 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_06_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_06_ts_idx ON public.price_bars_2026_06 USING btree (ts);


--
-- Name: price_bars_2026_07_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_07_contract_idx ON public.price_bars_2026_07 USING btree (contract);


--
-- Name: price_bars_2026_07_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_07_symbol_ts_idx ON public.price_bars_2026_07 USING btree (symbol, ts);


--
-- Name: price_bars_2026_07_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_07_symbol_ts_idx1 ON public.price_bars_2026_07 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_07_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_07_ts_idx ON public.price_bars_2026_07 USING btree (ts);


--
-- Name: price_bars_2026_08_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_08_contract_idx ON public.price_bars_2026_08 USING btree (contract);


--
-- Name: price_bars_2026_08_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_08_symbol_ts_idx ON public.price_bars_2026_08 USING btree (symbol, ts);


--
-- Name: price_bars_2026_08_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_08_symbol_ts_idx1 ON public.price_bars_2026_08 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_08_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_08_ts_idx ON public.price_bars_2026_08 USING btree (ts);


--
-- Name: price_bars_2026_09_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_09_contract_idx ON public.price_bars_2026_09 USING btree (contract);


--
-- Name: price_bars_2026_09_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_09_symbol_ts_idx ON public.price_bars_2026_09 USING btree (symbol, ts);


--
-- Name: price_bars_2026_09_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_09_symbol_ts_idx1 ON public.price_bars_2026_09 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_09_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_09_ts_idx ON public.price_bars_2026_09 USING btree (ts);


--
-- Name: price_bars_2026_10_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_10_contract_idx ON public.price_bars_2026_10 USING btree (contract);


--
-- Name: price_bars_2026_10_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_10_symbol_ts_idx ON public.price_bars_2026_10 USING btree (symbol, ts);


--
-- Name: price_bars_2026_10_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_10_symbol_ts_idx1 ON public.price_bars_2026_10 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_10_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_10_ts_idx ON public.price_bars_2026_10 USING btree (ts);


--
-- Name: price_bars_2026_11_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_11_contract_idx ON public.price_bars_2026_11 USING btree (contract);


--
-- Name: price_bars_2026_11_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_11_symbol_ts_idx ON public.price_bars_2026_11 USING btree (symbol, ts);


--
-- Name: price_bars_2026_11_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_11_symbol_ts_idx1 ON public.price_bars_2026_11 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_11_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_11_ts_idx ON public.price_bars_2026_11 USING btree (ts);


--
-- Name: price_bars_2026_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_12_contract_idx ON public.price_bars_2026_12 USING btree (contract);


--
-- Name: price_bars_2026_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_12_symbol_ts_idx ON public.price_bars_2026_12 USING btree (symbol, ts);


--
-- Name: price_bars_2026_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_12_symbol_ts_idx1 ON public.price_bars_2026_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2026_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2026_12_ts_idx ON public.price_bars_2026_12 USING btree (ts);


--
-- Name: price_bars_2027_01_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_01_contract_idx ON public.price_bars_2027_01 USING btree (contract);


--
-- Name: price_bars_2027_01_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_01_symbol_ts_idx ON public.price_bars_2027_01 USING btree (symbol, ts);


--
-- Name: price_bars_2027_01_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_01_symbol_ts_idx1 ON public.price_bars_2027_01 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_01_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_01_ts_idx ON public.price_bars_2027_01 USING btree (ts);


--
-- Name: price_bars_2027_02_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_02_contract_idx ON public.price_bars_2027_02 USING btree (contract);


--
-- Name: price_bars_2027_02_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_02_symbol_ts_idx ON public.price_bars_2027_02 USING btree (symbol, ts);


--
-- Name: price_bars_2027_02_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_02_symbol_ts_idx1 ON public.price_bars_2027_02 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_02_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_02_ts_idx ON public.price_bars_2027_02 USING btree (ts);


--
-- Name: price_bars_2027_03_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_03_contract_idx ON public.price_bars_2027_03 USING btree (contract);


--
-- Name: price_bars_2027_03_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_03_symbol_ts_idx ON public.price_bars_2027_03 USING btree (symbol, ts);


--
-- Name: price_bars_2027_03_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_03_symbol_ts_idx1 ON public.price_bars_2027_03 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_03_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_03_ts_idx ON public.price_bars_2027_03 USING btree (ts);


--
-- Name: price_bars_2027_04_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_04_contract_idx ON public.price_bars_2027_04 USING btree (contract);


--
-- Name: price_bars_2027_04_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_04_symbol_ts_idx ON public.price_bars_2027_04 USING btree (symbol, ts);


--
-- Name: price_bars_2027_04_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_04_symbol_ts_idx1 ON public.price_bars_2027_04 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_04_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_04_ts_idx ON public.price_bars_2027_04 USING btree (ts);


--
-- Name: price_bars_2027_05_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_05_contract_idx ON public.price_bars_2027_05 USING btree (contract);


--
-- Name: price_bars_2027_05_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_05_symbol_ts_idx ON public.price_bars_2027_05 USING btree (symbol, ts);


--
-- Name: price_bars_2027_05_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_05_symbol_ts_idx1 ON public.price_bars_2027_05 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_05_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_05_ts_idx ON public.price_bars_2027_05 USING btree (ts);


--
-- Name: price_bars_2027_06_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_06_contract_idx ON public.price_bars_2027_06 USING btree (contract);


--
-- Name: price_bars_2027_06_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_06_symbol_ts_idx ON public.price_bars_2027_06 USING btree (symbol, ts);


--
-- Name: price_bars_2027_06_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_06_symbol_ts_idx1 ON public.price_bars_2027_06 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_06_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_06_ts_idx ON public.price_bars_2027_06 USING btree (ts);


--
-- Name: price_bars_2027_07_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_07_contract_idx ON public.price_bars_2027_07 USING btree (contract);


--
-- Name: price_bars_2027_07_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_07_symbol_ts_idx ON public.price_bars_2027_07 USING btree (symbol, ts);


--
-- Name: price_bars_2027_07_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_07_symbol_ts_idx1 ON public.price_bars_2027_07 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_07_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_07_ts_idx ON public.price_bars_2027_07 USING btree (ts);


--
-- Name: price_bars_2027_08_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_08_contract_idx ON public.price_bars_2027_08 USING btree (contract);


--
-- Name: price_bars_2027_08_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_08_symbol_ts_idx ON public.price_bars_2027_08 USING btree (symbol, ts);


--
-- Name: price_bars_2027_08_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_08_symbol_ts_idx1 ON public.price_bars_2027_08 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_08_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_08_ts_idx ON public.price_bars_2027_08 USING btree (ts);


--
-- Name: price_bars_2027_09_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_09_contract_idx ON public.price_bars_2027_09 USING btree (contract);


--
-- Name: price_bars_2027_09_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_09_symbol_ts_idx ON public.price_bars_2027_09 USING btree (symbol, ts);


--
-- Name: price_bars_2027_09_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_09_symbol_ts_idx1 ON public.price_bars_2027_09 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_09_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_09_ts_idx ON public.price_bars_2027_09 USING btree (ts);


--
-- Name: price_bars_2027_10_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_10_contract_idx ON public.price_bars_2027_10 USING btree (contract);


--
-- Name: price_bars_2027_10_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_10_symbol_ts_idx ON public.price_bars_2027_10 USING btree (symbol, ts);


--
-- Name: price_bars_2027_10_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_10_symbol_ts_idx1 ON public.price_bars_2027_10 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_10_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_10_ts_idx ON public.price_bars_2027_10 USING btree (ts);


--
-- Name: price_bars_2027_11_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_11_contract_idx ON public.price_bars_2027_11 USING btree (contract);


--
-- Name: price_bars_2027_11_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_11_symbol_ts_idx ON public.price_bars_2027_11 USING btree (symbol, ts);


--
-- Name: price_bars_2027_11_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_11_symbol_ts_idx1 ON public.price_bars_2027_11 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_11_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_11_ts_idx ON public.price_bars_2027_11 USING btree (ts);


--
-- Name: price_bars_2027_12_contract_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_12_contract_idx ON public.price_bars_2027_12 USING btree (contract);


--
-- Name: price_bars_2027_12_symbol_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_12_symbol_ts_idx ON public.price_bars_2027_12 USING btree (symbol, ts);


--
-- Name: price_bars_2027_12_symbol_ts_idx1; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_12_symbol_ts_idx1 ON public.price_bars_2027_12 USING btree (symbol, ((ts)::date));


--
-- Name: price_bars_2027_12_ts_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX price_bars_2027_12_ts_idx ON public.price_bars_2027_12 USING btree (ts);


--
-- Name: trade_annotations_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX trade_annotations_date_idx ON public.trade_annotations USING btree (trade_date);


--
-- Name: trade_annotations_trade_ids_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX trade_annotations_trade_ids_idx ON public.trade_annotations USING gin (trade_ids);


--
-- Name: trades_level_proximity_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX trades_level_proximity_idx ON public.trades USING gin (level_proximity) WHERE (level_proximity IS NOT NULL);


--
-- Name: price_bars_2022_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2022_12_contract_idx;


--
-- Name: price_bars_2022_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2022_12_pkey;


--
-- Name: price_bars_2022_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2022_12_symbol_ts_idx;


--
-- Name: price_bars_2022_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2022_12_symbol_ts_idx1;


--
-- Name: price_bars_2022_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2022_12_ts_idx;


--
-- Name: price_bars_2023_01_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_01_contract_idx;


--
-- Name: price_bars_2023_01_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_01_pkey;


--
-- Name: price_bars_2023_01_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_01_symbol_ts_idx;


--
-- Name: price_bars_2023_01_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_01_symbol_ts_idx1;


--
-- Name: price_bars_2023_01_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_01_ts_idx;


--
-- Name: price_bars_2023_02_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_02_contract_idx;


--
-- Name: price_bars_2023_02_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_02_pkey;


--
-- Name: price_bars_2023_02_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_02_symbol_ts_idx;


--
-- Name: price_bars_2023_02_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_02_symbol_ts_idx1;


--
-- Name: price_bars_2023_02_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_02_ts_idx;


--
-- Name: price_bars_2023_03_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_03_contract_idx;


--
-- Name: price_bars_2023_03_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_03_pkey;


--
-- Name: price_bars_2023_03_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_03_symbol_ts_idx;


--
-- Name: price_bars_2023_03_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_03_symbol_ts_idx1;


--
-- Name: price_bars_2023_03_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_03_ts_idx;


--
-- Name: price_bars_2023_04_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_04_contract_idx;


--
-- Name: price_bars_2023_04_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_04_pkey;


--
-- Name: price_bars_2023_04_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_04_symbol_ts_idx;


--
-- Name: price_bars_2023_04_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_04_symbol_ts_idx1;


--
-- Name: price_bars_2023_04_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_04_ts_idx;


--
-- Name: price_bars_2023_05_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_05_contract_idx;


--
-- Name: price_bars_2023_05_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_05_pkey;


--
-- Name: price_bars_2023_05_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_05_symbol_ts_idx;


--
-- Name: price_bars_2023_05_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_05_symbol_ts_idx1;


--
-- Name: price_bars_2023_05_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_05_ts_idx;


--
-- Name: price_bars_2023_06_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_06_contract_idx;


--
-- Name: price_bars_2023_06_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_06_pkey;


--
-- Name: price_bars_2023_06_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_06_symbol_ts_idx;


--
-- Name: price_bars_2023_06_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_06_symbol_ts_idx1;


--
-- Name: price_bars_2023_06_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_06_ts_idx;


--
-- Name: price_bars_2023_07_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_07_contract_idx;


--
-- Name: price_bars_2023_07_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_07_pkey;


--
-- Name: price_bars_2023_07_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_07_symbol_ts_idx;


--
-- Name: price_bars_2023_07_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_07_symbol_ts_idx1;


--
-- Name: price_bars_2023_07_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_07_ts_idx;


--
-- Name: price_bars_2023_08_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_08_contract_idx;


--
-- Name: price_bars_2023_08_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_08_pkey;


--
-- Name: price_bars_2023_08_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_08_symbol_ts_idx;


--
-- Name: price_bars_2023_08_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_08_symbol_ts_idx1;


--
-- Name: price_bars_2023_08_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_08_ts_idx;


--
-- Name: price_bars_2023_09_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_09_contract_idx;


--
-- Name: price_bars_2023_09_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_09_pkey;


--
-- Name: price_bars_2023_09_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_09_symbol_ts_idx;


--
-- Name: price_bars_2023_09_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_09_symbol_ts_idx1;


--
-- Name: price_bars_2023_09_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_09_ts_idx;


--
-- Name: price_bars_2023_10_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_10_contract_idx;


--
-- Name: price_bars_2023_10_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_10_pkey;


--
-- Name: price_bars_2023_10_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_10_symbol_ts_idx;


--
-- Name: price_bars_2023_10_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_10_symbol_ts_idx1;


--
-- Name: price_bars_2023_10_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_10_ts_idx;


--
-- Name: price_bars_2023_11_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_11_contract_idx;


--
-- Name: price_bars_2023_11_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_11_pkey;


--
-- Name: price_bars_2023_11_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_11_symbol_ts_idx;


--
-- Name: price_bars_2023_11_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_11_symbol_ts_idx1;


--
-- Name: price_bars_2023_11_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_11_ts_idx;


--
-- Name: price_bars_2023_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2023_12_contract_idx;


--
-- Name: price_bars_2023_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2023_12_pkey;


--
-- Name: price_bars_2023_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2023_12_symbol_ts_idx;


--
-- Name: price_bars_2023_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2023_12_symbol_ts_idx1;


--
-- Name: price_bars_2023_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2023_12_ts_idx;


--
-- Name: price_bars_2024_01_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_01_contract_idx;


--
-- Name: price_bars_2024_01_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_01_pkey;


--
-- Name: price_bars_2024_01_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_01_symbol_ts_idx;


--
-- Name: price_bars_2024_01_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_01_symbol_ts_idx1;


--
-- Name: price_bars_2024_01_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_01_ts_idx;


--
-- Name: price_bars_2024_02_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_02_contract_idx;


--
-- Name: price_bars_2024_02_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_02_pkey;


--
-- Name: price_bars_2024_02_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_02_symbol_ts_idx;


--
-- Name: price_bars_2024_02_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_02_symbol_ts_idx1;


--
-- Name: price_bars_2024_02_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_02_ts_idx;


--
-- Name: price_bars_2024_03_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_03_contract_idx;


--
-- Name: price_bars_2024_03_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_03_pkey;


--
-- Name: price_bars_2024_03_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_03_symbol_ts_idx;


--
-- Name: price_bars_2024_03_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_03_symbol_ts_idx1;


--
-- Name: price_bars_2024_03_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_03_ts_idx;


--
-- Name: price_bars_2024_04_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_04_contract_idx;


--
-- Name: price_bars_2024_04_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_04_pkey;


--
-- Name: price_bars_2024_04_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_04_symbol_ts_idx;


--
-- Name: price_bars_2024_04_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_04_symbol_ts_idx1;


--
-- Name: price_bars_2024_04_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_04_ts_idx;


--
-- Name: price_bars_2024_05_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_05_contract_idx;


--
-- Name: price_bars_2024_05_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_05_pkey;


--
-- Name: price_bars_2024_05_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_05_symbol_ts_idx;


--
-- Name: price_bars_2024_05_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_05_symbol_ts_idx1;


--
-- Name: price_bars_2024_05_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_05_ts_idx;


--
-- Name: price_bars_2024_06_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_06_contract_idx;


--
-- Name: price_bars_2024_06_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_06_pkey;


--
-- Name: price_bars_2024_06_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_06_symbol_ts_idx;


--
-- Name: price_bars_2024_06_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_06_symbol_ts_idx1;


--
-- Name: price_bars_2024_06_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_06_ts_idx;


--
-- Name: price_bars_2024_07_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_07_contract_idx;


--
-- Name: price_bars_2024_07_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_07_pkey;


--
-- Name: price_bars_2024_07_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_07_symbol_ts_idx;


--
-- Name: price_bars_2024_07_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_07_symbol_ts_idx1;


--
-- Name: price_bars_2024_07_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_07_ts_idx;


--
-- Name: price_bars_2024_08_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_08_contract_idx;


--
-- Name: price_bars_2024_08_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_08_pkey;


--
-- Name: price_bars_2024_08_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_08_symbol_ts_idx;


--
-- Name: price_bars_2024_08_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_08_symbol_ts_idx1;


--
-- Name: price_bars_2024_08_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_08_ts_idx;


--
-- Name: price_bars_2024_09_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_09_contract_idx;


--
-- Name: price_bars_2024_09_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_09_pkey;


--
-- Name: price_bars_2024_09_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_09_symbol_ts_idx;


--
-- Name: price_bars_2024_09_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_09_symbol_ts_idx1;


--
-- Name: price_bars_2024_09_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_09_ts_idx;


--
-- Name: price_bars_2024_10_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_10_contract_idx;


--
-- Name: price_bars_2024_10_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_10_pkey;


--
-- Name: price_bars_2024_10_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_10_symbol_ts_idx;


--
-- Name: price_bars_2024_10_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_10_symbol_ts_idx1;


--
-- Name: price_bars_2024_10_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_10_ts_idx;


--
-- Name: price_bars_2024_11_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_11_contract_idx;


--
-- Name: price_bars_2024_11_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_11_pkey;


--
-- Name: price_bars_2024_11_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_11_symbol_ts_idx;


--
-- Name: price_bars_2024_11_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_11_symbol_ts_idx1;


--
-- Name: price_bars_2024_11_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_11_ts_idx;


--
-- Name: price_bars_2024_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2024_12_contract_idx;


--
-- Name: price_bars_2024_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2024_12_pkey;


--
-- Name: price_bars_2024_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2024_12_symbol_ts_idx;


--
-- Name: price_bars_2024_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2024_12_symbol_ts_idx1;


--
-- Name: price_bars_2024_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2024_12_ts_idx;


--
-- Name: price_bars_2025_01_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_01_contract_idx;


--
-- Name: price_bars_2025_01_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_01_pkey;


--
-- Name: price_bars_2025_01_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_01_symbol_ts_idx;


--
-- Name: price_bars_2025_01_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_01_symbol_ts_idx1;


--
-- Name: price_bars_2025_01_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_01_ts_idx;


--
-- Name: price_bars_2025_02_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_02_contract_idx;


--
-- Name: price_bars_2025_02_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_02_pkey;


--
-- Name: price_bars_2025_02_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_02_symbol_ts_idx;


--
-- Name: price_bars_2025_02_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_02_symbol_ts_idx1;


--
-- Name: price_bars_2025_02_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_02_ts_idx;


--
-- Name: price_bars_2025_03_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_03_contract_idx;


--
-- Name: price_bars_2025_03_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_03_pkey;


--
-- Name: price_bars_2025_03_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_03_symbol_ts_idx;


--
-- Name: price_bars_2025_03_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_03_symbol_ts_idx1;


--
-- Name: price_bars_2025_03_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_03_ts_idx;


--
-- Name: price_bars_2025_04_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_04_contract_idx;


--
-- Name: price_bars_2025_04_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_04_pkey;


--
-- Name: price_bars_2025_04_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_04_symbol_ts_idx;


--
-- Name: price_bars_2025_04_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_04_symbol_ts_idx1;


--
-- Name: price_bars_2025_04_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_04_ts_idx;


--
-- Name: price_bars_2025_05_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_05_contract_idx;


--
-- Name: price_bars_2025_05_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_05_pkey;


--
-- Name: price_bars_2025_05_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_05_symbol_ts_idx;


--
-- Name: price_bars_2025_05_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_05_symbol_ts_idx1;


--
-- Name: price_bars_2025_05_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_05_ts_idx;


--
-- Name: price_bars_2025_06_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_06_contract_idx;


--
-- Name: price_bars_2025_06_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_06_pkey;


--
-- Name: price_bars_2025_06_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_06_symbol_ts_idx;


--
-- Name: price_bars_2025_06_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_06_symbol_ts_idx1;


--
-- Name: price_bars_2025_06_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_06_ts_idx;


--
-- Name: price_bars_2025_07_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_07_contract_idx;


--
-- Name: price_bars_2025_07_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_07_pkey;


--
-- Name: price_bars_2025_07_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_07_symbol_ts_idx;


--
-- Name: price_bars_2025_07_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_07_symbol_ts_idx1;


--
-- Name: price_bars_2025_07_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_07_ts_idx;


--
-- Name: price_bars_2025_08_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_08_contract_idx;


--
-- Name: price_bars_2025_08_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_08_pkey;


--
-- Name: price_bars_2025_08_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_08_symbol_ts_idx;


--
-- Name: price_bars_2025_08_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_08_symbol_ts_idx1;


--
-- Name: price_bars_2025_08_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_08_ts_idx;


--
-- Name: price_bars_2025_09_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_09_contract_idx;


--
-- Name: price_bars_2025_09_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_09_pkey;


--
-- Name: price_bars_2025_09_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_09_symbol_ts_idx;


--
-- Name: price_bars_2025_09_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_09_symbol_ts_idx1;


--
-- Name: price_bars_2025_09_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_09_ts_idx;


--
-- Name: price_bars_2025_10_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_10_contract_idx;


--
-- Name: price_bars_2025_10_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_10_pkey;


--
-- Name: price_bars_2025_10_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_10_symbol_ts_idx;


--
-- Name: price_bars_2025_10_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_10_symbol_ts_idx1;


--
-- Name: price_bars_2025_10_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_10_ts_idx;


--
-- Name: price_bars_2025_11_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_11_contract_idx;


--
-- Name: price_bars_2025_11_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_11_pkey;


--
-- Name: price_bars_2025_11_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_11_symbol_ts_idx;


--
-- Name: price_bars_2025_11_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_11_symbol_ts_idx1;


--
-- Name: price_bars_2025_11_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_11_ts_idx;


--
-- Name: price_bars_2025_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2025_12_contract_idx;


--
-- Name: price_bars_2025_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2025_12_pkey;


--
-- Name: price_bars_2025_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2025_12_symbol_ts_idx;


--
-- Name: price_bars_2025_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2025_12_symbol_ts_idx1;


--
-- Name: price_bars_2025_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2025_12_ts_idx;


--
-- Name: price_bars_2026_01_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_01_contract_idx;


--
-- Name: price_bars_2026_01_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_01_pkey;


--
-- Name: price_bars_2026_01_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_01_symbol_ts_idx;


--
-- Name: price_bars_2026_01_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_01_symbol_ts_idx1;


--
-- Name: price_bars_2026_01_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_01_ts_idx;


--
-- Name: price_bars_2026_02_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_02_contract_idx;


--
-- Name: price_bars_2026_02_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_02_pkey;


--
-- Name: price_bars_2026_02_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_02_symbol_ts_idx;


--
-- Name: price_bars_2026_02_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_02_symbol_ts_idx1;


--
-- Name: price_bars_2026_02_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_02_ts_idx;


--
-- Name: price_bars_2026_03_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_03_contract_idx;


--
-- Name: price_bars_2026_03_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_03_pkey;


--
-- Name: price_bars_2026_03_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_03_symbol_ts_idx;


--
-- Name: price_bars_2026_03_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_03_symbol_ts_idx1;


--
-- Name: price_bars_2026_03_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_03_ts_idx;


--
-- Name: price_bars_2026_04_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_04_contract_idx;


--
-- Name: price_bars_2026_04_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_04_pkey;


--
-- Name: price_bars_2026_04_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_04_symbol_ts_idx;


--
-- Name: price_bars_2026_04_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_04_symbol_ts_idx1;


--
-- Name: price_bars_2026_04_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_04_ts_idx;


--
-- Name: price_bars_2026_05_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_05_contract_idx;


--
-- Name: price_bars_2026_05_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_05_pkey;


--
-- Name: price_bars_2026_05_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_05_symbol_ts_idx;


--
-- Name: price_bars_2026_05_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_05_symbol_ts_idx1;


--
-- Name: price_bars_2026_05_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_05_ts_idx;


--
-- Name: price_bars_2026_06_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_06_contract_idx;


--
-- Name: price_bars_2026_06_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_06_pkey;


--
-- Name: price_bars_2026_06_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_06_symbol_ts_idx;


--
-- Name: price_bars_2026_06_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_06_symbol_ts_idx1;


--
-- Name: price_bars_2026_06_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_06_ts_idx;


--
-- Name: price_bars_2026_07_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_07_contract_idx;


--
-- Name: price_bars_2026_07_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_07_pkey;


--
-- Name: price_bars_2026_07_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_07_symbol_ts_idx;


--
-- Name: price_bars_2026_07_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_07_symbol_ts_idx1;


--
-- Name: price_bars_2026_07_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_07_ts_idx;


--
-- Name: price_bars_2026_08_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_08_contract_idx;


--
-- Name: price_bars_2026_08_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_08_pkey;


--
-- Name: price_bars_2026_08_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_08_symbol_ts_idx;


--
-- Name: price_bars_2026_08_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_08_symbol_ts_idx1;


--
-- Name: price_bars_2026_08_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_08_ts_idx;


--
-- Name: price_bars_2026_09_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_09_contract_idx;


--
-- Name: price_bars_2026_09_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_09_pkey;


--
-- Name: price_bars_2026_09_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_09_symbol_ts_idx;


--
-- Name: price_bars_2026_09_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_09_symbol_ts_idx1;


--
-- Name: price_bars_2026_09_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_09_ts_idx;


--
-- Name: price_bars_2026_10_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_10_contract_idx;


--
-- Name: price_bars_2026_10_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_10_pkey;


--
-- Name: price_bars_2026_10_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_10_symbol_ts_idx;


--
-- Name: price_bars_2026_10_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_10_symbol_ts_idx1;


--
-- Name: price_bars_2026_10_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_10_ts_idx;


--
-- Name: price_bars_2026_11_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_11_contract_idx;


--
-- Name: price_bars_2026_11_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_11_pkey;


--
-- Name: price_bars_2026_11_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_11_symbol_ts_idx;


--
-- Name: price_bars_2026_11_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_11_symbol_ts_idx1;


--
-- Name: price_bars_2026_11_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_11_ts_idx;


--
-- Name: price_bars_2026_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2026_12_contract_idx;


--
-- Name: price_bars_2026_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2026_12_pkey;


--
-- Name: price_bars_2026_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2026_12_symbol_ts_idx;


--
-- Name: price_bars_2026_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2026_12_symbol_ts_idx1;


--
-- Name: price_bars_2026_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2026_12_ts_idx;


--
-- Name: price_bars_2027_01_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_01_contract_idx;


--
-- Name: price_bars_2027_01_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_01_pkey;


--
-- Name: price_bars_2027_01_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_01_symbol_ts_idx;


--
-- Name: price_bars_2027_01_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_01_symbol_ts_idx1;


--
-- Name: price_bars_2027_01_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_01_ts_idx;


--
-- Name: price_bars_2027_02_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_02_contract_idx;


--
-- Name: price_bars_2027_02_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_02_pkey;


--
-- Name: price_bars_2027_02_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_02_symbol_ts_idx;


--
-- Name: price_bars_2027_02_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_02_symbol_ts_idx1;


--
-- Name: price_bars_2027_02_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_02_ts_idx;


--
-- Name: price_bars_2027_03_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_03_contract_idx;


--
-- Name: price_bars_2027_03_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_03_pkey;


--
-- Name: price_bars_2027_03_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_03_symbol_ts_idx;


--
-- Name: price_bars_2027_03_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_03_symbol_ts_idx1;


--
-- Name: price_bars_2027_03_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_03_ts_idx;


--
-- Name: price_bars_2027_04_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_04_contract_idx;


--
-- Name: price_bars_2027_04_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_04_pkey;


--
-- Name: price_bars_2027_04_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_04_symbol_ts_idx;


--
-- Name: price_bars_2027_04_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_04_symbol_ts_idx1;


--
-- Name: price_bars_2027_04_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_04_ts_idx;


--
-- Name: price_bars_2027_05_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_05_contract_idx;


--
-- Name: price_bars_2027_05_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_05_pkey;


--
-- Name: price_bars_2027_05_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_05_symbol_ts_idx;


--
-- Name: price_bars_2027_05_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_05_symbol_ts_idx1;


--
-- Name: price_bars_2027_05_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_05_ts_idx;


--
-- Name: price_bars_2027_06_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_06_contract_idx;


--
-- Name: price_bars_2027_06_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_06_pkey;


--
-- Name: price_bars_2027_06_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_06_symbol_ts_idx;


--
-- Name: price_bars_2027_06_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_06_symbol_ts_idx1;


--
-- Name: price_bars_2027_06_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_06_ts_idx;


--
-- Name: price_bars_2027_07_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_07_contract_idx;


--
-- Name: price_bars_2027_07_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_07_pkey;


--
-- Name: price_bars_2027_07_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_07_symbol_ts_idx;


--
-- Name: price_bars_2027_07_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_07_symbol_ts_idx1;


--
-- Name: price_bars_2027_07_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_07_ts_idx;


--
-- Name: price_bars_2027_08_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_08_contract_idx;


--
-- Name: price_bars_2027_08_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_08_pkey;


--
-- Name: price_bars_2027_08_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_08_symbol_ts_idx;


--
-- Name: price_bars_2027_08_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_08_symbol_ts_idx1;


--
-- Name: price_bars_2027_08_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_08_ts_idx;


--
-- Name: price_bars_2027_09_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_09_contract_idx;


--
-- Name: price_bars_2027_09_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_09_pkey;


--
-- Name: price_bars_2027_09_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_09_symbol_ts_idx;


--
-- Name: price_bars_2027_09_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_09_symbol_ts_idx1;


--
-- Name: price_bars_2027_09_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_09_ts_idx;


--
-- Name: price_bars_2027_10_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_10_contract_idx;


--
-- Name: price_bars_2027_10_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_10_pkey;


--
-- Name: price_bars_2027_10_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_10_symbol_ts_idx;


--
-- Name: price_bars_2027_10_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_10_symbol_ts_idx1;


--
-- Name: price_bars_2027_10_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_10_ts_idx;


--
-- Name: price_bars_2027_11_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_11_contract_idx;


--
-- Name: price_bars_2027_11_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_11_pkey;


--
-- Name: price_bars_2027_11_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_11_symbol_ts_idx;


--
-- Name: price_bars_2027_11_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_11_symbol_ts_idx1;


--
-- Name: price_bars_2027_11_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_11_ts_idx;


--
-- Name: price_bars_2027_12_contract_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_contract ATTACH PARTITION public.price_bars_2027_12_contract_idx;


--
-- Name: price_bars_2027_12_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.price_bars_new_pkey ATTACH PARTITION public.price_bars_2027_12_pkey;


--
-- Name: price_bars_2027_12_symbol_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_ts ATTACH PARTITION public.price_bars_2027_12_symbol_ts_idx;


--
-- Name: price_bars_2027_12_symbol_ts_idx1; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_symbol_date ATTACH PARTITION public.price_bars_2027_12_symbol_ts_idx1;


--
-- Name: price_bars_2027_12_ts_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_price_bars_new_ts ATTACH PARTITION public.price_bars_2027_12_ts_idx;


--
-- Name: daily_logs update_daily_logs_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_daily_logs_updated_at BEFORE UPDATE ON public.daily_logs FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: trades update_trades_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_trades_updated_at BEFORE UPDATE ON public.trades FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: user_regime_calls urc_no_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER urc_no_change BEFORE DELETE OR UPDATE ON public.user_regime_calls FOR EACH ROW EXECUTE FUNCTION public.urc_forbid_change();


--
-- Name: fire_vx_tags fire_vx_tags_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_vx_tags
    ADD CONSTRAINT fire_vx_tags_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id) ON DELETE CASCADE;


--
-- Name: mining_candidate_history mining_candidate_history_candidate_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mining_candidate_history
    ADD CONSTRAINT mining_candidate_history_candidate_id_fkey FOREIGN KEY (candidate_id) REFERENCES public.mining_candidates(id) ON DELETE RESTRICT;


--
-- Name: ml_verdicts ml_verdicts_model_version_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_verdicts
    ADD CONSTRAINT ml_verdicts_model_version_fkey FOREIGN KEY (model_version) REFERENCES public.ml_models(model_version);


--
-- Name: order_placements order_placements_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_placements
    ADD CONSTRAINT order_placements_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id);


--
-- Name: setup_outcome_backtest setup_outcome_backtest_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.setup_outcome_backtest
    ADD CONSTRAINT setup_outcome_backtest_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id) ON DELETE CASCADE;


--
-- Name: trade_feedback trade_feedback_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_feedback
    ADD CONSTRAINT trade_feedback_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id);


--
-- Name: trade_timeline_events trade_timeline_events_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trade_timeline_events
    ADD CONSTRAINT trade_timeline_events_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id);


--
-- Name: trades trades_log_date_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trades
    ADD CONSTRAINT trades_log_date_fkey FOREIGN KEY (log_date) REFERENCES public.daily_logs(log_date) ON DELETE CASCADE;


--
-- Name: vacuum_forward_labels vacuum_forward_labels_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vacuum_forward_labels
    ADD CONSTRAINT vacuum_forward_labels_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.vacuum_live_events(id);


--
-- Name: vol_clock_shadow_events vol_clock_shadow_events_order_placement_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_clock_shadow_events
    ADD CONSTRAINT vol_clock_shadow_events_order_placement_id_fkey FOREIGN KEY (order_placement_id) REFERENCES public.order_placements(id) ON DELETE RESTRICT;


--
-- Name: vol_clock_shadow_events vol_clock_shadow_events_setup_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vol_clock_shadow_events
    ADD CONSTRAINT vol_clock_shadow_events_setup_id_fkey FOREIGN KEY (setup_id) REFERENCES public.active_setups(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--


