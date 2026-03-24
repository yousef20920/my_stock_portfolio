"""
Small persistent key-value cache in Postgres.

Used to avoid repeated expensive external API calls (news/search/AI summaries).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from db import get_cursor


def _ensure_cache_table() -> None:
    with get_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS app_cache (
                cache_key TEXT PRIMARY KEY,
                cache_value_json JSONB NOT NULL,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def set_cache(cache_key: str, value: Any) -> None:
    _ensure_cache_table()
    with get_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO app_cache (cache_key, cache_value_json, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (cache_key)
            DO UPDATE SET cache_value_json = EXCLUDED.cache_value_json, updated_at = NOW()
            """,
            (cache_key, json.dumps(value)),
        )


def get_cache(cache_key: str, max_age_seconds: int | None = None) -> Any | None:
    _ensure_cache_table()
    with get_cursor() as cur:
        if max_age_seconds is not None:
            threshold = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
            cur.execute(
                """
                SELECT cache_value_json
                FROM app_cache
                WHERE cache_key = %s
                  AND updated_at >= %s
                """,
                (cache_key, threshold),
            )
        else:
            cur.execute(
                """
                SELECT cache_value_json
                FROM app_cache
                WHERE cache_key = %s
                """,
                (cache_key,),
            )
        row = cur.fetchone()
        return row["cache_value_json"] if row else None
