"""Documents in S3 and logs in CloudWatch Logs, through boto3 (lessons 8.11 and 8.12).

The code never names an endpoint. boto3 reads `AWS_ENDPOINT_URL` from the environment: set it to the moto
server and everything runs locally for free; unset it and the same calls go to real AWS. Tests use moto's
`mock_aws`, which answers inside the process (no network at all).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

import boto3

CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".pdf": "application/pdf"}


def aws_client(service: str, region: str) -> Any:
    return boto3.client(service, region_name=region)


class DocumentStore(Protocol):
    def ping(self) -> None: ...

    def download_all(self, dest: Path) -> list[Path]: ...


class EventSink(Protocol):
    def emit(self, event: dict[str, Any]) -> None: ...

    def flush(self) -> None: ...


@dataclass
class S3DocumentStore:
    client: Any
    bucket: str

    def ping(self) -> None:
        """HeadBucket: the cheapest call that proves the bucket exists and we may read it."""
        self.client.head_bucket(Bucket=self.bucket)

    def keys(self) -> Iterator[str]:
        """Every key, page by page: ListObjectsV2 returns at most 1,000 keys per call."""
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket):
            for item in page.get("Contents", []):
                yield item["Key"]

    def download_all(self, dest: Path) -> list[Path]:
        paths = []
        for key in self.keys():
            target = safe_join(dest, key)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read())
            paths.append(target)
        return paths

    def upload_tree(self, root: Path) -> int:
        """Publish a folder: the key is the path under `root` (`articles/sso.html`). The deployer's job, run
        with the deployer's credentials: the service itself may only read."""
        files = sorted(p for p in root.rglob("*") if p.is_file() and not p.name.startswith("."))
        for path in files:
            key = path.relative_to(root).as_posix()
            content_type = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=path.read_bytes(), ContentType=content_type
            )
        return len(files)


def safe_join(root: Path, key: str) -> Path:
    """`root / key`, refusing keys that would land outside `root` (`../../etc/passwd`, `/etc/passwd`).

    Object keys are data written by someone else; treating one as a path without this check is a path
    traversal bug, the same one as unzipping an untrusted archive."""
    parts = PurePosixPath(key).parts
    if not parts or PurePosixPath(key).is_absolute() or ".." in parts:
        raise ValueError(f"unsafe object key {key!r}")
    return root.joinpath(*parts)


@dataclass
class CloudWatchSink:
    """Structured log events, sent in batches.

    One PutLogEvents call per event would add a network round trip to every request; a buffer sent every
    `batch_size` events (and at shutdown) costs one call per batch. The trade-off: events still in the buffer
    are lost if the process is killed, so `flush()` runs on shutdown and the batch stays small.
    """

    client: Any
    group: str
    stream: str
    batch_size: int = 20
    clock: Callable[[], float] = time.time
    _buffer: list[dict[str, Any]] = field(default_factory=list)
    _stream_ready: bool = False

    def emit(self, event: dict[str, Any]) -> None:
        self._buffer.append(
            {"timestamp": int(self.clock() * 1000), "message": json.dumps(event, sort_keys=True)}
        )
        if len(self._buffer) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        if not self._buffer:
            return
        self._ensure_stream()
        self.client.put_log_events(logGroupName=self.group, logStreamName=self.stream, logEvents=self._buffer)
        self._buffer = []

    def _ensure_stream(self) -> None:
        """Create our stream once. The log group is infrastructure (created at deploy, with a retention
        period), so the service needs CreateLogStream but not CreateLogGroup."""
        if self._stream_ready:
            return
        # A restarted container with the same name: the stream is ours already.
        with suppress(self.client.exceptions.ResourceAlreadyExistsException):
            self.client.create_log_stream(logGroupName=self.group, logStreamName=self.stream)
        self._stream_ready = True
