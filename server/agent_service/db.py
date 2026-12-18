"""A small database layer: SQLite in memory by default, PostgreSQL when a postgresql:// URL is given.

Both return rows that can be read by position, by column name, or turned into a dict. Each PostgreSQL
connection works in its own schema, so demo data from different runs never mixes."""
from __future__ import annotations

import re
import sqlite3
import uuid


class Row(tuple):
    """A result row readable by position or by column name, like sqlite3.Row."""

    def __new__(cls, cols, values):
        row = super().__new__(cls, values)
        row._cols = tuple(cols)
        return row

    def __getitem__(self, key):
        if isinstance(key, str):
            return tuple.__getitem__(self, self._cols.index(key))
        return tuple.__getitem__(self, key)

    def keys(self) -> list[str]:
        return list(self._cols)


def _pg_rows(cursor):
    cols = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(cols, values)


class Database:
    def __init__(self, url: str | None = None):
        self.kind = "postgres" if url and url.startswith(("postgres://", "postgresql://")) else "sqlite"
        self.schema = None
        if self.kind == "sqlite":
            self.conn = sqlite3.connect(":memory:", check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            return
        import psycopg
        self.conn = psycopg.connect(url, row_factory=_pg_rows)
        self.conn.execute("SET client_encoding TO 'UTF8'")          # text comes back as str even on SQL_ASCII servers
        self.schema = f"agent_{uuid.uuid4().hex[:12]}"
        self.conn.execute(f'CREATE SCHEMA "{self.schema}"')
        self.conn.execute(f'SET search_path TO "{self.schema}"')
        self.conn.commit()

    def execute(self, sql: str, params: tuple = ()):
        if self.kind == "postgres":
            sql = re.sub(r"\?", "%s", sql)            # our SQL has no literal question marks
        return self.conn.execute(sql, params)

    def script(self, sql: str) -> None:
        for statement in (s.strip() for s in sql.split(";")):
            if statement:
                self.execute(statement)
        self.commit()

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        if self.kind == "postgres":
            self.conn.rollback()
            self.conn.execute(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE')
            self.conn.commit()
        self.conn.close()
