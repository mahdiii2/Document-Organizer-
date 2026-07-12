import os
from datetime import timedelta

from ..core.config import (
    ENABLE_GCS,
    GCS_BUCKET,
    GCS_PREFIX,
    GCS_SIGNED_URL_EXPIRATION_SECONDS,
    GCS_URL_MODE,
)


def upload_to_gcs(local_path, job_id=None, kind=None, object_name=None, skip_existing=False):
    if not ENABLE_GCS:
        return {
            "gcs_uri": "",
            "object_name": "",
            "access_url": "",
            "access_mode": "local",
            "reused": False,
        }
    if not GCS_BUCKET:
        raise RuntimeError("GCS_BUCKET is required when ENABLE_GCS=true.")

    from google.cloud import storage

    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET)
    relative_name = object_name or "/".join(
        part.strip("/")
        for part in (job_id, kind, os.path.basename(local_path))
        if part
    )
    object_name = "/".join(
        part.strip("/")
        for part in (GCS_PREFIX, relative_name)
        if part
    )
    blob = bucket.blob(object_name)
    reused = bool(skip_existing and blob.exists(client))
    if not reused:
        blob.upload_from_filename(local_path)

    access_url = ""
    if GCS_URL_MODE == "public":
        blob.make_public()
        access_url = blob.public_url
    elif GCS_URL_MODE == "signed":
        access_url = blob.generate_signed_url(
            expiration=timedelta(seconds=GCS_SIGNED_URL_EXPIRATION_SECONDS),
            method="GET",
        )

    return {
        "gcs_uri": f"gs://{GCS_BUCKET}/{object_name}",
        "object_name": object_name,
        "access_url": access_url,
        "access_mode": GCS_URL_MODE,
        "reused": reused,
    }
