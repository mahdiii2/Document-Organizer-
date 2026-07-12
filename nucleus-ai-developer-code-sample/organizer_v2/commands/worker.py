import argparse
import logging
import os
import socket

from ..infrastructure.job_queue import get_job, update_job, wait_for_job
from ..services.processor import process_files


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("organizer-worker")


def process_job(job_id, worker_name):
    job = get_job(job_id)
    if not job or not job.get("payload"):
        logger.warning("Skipping missing job %s", job_id)
        return

    payload = job["payload"]
    update_job(job_id, "processing")
    logger.info("%s processing job %s", worker_name, job_id)

    try:
        result = process_files(
            payload["file_paths"],
            payload["output_dir"],
            postgres_enabled=bool(payload.get("postgres_enabled")),
            job_id=payload.get("job_id", job_id),
        )
        update_job(job_id, "completed", result=result)
        logger.info("%s completed job %s", worker_name, job_id)
    except Exception as exc:
        logger.exception("%s failed job %s", worker_name, job_id)
        update_job(job_id, "failed", error=str(exc))


def run_worker(worker_name):
    logger.info("%s waiting for jobs", worker_name)
    while True:
        job_id = wait_for_job(timeout=5)
        if job_id:
            process_job(job_id, worker_name)


def main():
    parser = argparse.ArgumentParser(description="Run a Document Organizer Redis worker.")
    parser.add_argument("--name", default=f"{socket.gethostname()}-{os.getpid()}")
    args = parser.parse_args()
    run_worker(args.name)


if __name__ == "__main__":
    main()
