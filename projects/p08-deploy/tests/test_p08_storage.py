"""Documents in S3 and logs in CloudWatch Logs, against moto in-process (no network)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import boto3
import pytest
from helios_deploy.storage import CloudWatchSink, S3DocumentStore, safe_join


@pytest.fixture
def store(aws: None) -> S3DocumentStore:
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="docs")
    return S3DocumentStore(s3, "docs")


def test_publish_then_download_round_trips_every_file(
    store: S3DocumentStore, docs_root: Path, tmp_path: Path
) -> None:
    published = store.upload_tree(docs_root)
    downloaded = store.download_all(tmp_path / "copy")
    assert published == len(downloaded) == len([p for p in docs_root.rglob("*") if p.is_file()])
    pdf = next(docs_root.glob("files/*.pdf"))
    assert (tmp_path / "copy" / "files" / pdf.name).read_bytes() == pdf.read_bytes()
    head = store.client.head_object(Bucket="docs", Key=f"files/{pdf.name}")
    assert head["ContentType"] == "application/pdf"


def test_listing_follows_pages_past_the_first_thousand_keys(store: S3DocumentStore) -> None:
    for i in range(1005):
        store.client.put_object(Bucket="docs", Key=f"articles/a{i:04}.html", Body=b"x")
    assert len(list(store.keys())) == 1005


@pytest.mark.parametrize("key", ["../outside.html", "articles/../../outside.html", "/etc/passwd", ""])
def test_object_keys_cannot_escape_the_download_folder(key: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsafe object key"):
        safe_join(tmp_path, key)


def test_a_planted_key_stops_the_download(store: S3DocumentStore, tmp_path: Path) -> None:
    store.client.put_object(Bucket="docs", Key="articles/../../escape.html", Body=b"x")
    with pytest.raises(ValueError):
        store.download_all(tmp_path / "docs")
    assert not (tmp_path / "escape.html").exists()


def test_ping_fails_for_a_missing_bucket(aws: None) -> None:
    with pytest.raises(Exception, match="404|Not Found"):
        S3DocumentStore(boto3.client("s3", region_name="us-east-1"), "nope").ping()


def test_log_events_are_sent_in_batches(aws: None) -> None:
    logs = boto3.client("logs", region_name="us-east-1")
    logs.create_log_group(logGroupName="/helios/assistant")
    calls: list[str] = []
    logs.meta.events.register("before-call.cloudwatch-logs.PutLogEvents", lambda **_: calls.append("put"))
    now = time.time()  # CloudWatch refuses events older than 14 days, so the fake clock starts at today
    sink = CloudWatchSink(logs, "/helios/assistant", "host-1", batch_size=2, clock=lambda: now)
    sink.emit({"event": "ask", "n": 1})
    assert calls == []  # buffered
    sink.emit({"event": "ask", "n": 2})
    sink.emit({"event": "ask", "n": 3})
    sink.flush()
    assert calls == ["put", "put"]
    events = logs.get_log_events(logGroupName="/helios/assistant", logStreamName="host-1")["events"]
    assert [json.loads(e["message"])["n"] for e in events] == [1, 2, 3]


def test_a_restarted_container_reuses_its_stream(aws: None) -> None:
    logs = boto3.client("logs", region_name="us-east-1")
    logs.create_log_group(logGroupName="/g")
    logs.create_log_stream(logGroupName="/g", logStreamName="host-1")
    sink = CloudWatchSink(logs, "/g", "host-1")
    sink.emit({"event": "started"})
    sink.flush()
    sink.flush()  # nothing buffered: no call
    assert len(logs.get_log_events(logGroupName="/g", logStreamName="host-1")["events"]) == 1
