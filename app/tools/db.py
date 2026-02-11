import os
import re
import time
from typing import Any, Dict, Optional, Tuple

import psycopg

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|ANALYZE)\b",
    re.IGNORECASE,
)

def _ensure_select_only(sql: str) -> Tuple[bool, Optional[str]]:
    s = sql.strip().rstrip(";")
    if not s:
        return False, "Empty query."
    if not s.lower().startswith("select"):
        return False, "Only SELECT queries are allowed."
    if FORBIDDEN.search(s):
        return False, "Forbidden keyword detected."
    return True, None

def _ensure_limit(sql: str, default_limit: int = 200) -> str:
    s = sql.strip().rstrip(";")
    if re.search(r"\blimit\b", s, re.IGNORECASE):
        return s + ";"
    return f"{s}\nLIMIT {default_limit};"

def run_safe_sql(
    dsn: str,
    sql: str,
    actor: str = "sql_agent",
    default_limit: int = 200,
) -> Dict[str, Any]:
    ok, reason = _ensure_select_only(sql)
    start = time.time()

    with psycopg.connect(dsn) as conn:
        conn.autocommit = True

        if not ok:
            latency_ms = int((time.time() - start) * 1000)
            conn.execute(
                """
                INSERT INTO query_logs(actor, query_text, row_count, latency_ms, blocked, block_reason)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (actor, sql, 0, latency_ms, True, reason),
            )
            return {"ok": False, "error": reason}

        safe_sql = _ensure_limit(sql, default_limit=default_limit)

        try:
            with conn.cursor() as cur:
                cur.execute(safe_sql)
                rows = cur.fetchall()
                cols = [d.name for d in cur.description] if cur.description else []
        except Exception as e:
            latency_ms = int((time.time() - start) * 1000)
            conn.execute(
                """
                INSERT INTO query_logs(actor, query_text, row_count, latency_ms, blocked, block_reason)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (actor, safe_sql, 0, latency_ms, False, f"ERROR: {e}"),
            )
            return {"ok": False, "error": str(e), "sql": safe_sql}

        latency_ms = int((time.time() - start) * 1000)
        conn.execute(
            """
            INSERT INTO query_logs(actor, query_text, row_count, latency_ms, blocked, block_reason)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (actor, safe_sql, len(rows), latency_ms, False, NULL),
        )

    return {"ok": True, "sql": safe_sql, "columns": cols, "rows": rows, "latency_ms": latency_ms}
