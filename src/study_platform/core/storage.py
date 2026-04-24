"""Minimal S3 / MinIO helper."""

from __future__ import annotations

from functools import lru_cache

import boto3

from study_platform.config import get_settings


@lru_cache(maxsize=1)
def get_s3():
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint or None,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        region_name=s.s3_region,
    )


def put_object(key: str, body: bytes, content_type: str = "application/octet-stream") -> str:
    bucket = get_settings().s3_bucket
    get_s3().put_object(Bucket=bucket, Key=key, Body=body, ContentType=content_type)
    return key


def get_object(key: str) -> bytes:
    bucket = get_settings().s3_bucket
    resp = get_s3().get_object(Bucket=bucket, Key=key)
    return resp["Body"].read()


def presign_get(key: str, expires_in: int = 3600) -> str:
    bucket = get_settings().s3_bucket
    return get_s3().generate_presigned_url(
        "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires_in
    )
