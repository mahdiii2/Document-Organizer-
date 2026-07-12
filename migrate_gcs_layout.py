import os
from datetime import datetime
from urllib.parse import urlparse

from google.cloud import storage

from organizer_v2.core.config import GCS_BUCKET, GCS_PREFIX
from organizer_v2.core.metadata import file_hash
from organizer_v2.infrastructure.database import close_connection, get_connection
from organizer_v2.services.storage import upload_to_gcs


def object_name_from_uri(uri):
    prefix = f"gs://{GCS_BUCKET}/"
    return uri[len(prefix):] if uri and uri.startswith(prefix) else ""


def job_id_from_legacy_uri(uri):
    object_name = object_name_from_uri(uri)
    prefix = f"{GCS_PREFIX.strip('/')}/"
    relative = object_name[len(prefix):] if object_name.startswith(prefix) else object_name
    first = relative.split("/", 1)[0]
    return first if first and first not in {"documents", "jobs"} else ""


def migrate_database_references():
    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, original_path, file_extension, file_hash, gcs_source_uri,
               gcs_result_uri, db_updated_at
        FROM documents
        ORDER BY id;
        """
    )
    rows = cur.fetchall()

    for row in rows:
        document_id, original_path, extension, old_hash, source_uri, result_uri, updated_at = row
        new_source_uri = source_uri or ""
        new_hash = old_hash

        if source_uri and f"/{GCS_PREFIX}/documents/" not in source_uri and os.path.isfile(original_path or ""):
            new_hash = file_hash(original_path)
            source_upload = upload_to_gcs(
                original_path,
                object_name=f"documents/{new_hash}/original",
                skip_existing=True,
            )
            new_source_uri = source_upload["gcs_uri"]

        new_result_uri = result_uri or ""
        legacy_job_id = job_id_from_legacy_uri(result_uri)
        old_result_name = object_name_from_uri(result_uri)
        if legacy_job_id and old_result_name:
            old_blob = bucket.blob(old_result_name)
            if old_blob.exists(client):
                timestamp = updated_at if isinstance(updated_at, datetime) else datetime.now()
                new_result_name = (
                    f"{GCS_PREFIX.strip('/')}/jobs/{timestamp:%Y-%m-%d}/"
                    f"{legacy_job_id}/result.json"
                )
                new_blob = bucket.blob(new_result_name)
                if not new_blob.exists(client):
                    bucket.copy_blob(old_blob, bucket, new_result_name)
                new_result_uri = f"gs://{GCS_BUCKET}/{new_result_name}"

        try:
            cur.execute(
                """
                UPDATE documents
                SET file_hash = %s,
                    gcs_source_uri = %s,
                    gcs_result_uri = %s,
                    db_updated_at = CURRENT_TIMESTAMP
                WHERE id = %s;
                """,
                (new_hash, new_source_uri, new_result_uri, document_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            cur.execute("DELETE FROM documents WHERE id = %s;", (document_id,))
            conn.commit()

    cur.close()
    close_connection(conn)


def delete_legacy_objects():
    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET)
    root = GCS_PREFIX.strip("/")
    for blob in client.list_blobs(GCS_BUCKET, prefix=f"{root}/"):
        relative = blob.name[len(root) + 1:]
        top_level = relative.split("/", 1)[0]
        if top_level not in {"documents", "jobs"}:
            blob.delete()


def main():
    if not GCS_BUCKET:
        raise RuntimeError("GCS_BUCKET is not configured.")
    migrate_database_references()
    delete_legacy_objects()
    print("GCS layout migration complete.")


if __name__ == "__main__":
    main()
