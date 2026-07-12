import atexit
import json
from queue import Empty, Full, LifoQueue

from ..core.config import CLOUD_SQL_CONNECTION_NAME, DATABASE_POOL_SIZE, POSTGRES_CONFIG
from .search_cache import invalidate_document_searches


_cloud_sql_connector = None
_connection_pool = LifoQueue(maxsize=DATABASE_POOL_SIZE)


def get_cloud_sql_connector():
    global _cloud_sql_connector
    if _cloud_sql_connector is None:
        from google.cloud.sql.connector import Connector

        _cloud_sql_connector = Connector()
    return _cloud_sql_connector


def close_cloud_sql_connector():
    global _cloud_sql_connector
    while True:
        try:
            _connection_pool.get_nowait().close()
        except Empty:
            break
    if _cloud_sql_connector is not None:
        _cloud_sql_connector.close()
        _cloud_sql_connector = None


atexit.register(close_cloud_sql_connector)


PUBLIC_COLUMNS = """
    id,
    file_name,
    file_extension,
    location,
    gcs_source_uri,
    gcs_result_uri,
    source_url,
    result_url,
    gcs_access_mode,
    extraction_method,
    source_reused,
    duplicate_reused,
    analysis_version,
    file_created_at,
    file_modified_at,
    size_kb,
    file_hash,
    characters_extracted,
    summary,
    tags,
    language,
    document_type,
    main_document_date,
    all_detected_dates,
    message_date,
    sender_name,
    receiver_name,
    message_dates,
    sender_names,
    receiver_names,
    messages,
    entities,
    needs_review,
    db_created_at,
    db_updated_at,
    is_deleted,
    deleted_at
"""


def get_connection():
    if CLOUD_SQL_CONNECTION_NAME:
        try:
            return _connection_pool.get_nowait()
        except Empty:
            pass

        return get_cloud_sql_connector().connect(
            CLOUD_SQL_CONNECTION_NAME,
            "pg8000",
            user=POSTGRES_CONFIG["user"],
            password=POSTGRES_CONFIG["password"],
            db=POSTGRES_CONFIG["database"],
        )

    import psycopg2

    return psycopg2.connect(**POSTGRES_CONFIG)


def close_connection(conn):
    if CLOUD_SQL_CONNECTION_NAME:
        try:
            conn.rollback()
            _connection_pool.put_nowait(conn)
            return
        except Full:
            pass
        except Exception:
            pass
    conn.close()


def json_parameter(value):
    if CLOUD_SQL_CONNECTION_NAME:
        return json.dumps(value, ensure_ascii=False)

    from psycopg2.extras import Json

    return Json(value)


def init_database():
    query = """
    CREATE TABLE IF NOT EXISTS documents (
        id SERIAL PRIMARY KEY,
        file_name TEXT NOT NULL,
        file_extension TEXT,
        original_path TEXT,
        folder_path TEXT,
        location TEXT,
        gcs_source_uri TEXT,
        gcs_result_uri TEXT,
        source_url TEXT,
        result_url TEXT,
        gcs_access_mode TEXT,
        extraction_method TEXT,
        source_reused BOOLEAN DEFAULT FALSE,
        duplicate_reused BOOLEAN DEFAULT FALSE,
        analysis_version TEXT,
        file_created_at TIMESTAMP,
        file_modified_at TIMESTAMP,
        size_kb NUMERIC,
        file_hash TEXT UNIQUE,
        characters_extracted INTEGER,
        summary TEXT,
        tags JSONB,
        language TEXT,
        document_type TEXT,
        main_document_date TEXT,
        all_detected_dates JSONB,
        message_date TEXT,
        sender_name TEXT,
        receiver_name TEXT,
        message_dates JSONB,
        sender_names JSONB,
        receiver_names JSONB,
        messages JSONB,
        entities JSONB,
        needs_review BOOLEAN DEFAULT FALSE,
        raw_ai JSONB,
        db_created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        db_updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        is_deleted BOOLEAN DEFAULT FALSE,
        deleted_at TIMESTAMP
    );
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(query)
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_url TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS result_url TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS gcs_access_mode TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS extraction_method TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_reused BOOLEAN DEFAULT FALSE;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS duplicate_reused BOOLEAN DEFAULT FALSE;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS message_date TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS sender_name TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS receiver_name TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS message_dates JSONB;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS sender_names JSONB;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS receiver_names JSONB;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS messages JSONB;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS analysis_version TEXT;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN DEFAULT FALSE;")
    cur.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP;")
    cur.execute(
        "UPDATE documents SET is_deleted = (deleted_at IS NOT NULL) "
        "WHERE is_deleted IS DISTINCT FROM (deleted_at IS NOT NULL);"
    )
    cur.execute("CREATE INDEX IF NOT EXISTS documents_type_idx ON documents (document_type);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_language_idx ON documents (language);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_review_idx ON documents (needs_review);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_updated_idx ON documents (db_updated_at DESC);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_deleted_idx ON documents (deleted_at);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_tags_idx ON documents USING GIN (tags);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_senders_idx ON documents USING GIN (sender_names);")
    cur.execute("CREATE INDEX IF NOT EXISTS documents_receivers_idx ON documents USING GIN (receiver_names);")
    conn.commit()
    cur.close()
    close_connection(conn)


def row_to_dict(cur, row):
    if not row:
        return None
    columns = [
        description.name if hasattr(description, "name") else description[0]
        for description in cur.description
    ]
    return dict(zip(columns, row))


def list_documents(limit=100, offset=0):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT {PUBLIC_COLUMNS}
        FROM documents
        WHERE is_deleted = FALSE
        ORDER BY db_updated_at DESC
        LIMIT %s OFFSET %s;
        """,
        (limit, offset),
    )
    rows = [row_to_dict(cur, row) for row in cur.fetchall()]
    cur.close()
    close_connection(conn)
    return rows


def _text_date_sql(column):
    month_sql = f"""
        CASE
            WHEN LOWER({column}) LIKE '%janv%' OR LOWER({column}) LIKE '%january%' THEN 1
            WHEN LOWER({column}) LIKE '%févr%' OR LOWER({column}) LIKE '%fevr%'
                OR LOWER({column}) LIKE '%february%' THEN 2
            WHEN LOWER({column}) LIKE '%mars%' OR LOWER({column}) LIKE '%march%' THEN 3
            WHEN LOWER({column}) LIKE '%avr%' OR LOWER({column}) LIKE '%april%' THEN 4
            WHEN LOWER({column}) LIKE '%mai%' OR LOWER({column}) LIKE '%may%' THEN 5
            WHEN LOWER({column}) LIKE '%juin%' OR LOWER({column}) LIKE '%june%' THEN 6
            WHEN LOWER({column}) LIKE '%juil%' OR LOWER({column}) LIKE '%july%' THEN 7
            WHEN LOWER({column}) LIKE '%août%' OR LOWER({column}) LIKE '%aout%'
                OR LOWER({column}) LIKE '%august%' THEN 8
            WHEN LOWER({column}) LIKE '%sept%' THEN 9
            WHEN LOWER({column}) LIKE '%oct%' THEN 10
            WHEN LOWER({column}) LIKE '%nov%' THEN 11
            WHEN LOWER({column}) LIKE '%déc%' OR LOWER({column}) LIKE '%dec%' THEN 12
        END
    """
    return f"""
        CASE
            WHEN {column} ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}'
                THEN TO_DATE(SUBSTRING({column} FROM 1 FOR 10), 'YYYY-MM-DD')
            WHEN {column} ~ '^\\d{{1,2}}/\\d{{1,2}}/\\d{{4}}'
                THEN TO_DATE(SUBSTRING({column} FROM '^\\d{{1,2}}/\\d{{1,2}}/\\d{{4}}'), 'DD/MM/YYYY')
            WHEN {column} ~* '^\\d{{1,2}}\\s+.+\\s+\\d{{4}}'
                AND ({month_sql}) IS NOT NULL
                THEN MAKE_DATE(
                    SUBSTRING({column} FROM '(\\d{{4}})\\s*$')::integer,
                    ({month_sql}),
                    SUBSTRING({column} FROM '^\\s*(\\d{{1,2}})')::integer
                )
            ELSE NULL
        END
    """


def search_documents(
    query="",
    document_type="",
    language="",
    sender="",
    recipient="",
    tag="",
    file_extension="",
    date_from="",
    date_to="",
    needs_review=None,
    is_deleted=False,
    sort="updated_desc",
    limit=100,
    offset=0,
):
    clauses = ["is_deleted = %s"]
    params = [is_deleted]

    if query:
        clauses.append(
            """
            (
                file_name ILIKE %s OR summary ILIKE %s OR document_type ILIKE %s
                OR language ILIKE %s OR tags::text ILIKE %s OR entities::text ILIKE %s
                OR sender_names::text ILIKE %s OR receiver_names::text ILIKE %s
                OR messages::text ILIKE %s
            )
            """
        )
        needle = f"%{query}%"
        params.extend([needle] * 9)
    if document_type:
        clauses.append("document_type = %s")
        params.append(document_type)
    if language:
        clauses.append("language ILIKE %s")
        params.append(f"%{language}%")
    if sender:
        clauses.append("sender_names::text ILIKE %s")
        params.append(f"%{sender}%")
    if recipient:
        clauses.append("receiver_names::text ILIKE %s")
        params.append(f"%{recipient}%")
    if tag:
        clauses.append("tags @> %s::jsonb")
        params.append(json.dumps([tag], ensure_ascii=False))
    if file_extension:
        clauses.append("LOWER(file_extension) = %s")
        params.append(file_extension.lower())
    if date_from:
        clauses.append("db_updated_at::date >= %s")
        params.append(date_from)
    if date_to:
        clauses.append("db_updated_at::date <= %s")
        params.append(date_to)
    if needs_review is not None:
        clauses.append("needs_review = %s")
        params.append(needs_review)
    where_sql = f"WHERE {' AND '.join(clauses)}"
    order_by = {
        "updated_asc": "db_updated_at ASC",
        "document_desc": f"{_text_date_sql('main_document_date')} DESC NULLS LAST, db_updated_at DESC",
        "name_asc": "LOWER(file_name) ASC",
    }.get(sort, "db_updated_at DESC")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"""
        WITH filtered AS (
            SELECT
                {PUBLIC_COLUMNS},
                COUNT(*) OVER() AS _total
            FROM documents
            {where_sql}
            ORDER BY {order_by}
            LIMIT %s OFFSET %s
        ),
        facets AS (
            SELECT
                ARRAY(
                    SELECT DISTINCT document_type
                    FROM documents
                    WHERE deleted_at IS NULL
                        AND document_type IS NOT NULL AND document_type <> ''
                    ORDER BY document_type
                ) AS _document_types,
                ARRAY(
                    SELECT DISTINCT BTRIM(language_part)
                    FROM documents
                    CROSS JOIN LATERAL UNNEST(STRING_TO_ARRAY(language, '/')) AS language_part
                    WHERE deleted_at IS NULL AND BTRIM(language_part) <> ''
                    ORDER BY BTRIM(language_part)
                ) AS _languages,
                ARRAY(
                    SELECT DISTINCT LOWER(file_extension)
                    FROM documents
                    WHERE deleted_at IS NULL
                        AND file_extension IS NOT NULL AND file_extension <> ''
                    ORDER BY LOWER(file_extension)
                ) AS _file_extensions,
                ARRAY(
                    SELECT DISTINCT tag_value
                    FROM documents
                    CROSS JOIN LATERAL JSONB_ARRAY_ELEMENTS_TEXT(COALESCE(tags, '[]'::jsonb)) AS tag_value
                    WHERE deleted_at IS NULL AND tag_value <> ''
                    ORDER BY tag_value
                ) AS _tags,
                ARRAY(
                    SELECT DISTINCT sender_value
                    FROM documents
                    CROSS JOIN LATERAL JSONB_ARRAY_ELEMENTS_TEXT(COALESCE(sender_names, '[]'::jsonb)) AS sender_value
                    WHERE deleted_at IS NULL AND sender_value <> ''
                    ORDER BY sender_value
                ) AS _senders,
                ARRAY(
                    SELECT DISTINCT recipient_value
                    FROM documents
                    CROSS JOIN LATERAL JSONB_ARRAY_ELEMENTS_TEXT(COALESCE(receiver_names, '[]'::jsonb)) AS recipient_value
                    WHERE deleted_at IS NULL AND recipient_value <> ''
                    ORDER BY recipient_value
                ) AS _recipients
        )
        SELECT
            filtered.*,
            facets._document_types,
            facets._languages,
            facets._file_extensions,
            facets._tags,
            facets._senders,
            facets._recipients
        FROM facets
        LEFT JOIN filtered ON TRUE;
        """,
        tuple(params + [limit, offset]),
    )
    rows = [row_to_dict(cur, row) for row in cur.fetchall()]
    document_types = rows[0].pop("_document_types")
    languages = rows[0].pop("_languages")
    file_extensions = rows[0].pop("_file_extensions")
    tags = rows[0].pop("_tags")
    senders = rows[0].pop("_senders")
    recipients = rows[0].pop("_recipients")
    if rows[0]["id"] is None:
        rows = []
        total = 0
    else:
        total = rows[0].pop("_total")
        for row in rows[1:]:
            row.pop("_total")
            row.pop("_document_types")
            row.pop("_languages")
            row.pop("_file_extensions")
            row.pop("_tags")
            row.pop("_senders")
            row.pop("_recipients")
    cur.close()
    close_connection(conn)
    return {
        "documents": rows,
        "total": total,
        "document_types": document_types,
        "languages": languages,
        "file_extensions": file_extensions,
        "tags": tags,
        "senders": senders,
        "recipients": recipients,
    }


def get_document_by_hash(file_hash):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT {PUBLIC_COLUMNS}
        FROM documents
        WHERE file_hash = %s AND is_deleted = FALSE;
        """,
        (file_hash,),
    )
    item = row_to_dict(cur, cur.fetchone())
    cur.close()
    close_connection(conn)
    return item


def insert_document(item):
    query = """
    INSERT INTO documents (
        file_name, file_extension, original_path, folder_path, location,
        gcs_source_uri, gcs_result_uri, source_url, result_url, gcs_access_mode,
        extraction_method, source_reused, duplicate_reused, analysis_version,
        file_created_at, file_modified_at,
        size_kb, file_hash, characters_extracted, summary, tags, language,
        document_type, main_document_date, all_detected_dates, entities,
        message_date, sender_name, receiver_name, message_dates, sender_names,
        receiver_names, messages, needs_review, raw_ai
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (file_hash) DO UPDATE SET
        file_name = EXCLUDED.file_name,
        file_extension = EXCLUDED.file_extension,
        original_path = EXCLUDED.original_path,
        folder_path = EXCLUDED.folder_path,
        location = EXCLUDED.location,
        gcs_source_uri = EXCLUDED.gcs_source_uri,
        gcs_result_uri = EXCLUDED.gcs_result_uri,
        source_url = EXCLUDED.source_url,
        result_url = EXCLUDED.result_url,
        gcs_access_mode = EXCLUDED.gcs_access_mode,
        extraction_method = EXCLUDED.extraction_method,
        source_reused = EXCLUDED.source_reused,
        duplicate_reused = EXCLUDED.duplicate_reused,
        analysis_version = EXCLUDED.analysis_version,
        file_created_at = EXCLUDED.file_created_at,
        file_modified_at = EXCLUDED.file_modified_at,
        size_kb = EXCLUDED.size_kb,
        characters_extracted = EXCLUDED.characters_extracted,
        summary = EXCLUDED.summary,
        tags = EXCLUDED.tags,
        language = EXCLUDED.language,
        document_type = EXCLUDED.document_type,
        main_document_date = EXCLUDED.main_document_date,
        all_detected_dates = EXCLUDED.all_detected_dates,
        entities = EXCLUDED.entities,
        message_date = EXCLUDED.message_date,
        sender_name = EXCLUDED.sender_name,
        receiver_name = EXCLUDED.receiver_name,
        message_dates = EXCLUDED.message_dates,
        sender_names = EXCLUDED.sender_names,
        receiver_names = EXCLUDED.receiver_names,
        messages = EXCLUDED.messages,
        needs_review = EXCLUDED.needs_review,
        raw_ai = EXCLUDED.raw_ai,
        is_deleted = FALSE,
        deleted_at = NULL,
        db_updated_at = CURRENT_TIMESTAMP;
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        query,
        (
            item["file_name"],
            item["file_extension"],
            item["original_path"],
            item["folder_path"],
            item["location"],
            item.get("gcs_source_uri", ""),
            item.get("gcs_result_uri", ""),
            item.get("source_url", ""),
            item.get("result_url", ""),
            item.get("gcs_access_mode", ""),
            item.get("extraction_method", ""),
            item.get("source_reused", False),
            item.get("duplicate_reused", False),
            item.get("analysis_version", ""),
            item["file_created_at"],
            item["file_modified_at"],
            item["size_kb"],
            item["file_hash"],
            item["characters_extracted"],
            item["summary"],
            json_parameter(item["tags"]),
            item["language"],
            item["document_type"],
            item["main_document_date"],
            json_parameter(item["all_detected_dates"]),
            json_parameter(item["entities"]),
            item.get("message_date", ""),
            item.get("sender_name", ""),
            item.get("receiver_name", ""),
            json_parameter(item.get("message_dates", [])),
            json_parameter(item.get("sender_names", [])),
            json_parameter(item.get("receiver_names", [])),
            json_parameter(item.get("messages", [])),
            item["needs_review"],
            json_parameter(item.get("raw_ai", {})),
        ),
    )
    conn.commit()
    cur.close()
    close_connection(conn)
    invalidate_document_searches()


EDITABLE_DOCUMENT_FIELDS = {
    "summary",
    "tags",
    "language",
    "document_type",
    "main_document_date",
    "sender_names",
    "receiver_names",
    "needs_review",
}

JSON_DOCUMENT_FIELDS = {"tags", "sender_names", "receiver_names"}


def update_document_metadata(file_hash, changes):
    updates = {
        key: value
        for key, value in changes.items()
        if key in EDITABLE_DOCUMENT_FIELDS
    }
    if not updates:
        return get_document_by_hash(file_hash)

    assignments = []
    parameters = []
    for field, value in updates.items():
        assignments.append(f"{field} = %s")
        parameters.append(json_parameter(value) if field in JSON_DOCUMENT_FIELDS else value)

    if "sender_names" in updates:
        assignments.append("sender_name = %s")
        parameters.append(updates["sender_names"][0] if updates["sender_names"] else "")
    if "receiver_names" in updates:
        assignments.append("receiver_name = %s")
        parameters.append(updates["receiver_names"][0] if updates["receiver_names"] else "")

    assignments.append("db_updated_at = CURRENT_TIMESTAMP")
    parameters.append(file_hash)

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"""
        UPDATE documents
        SET {", ".join(assignments)}
        WHERE file_hash = %s AND is_deleted = FALSE
        RETURNING {PUBLIC_COLUMNS};
        """,
        tuple(parameters),
    )
    item = row_to_dict(cur, cur.fetchone())
    conn.commit()
    cur.close()
    close_connection(conn)
    if item:
        invalidate_document_searches()
    return item


def soft_delete_document(file_hash):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE documents
        SET is_deleted = TRUE,
            deleted_at = CURRENT_TIMESTAMP,
            db_updated_at = CURRENT_TIMESTAMP
        WHERE file_hash = %s AND is_deleted = FALSE
        RETURNING file_hash, is_deleted, deleted_at;
        """,
        (file_hash,),
    )
    deleted = row_to_dict(cur, cur.fetchone())
    conn.commit()
    cur.close()
    close_connection(conn)
    if deleted:
        invalidate_document_searches()
    return deleted


def restore_document(file_hash):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"""
        UPDATE documents
        SET is_deleted = FALSE,
            deleted_at = NULL,
            db_updated_at = CURRENT_TIMESTAMP
        WHERE file_hash = %s AND is_deleted = TRUE
        RETURNING {PUBLIC_COLUMNS};
        """,
        (file_hash,),
    )
    restored = row_to_dict(cur, cur.fetchone())
    conn.commit()
    cur.close()
    close_connection(conn)
    if restored:
        invalidate_document_searches()
    return restored
