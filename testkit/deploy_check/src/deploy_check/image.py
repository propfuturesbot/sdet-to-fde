"""Secrets in a container image, and in the Dockerfile that builds it.

An image is a stack of layers, each a tar of the files one build step changed, plus a JSON config (the
environment, the build history). `docker save` writes all of it into one tar: `manifest.json` names the config
and the layers in order. Two facts make images leak:

- Deleting a file in a later step does not remove it. The later layer only adds a "whiteout" marker
  (`.wh.<name>`); the bytes are still in the earlier layer, and anyone with the image can read them.
- `ENV` values live in the config, and `ARG` values used by a `RUN` show up in the history. `docker inspect`
  or `docker history` prints them.

So the scanner reads the config, the history and every layer, and reports a deleted secret as still present.
"""

from __future__ import annotations

import json
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Any

from deploy_check.secrets import MAX_FILE_BYTES, Finding, is_secret_file, mask, scan_text

# Library and system files (the base image, site-packages) are third-party: not where an application's
# secrets end up, full of public certificates (`cacert.pem`) that look like key files by name, and thousands
# of files to read for nothing. The scan covers what *we* put in: our code, our data, our config and history.
SKIP_CONTENT = ("usr/", "lib/", "bin/", "sbin/", "var/lib/", "etc/ssl/")
SKIP_CONTENT_DIRS = ("/site-packages/", "/__pycache__/")
_SECRET_NAME = re.compile(r"(?i)(api[_-]?key|secret|token|passw(or)?d|private[_-]?key|credential)")


@dataclass(frozen=True)
class ImageReport:
    image: str
    layers: int
    findings: list[Finding]

    @property
    def ok(self) -> bool:
        return not self.findings


def _member_json(tar: tarfile.TarFile, name: str) -> Any:
    fileobj = tar.extractfile(name)
    if fileobj is None:
        raise ValueError(f"{name} is missing from the image tarball")
    return json.load(fileobj)


def scan_image_tar(path: Path) -> ImageReport:
    """Scan a `docker save` tarball (legacy and OCI layouts both carry `manifest.json`)."""
    findings: list[Finding] = []
    with tarfile.open(path) as tar:
        manifest = _member_json(tar, "manifest.json")[0]
        config = _member_json(tar, manifest["Config"])
        image = ",".join(manifest.get("RepoTags") or []) or path.name
        findings += _scan_config(config)
        secrets_at: dict[str, Finding] = {}  # path in the image -> its finding, to notice "deleted" ones
        for number, layer_name in enumerate(manifest["Layers"], start=1):
            layer = tar.extractfile(layer_name)
            if layer is None:
                raise ValueError(f"layer {layer_name} is missing from the image tarball")
            findings += _scan_layer(layer, number, secrets_at)
        return ImageReport(image, len(manifest["Layers"]), findings)


def _scan_config(config: dict[str, Any]) -> list[Finding]:
    """ENV values (one `NAME=value` each) and the build history (ARG values used by a RUN appear there).
    A secret-named variable with any value is a finding: no entropy test, the name says what it is."""
    findings: list[Finding] = []
    for env in config.get("config", {}).get("Env") or []:
        name, _, value = env.partition("=")
        if value and _SECRET_NAME.search(name):
            findings.append(Finding("config: Env", 0, f"secret in ENV: {name}", mask(value)))
        else:
            findings += scan_text(env, "config: Env")
    for step, entry in enumerate(config.get("history") or [], start=1):
        findings += scan_text(entry.get("created_by", ""), f"history step {step}")
    return findings


def _scan_layer(layer: IO[bytes], number: int, secrets_at: dict[str, Finding]) -> list[Finding]:
    findings: list[Finding] = []
    with tarfile.open(fileobj=layer, mode="r|*") as files:  # streaming: one pass, no seeking
        for member in files:
            name = PurePosixPath(member.name.removeprefix("./"))
            if name.name.startswith(".wh."):
                deleted = str(name.parent / name.name.removeprefix(".wh.")).removeprefix("./")
                if deleted in secrets_at:
                    original = secrets_at[deleted]
                    findings.append(
                        Finding(
                            original.source,
                            original.line,
                            original.rule,
                            original.preview,
                            f"deleted in layer {number}, but still readable in the earlier layer",
                        )
                    )
                continue
            if not member.isfile():
                continue
            if _library_file(str(name)):
                continue
            source = f"layer {number}: /{name}"
            hits: list[Finding] = []
            if is_secret_file(name.name):
                hits.append(Finding(source, 0, "secret-file", name.name))
            if member.size <= MAX_FILE_BYTES:
                fileobj = files.extractfile(member)
                if fileobj is not None:
                    hits += scan_text(fileobj.read().decode("utf-8", "replace"), source)
            if hits:
                secrets_at[str(name)] = hits[0]
                findings += hits
    return findings


def _library_file(path: str) -> bool:
    return path.startswith(SKIP_CONTENT) or any(part in f"/{path}" for part in SKIP_CONTENT_DIRS)


# --- the Dockerfile --------------------------------------------------------------------------------------

_INSTRUCTION = re.compile(r"^\s*(?P<op>[A-Za-z]+)\s+(?P<args>.*)$")


def check_dockerfile(text: str, source: str = "Dockerfile") -> list[Finding]:
    """Build-time mistakes that put a secret into the image, and running as root.

    - `ARG`/`ENV` with a secret-looking name: the value ends up in the history or the config.
    - `COPY`/`ADD` of a secret file (`.env`, `id_rsa`, `*.pem`): it ends up in a layer.
    - No `USER`, or `USER root` last: a compromised process owns the container.
    """
    findings: list[Finding] = []
    user = "root"
    for number, line in enumerate(_logical_lines(text), start=1):
        match = _INSTRUCTION.match(line)
        if not match:
            continue
        op, args = match.group("op").upper(), match.group("args")
        if op == "FROM":
            user = "root"  # every stage starts as root again
        elif op == "USER":
            user = args.split(":")[0].strip()
        elif op in {"ARG", "ENV"}:
            for name in re.findall(r"(?:^|\s)([A-Za-z_]\w*)(?==|\s|$)", args):
                if _SECRET_NAME.search(name):
                    rule = f"secret in {op}: {name} (use a run-time secret or a BuildKit --mount=type=secret)"
                    findings.append(Finding(source, number, rule, name))
        elif op in {"COPY", "ADD"}:
            sources = [a for a in args.split() if not a.startswith("--")][
                :-1
            ]  # the last one is the destination
            for arg in sources:
                if is_secret_file(PurePosixPath(arg).name):
                    findings.append(Finding(source, number, f"secret file copied into a layer: {arg}", arg))
    if user in {"root", "0"}:
        findings.append(Finding(source, 0, "runs as root: add a USER with a fixed non-zero uid", user))
    return findings


def _logical_lines(text: str) -> list[str]:
    """Join backslash continuations (the instruction gets its last line's number); blank out comments."""
    lines: list[str] = []
    pending = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("#"):
            lines.append("")
            continue
        pending += stripped.removesuffix("\\") + " "
        if stripped.endswith("\\"):
            lines.append("")
            continue
        lines.append(pending.strip())
        pending = ""
    return lines
