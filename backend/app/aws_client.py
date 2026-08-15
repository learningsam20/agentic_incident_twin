"""Shared AWS client factory for real-service mode (SIMULATE=false).

Returns boto3 clients for EventBridge, S3, and CloudWatch. Credentials come
from the configured AWS_* env vars, or the standard boto3 credential chain
(environment / ~/.aws/credentials) when those are empty.
"""
from .config import settings


def boto3_client(service: str):
    import boto3

    kwargs = {}
    if settings.aws_access_key_id:
        kwargs = {
            "aws_access_key_id": settings.aws_access_key_id,
            "aws_secret_access_key": settings.aws_secret_access_key,
        }
        if settings.aws_session_token:
            kwargs["aws_session_token"] = settings.aws_session_token
    return boto3.client(service, region_name=settings.aws_region, **kwargs)
