"""
Database helpers built around psycopg connection pooling and pgvector.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Json
from psycopg_pool import ConnectionPool


class Database:
    """
    Wraps a psycopg connection pool and exposes helper methods for querying.
    """

    def __init__(self, dsn: str, *, ivfflat_lists: int, ivfflat_probes: int) -> None:
        self.dsn = dsn
        self.ivfflat_lists = ivfflat_lists
        self.ivfflat_probes = ivfflat_probes
        self.pool = ConnectionPool(
            conninfo=dsn,
            min_size=1,
            max_size=10,
        )

    def close(self) -> None:
        self.pool.close()

    def init_schema(self, embedding_dimension: int) -> None:
        """
        Create required extensions, table, and vector index if they don't exist.
        """

        statements = [
            "CREATE EXTENSION IF NOT EXISTS pgcrypto",
            "CREATE EXTENSION IF NOT EXISTS vector",
            """
            CREATE TABLE IF NOT EXISTS storages (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                name TEXT UNIQUE NOT NULL,
                key_salt BYTEA NOT NULL,
                key_hash BYTEA NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            "DO $$ BEGIN IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'storages' AND column_name = 'storage_name') THEN EXECUTE 'ALTER TABLE storages RENAME COLUMN storage_name TO name'; END IF; END $$",
            "ALTER TABLE IF EXISTS storages ADD COLUMN IF NOT EXISTS id UUID",
            "UPDATE storages SET id = gen_random_uuid() WHERE id IS NULL",
            "ALTER TABLE IF EXISTS storages ALTER COLUMN id SET DEFAULT gen_random_uuid()",
            "ALTER TABLE IF EXISTS storages ALTER COLUMN id SET NOT NULL",
            """
            DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'storages'::regclass
                  AND conname = 'storages_name_key'
            ) THEN
                ALTER TABLE storages ADD CONSTRAINT storages_name_key UNIQUE (name);
            END IF;
            END $$
            """,
            """
            DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'storages'::regclass
                  AND contype = 'p'
            ) THEN
                ALTER TABLE storages ADD CONSTRAINT storages_pkey PRIMARY KEY (id);
            END IF;
            END $$;
            """,
            """
            DO $$ DECLARE
                rec record;
            BEGIN
                FOR rec IN
                    SELECT tgname
                    FROM pg_trigger t
                    WHERE t.tgrelid = 'storages'::regclass
                      AND t.tgname LIKE 'RI_ConstraintTrigger_%'
                      AND t.tgconstraint <> 0
                      AND NOT EXISTS (
                          SELECT 1
                          FROM pg_constraint c
                          WHERE c.oid = t.tgconstraint
                      )
                LOOP
                    EXECUTE format('DROP TRIGGER IF EXISTS %I ON storages', rec.tgname);
                END LOOP;
            END $$;
            """,
            sql.SQL(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    storage_id UUID NOT NULL,
                    content TEXT NOT NULL,
                    metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                    embedding vector({dimension}) NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            ).format(dimension=sql.Literal(embedding_dimension)),
            """
            ALTER TABLE IF EXISTS memories
            ADD COLUMN IF NOT EXISTS storage_id UUID
            """,
            """
            DO $$ BEGIN IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'memories' AND column_name = 'storage_name') THEN EXECUTE 'ALTER TABLE memories ADD COLUMN IF NOT EXISTS storage_name TEXT'; END IF; END $$
            """,
            """
            DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'memories' AND column_name = 'storage_name'
            ) THEN
                UPDATE memories SET storage_id = s.id
                FROM storages s
                WHERE memories.storage_id IS NULL
                  AND memories.storage_name IS NOT NULL
                  AND s.name = memories.storage_name;
                ALTER TABLE memories DROP COLUMN storage_name;
            END IF;
            END $$
            """,
            "ALTER TABLE IF EXISTS memories ALTER COLUMN storage_id SET NOT NULL",
            """
            DO $$ DECLARE
                rec record;
            BEGIN
                FOR rec IN
                    SELECT tgname
                    FROM pg_trigger t
                    WHERE t.tgrelid = 'memories'::regclass
                      AND t.tgname LIKE 'RI_ConstraintTrigger_%'
                      AND t.tgconstraint <> 0
                      AND NOT EXISTS (
                          SELECT 1
                          FROM pg_constraint c
                          WHERE c.oid = t.tgconstraint
                      )
                LOOP
                    EXECUTE format('DROP TRIGGER IF EXISTS %I ON memories', rec.tgname);
                END LOOP;
            END $$;
            """,
            "DROP INDEX IF EXISTS idx_memories_embedding",
            sql.SQL(
                """
                CREATE INDEX IF NOT EXISTS idx_memories_embedding
                ON memories
                USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = {lists})
                """
            ).format(lists=sql.Literal(self.ivfflat_lists)),
            """
            CREATE INDEX IF NOT EXISTS idx_memories_storage_created_at
            ON memories (storage_id, created_at DESC)
            """,
            """
            DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'memories'::regclass
                  AND conname = 'memories_storage_id_fkey'
            ) THEN
                ALTER TABLE memories
                ADD CONSTRAINT memories_storage_id_fkey
                FOREIGN KEY (storage_id) REFERENCES storages(id) ON DELETE CASCADE;
            END IF;
            END $$;
            """,
        ]

        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                for statement in statements:
                    cur.execute(statement)
                cur.execute("ANALYZE memories")
            register_vector(conn)
            conn.commit()

    def insert_memory(
        self,
        *,
        storage_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]],
        embedding: List[float],
    ) -> Dict[str, Any]:
        """
        Persist a memory row and return the inserted record.
        """

        with self.pool.connection() as conn:
            register_vector(conn)
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO memories (storage_id, content, metadata, embedding)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, storage_id, content, metadata, created_at
                    """,
                    (storage_id, content, Json(metadata or {}), Vector(embedding)),
                )
                row = cur.fetchone()
            conn.commit()
        return row

    def search_memories(
        self, *, storage_id: str, embedding: List[float], limit: int
    ) -> List[Dict[str, Any]]:
        """
        Return nearest memories ordered by cosine similarity.
        """

        with self.pool.connection() as conn:
            register_vector(conn)
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"SET LOCAL ivfflat.probes = {max(1, self.ivfflat_probes)}"
                )
                cur.execute(
                    """
                    SELECT
                        m.id,
                        m.storage_id,
                        s.name AS storage_name,
                        m.content,
                        m.metadata,
                        m.created_at,
                        1 - (m.embedding <=> %s) AS similarity
                    FROM memories m
                    JOIN storages s ON s.id = m.storage_id
                    WHERE m.storage_id = %s
                    ORDER BY m.embedding <=> %s
                    LIMIT %s
                    """,
                    (Vector(embedding), storage_id, Vector(embedding), limit),
                )
                rows = cur.fetchall()
        return rows

    def update_memory(
        self,
        *,
        storage_id: str,
        memory_id: UUID,
        content: Optional[str],
        metadata: Optional[Dict[str, Any]],
        embedding: Optional[List[float]],
    ) -> Optional[Dict[str, Any]]:
        """
        Update a memory's content and/or metadata. Returns updated record or None if not found.
        """
        with self.pool.connection() as conn:
            register_vector(conn)
            with conn.cursor(row_factory=dict_row) as cur:
                # Build dynamic update query
                updates = []
                params = []
                if content is not None:
                    updates.append("content = %s")
                    params.append(content)
                if metadata is not None:
                    updates.append("metadata = %s")
                    params.append(Json(metadata))
                if embedding is not None:
                    updates.append("embedding = %s")
                    params.append(Vector(embedding))
                
                if not updates:
                    # No updates to make, just fetch the record
                    cur.execute(
                        """
                        SELECT id, storage_id, content, metadata, created_at
                        FROM memories
                        WHERE storage_id = %s AND id = %s
                        """,
                        (storage_id, memory_id),
                    )
                    return cur.fetchone()
                
                params.extend([storage_id, memory_id])
                query = f"""
                    UPDATE memories
                    SET {', '.join(updates)}
                    WHERE storage_id = %s AND id = %s
                    RETURNING id, storage_id, content, metadata, created_at
                """
                cur.execute(query, params)
                row = cur.fetchone()
            conn.commit()
        return row

    def delete_memory(self, *, storage_id: str, memory_id: UUID) -> bool:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM memories
                    WHERE storage_id = %s AND id = %s
                    """,
                    (storage_id, memory_id),
                )
                deleted = cur.rowcount
            conn.commit()
        return deleted > 0

    def get_storage_secret(self, storage_name: str) -> Optional[Dict[str, Any]]:
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, name, key_salt, key_hash
                    FROM storages
                    WHERE name = %s
                    """,
                    (storage_name,),
                )
                return cur.fetchone()

    def upsert_storage_key(
        self, *, storage_name: str, key_salt: bytes, key_hash: bytes
    ) -> str:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO storages (name, key_salt, key_hash)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (name)
                    DO UPDATE SET key_salt = EXCLUDED.key_salt, key_hash = EXCLUDED.key_hash
                    RETURNING id
                    """,
                    (storage_name, key_salt, key_hash),
                )
                storage_id = cur.fetchone()[0]
            conn.commit()
        return str(storage_id)

    def delete_memories_by_content_search(
        self, *, storage_id: str, search_term: str
    ) -> int:
        """
        Delete all memories that contain the search term in their content.
        Returns the number of deleted memories.
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM memories
                    WHERE storage_id = %s
                      AND content ILIKE %s
                    """,
                    (storage_id, f"%{search_term}%"),
                )
                deleted = cur.rowcount
            conn.commit()
        return deleted

    def list_all_memories(self, *, storage_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """
        List all memories for a storage, ordered by creation date (newest first).
        """
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT
                        m.id,
                        m.storage_id,
                        s.name AS storage_name,
                        m.content,
                        m.metadata,
                        m.created_at,
                        1.0 AS similarity
                    FROM memories m
                    JOIN storages s ON s.id = m.storage_id
                    WHERE m.storage_id = %s
                    ORDER BY m.created_at DESC
                    LIMIT %s
                    """,
                    (storage_id, limit),
                )
                return list(cur.fetchall())