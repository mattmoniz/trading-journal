"""Tournament challenger B7 (docs/SHADOW_TOURNAMENT_PREREG_20261125.md Amendment 7, 2026-12-04; user "Yes, option one is fine"): B0 + skip every
opening-hour (09:30-11:00 ET, RTH) fade whose FROZEN Swing10 tag (code_version sw10-v1, table swing10_fade_tags, written by
scripts/swing10_fade_tags.mjs) says the wall ahead is WIDE (tight = false). Untagged fires are never skipped. BLIND until Swing10's own
forward read (SWING10_REGIME_PREREG A7) reaches its 40-day futility checkpoint (forward_shadow_counts.json swing10Tag.days >= 40): until then
the tournament shows counts only for this slot and it takes no part in Holm, kill or promote."""
import pandas as pd
import psycopg2

import engine_b_ml as EB

CODE_VERSION = 'sw10-v1'


def load_tags():
    e = EB.load_env()
    conn = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'],
                            user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        return pd.read_sql("SELECT setup_id, tight, open_window FROM swing10_fade_tags WHERE code_version = %s", conn, params=(CODE_VERSION,))
    finally:
        conn.close()


def skip_ids(df, cfg=None, tags=None):
    if len(df) == 0:
        return set()
    t = load_tags() if tags is None else tags
    wide = t[(t.open_window.astype(bool)) & (~t.tight.astype(bool))].setup_id.astype(int)
    return set(int(i) for i in df['id'].astype(int)) & set(wide.tolist())
