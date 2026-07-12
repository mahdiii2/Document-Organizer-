import argparse

from ..services.processor import process_files


def main():
    parser = argparse.ArgumentParser(description="Document organizer v2: direct AI vision, GCS, and database.")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--job-id", default="local")
    parser.add_argument("--postgres", action="store_true")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()

    process_files(args.files, args.output_dir, postgres_enabled=args.postgres, job_id=args.job_id)
    print("DONE")


if __name__ == "__main__":
    main()
