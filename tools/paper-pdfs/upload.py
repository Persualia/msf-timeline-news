# /// script
# requires-python = ">=3.13"
# dependencies = ["boto3>=1.35", "python-dotenv>=1.0"]
# ///
"""Uploads msf-times-pdf/ to S3 with the same structure (sepia/, blanco/).

    s3://$AWS_S3_BUCKET/$AWS_S3_PATH<paper>/msf-times-MM-DD.pdf

Reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, AWS_S3_BUCKET and AWS_S3_PATH from
the repository's .env or, for keys it lacks, the environment (values are never printed). Like a
sync: a file already in S3 with the same size is skipped unless --force. Nothing is deleted.

Usage (from the repository root):

    uv run tools/paper-pdfs/upload.py [--paper sepia|blanco] [--force] [--dry-run]
"""

import argparse
import os
import re
import sys
from pathlib import Path

import boto3
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "msf-times-pdf"
PAPERS = ("sepia", "blanco")
NAME = re.compile(r"^msf-times-\d{2}-\d{2}\.pdf$")
KEYS = (
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_REGION",
    "AWS_S3_BUCKET",
    "AWS_S3_PATH",
)


def load_env() -> dict[str, str]:
    # .env first, parsed by python-dotenv (quotes and trailing "# comments" as the shell does).
    # Make's `-include .env` + `export` passes values with their literal quotes, so the process
    # environment is only the fallback for keys .env does not set.
    values = {k: v for k, v in dotenv_values(ROOT / ".env").items() if k in KEYS and v}
    for key in KEYS:
        if key not in values and os.environ.get(key):
            values[key] = os.environ[key]
    missing = [k for k in KEYS if not values.get(k)]
    if missing:
        sys.exit(f"missing in the environment / .env: {', '.join(missing)}")
    return values


def remote_sizes(s3, bucket: str, prefix: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for page in s3.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix=prefix
    ):
        for obj in page.get("Contents", []):
            sizes[obj["Key"]] = obj["Size"]
    return sizes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--paper", choices=PAPERS, help="only this folder (default: both)"
    )
    parser.add_argument(
        "--force", action="store_true", help="upload files that already exist"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="list what would be uploaded"
    )
    args = parser.parse_args()

    env = load_env()
    bucket = env["AWS_S3_BUCKET"]
    base = env["AWS_S3_PATH"].strip("/") + "/"
    s3 = boto3.client(
        "s3",
        region_name=env["AWS_REGION"],
        aws_access_key_id=env["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=env["AWS_SECRET_ACCESS_KEY"],
    )

    uploaded = skipped = failed = 0
    for paper in [args.paper] if args.paper else PAPERS:
        folder = PDF_DIR / paper
        files = (
            sorted(p for p in folder.glob("*.pdf") if NAME.match(p.name))
            if folder.is_dir()
            else []
        )
        prefix = f"{base}{paper}/"
        existing = remote_sizes(s3, bucket, prefix)
        print(
            f"{paper}: {len(files)} local file(s), {len(existing)} already in s3://{bucket}/{prefix}"
        )
        for path in files:
            key = prefix + path.name
            if not args.force and existing.get(key) == path.stat().st_size:
                skipped += 1
                continue
            if args.dry_run:
                print(f"would upload {key}")
                uploaded += 1
                continue
            try:
                s3.upload_file(
                    str(path),
                    bucket,
                    key,
                    ExtraArgs={"ContentType": "application/pdf"},
                )
                uploaded += 1
                print(f"ok   {key}")
            except Exception as e:  # noqa: BLE001 - report and go on with the rest
                failed += 1
                print(f"FAIL {key}: {e}")

    verb = "would upload" if args.dry_run else "uploaded"
    print(f"done: {uploaded} {verb}, {skipped} skipped (same size), {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
