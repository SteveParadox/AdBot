"""Explicit, opt-in research installation. Never called by the application or the scorer."""

import argparse
import hashlib
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent))
from semantic_onnx import ASSETS  # noqa: E402


class PublicMirrors(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        host = dest.hostname or ""
        if (
            dest.scheme != "https"
            or dest.port not in (None, 443)
            or dest.username is not None
            or not (host == "huggingface.co" or host.endswith((".huggingface.co", ".hf.co")))
        ):
            raise ValueError("Unexpected model redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def install(directory, model):
    repo, revision, graph, length, sha, tokenizer_length, tokenizer_sha = ASSETS[model]
    local = directory / revision
    local.mkdir(mode=0o700)  # A fresh destination per revision. No overwrite.
    opener = build_opener(PublicMirrors)
    for name, size, digest in [(f"onnx/{graph}", length, sha), ("tokenizer.json", tokenizer_length, tokenizer_sha)]:
        expected = hashlib.sha256()
        remaining = size
        deadline = time.monotonic() + 600
        with NamedTemporaryFile(dir=local) as out:
            with opener.open(f"https://huggingface.co/{repo}/resolve/{revision}/{name}", timeout=60) as response:
                while chunk := response.read(min(remaining + 1, 1 << 20)):
                    if len(chunk) > remaining or time.monotonic() > deadline:
                        raise ValueError("Exceeded download limits")
                    remaining -= len(chunk)
                    expected.update(chunk)
                    out.write(chunk)
            if remaining or expected.hexdigest() != digest:
                raise ValueError("Unexpected model content")
            out.flush()
            os.link(out.name, local / Path(name).name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("models", choices=sorted(ASSETS), nargs="+")
    options = parser.parse_args()
    options.directory.mkdir(exist_ok=True, mode=0o700)
    if options.directory.is_symlink():
        parser.error("A real directory is required")
    for key in options.models:
        try:
            install(options.directory, key)
        except (OSError, ValueError) as error:
            # Never print transient signed mirror URLs.
            raise SystemExit(f"{key} installation failed ({type(error).__name__})") from None
        print("Verified", key)
