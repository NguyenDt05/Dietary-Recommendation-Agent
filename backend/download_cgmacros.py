"""Download the pinned CGMacros release and its published paper.

Run from anywhere: python backend/download_cgmacros.py
Use --verify-only to check existing files without network access.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "backend/data/datasets/manifest.json"
CHUNK = 1024 * 1024


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def is_pdf(path):
    if not path.is_file() or path.stat().st_size < 10:
        return False
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            return False
        stream.seek(max(0, path.stat().st_size - 1024))
        return b"%%EOF" in stream.read()


def download(url, target):
    """Resume a partial transfer only when the server honors the Range request."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"User-Agent": "Dietary-Recommendation-Agent-research-downloader/1.0"}
    if offset:
        headers["Range"] = "bytes={}-".format(offset)
    with urlopen(Request(url, headers=headers), timeout=60) as response:
        status = response.status
        content_range = response.headers.get("Content-Range", "")
        resume = offset and status == 206 and content_range.startswith("bytes {}-".format(offset))
        with partial.open("ab" if resume else "wb") as output:
            while True:
                block = response.read(CHUNK)
                if not block:
                    break
                output.write(block)
    return partial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Check local dataset files without downloading")
    parser.add_argument("--skip-paper", action="store_true", help="Skip the article PDF")
    parser.add_argument("--skip-archive", action="store_true", help="Skip the large ZIP archive")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dataset = manifest["datasets"][0]
    raw = ROOT / dataset["local_directory"]
    failures = []
    for filename, expected in dataset["files_sha256"].items():
        if args.skip_archive and filename.endswith(".zip"):
            continue
        target = raw / filename
        if target.is_file() and sha256(target) == expected:
            print("OK", target.relative_to(ROOT))
            continue
        if args.verify_only:
            failures.append("missing or incorrect checksum: {}".format(target.relative_to(ROOT)))
            continue
        print("Downloading", filename, flush=True)
        try:
            url = dataset["file_base_url"] + filename
            # PhysioNet's S3 mirror currently serves an empty LICENSE.txt;
            # the inline endpoint serves the current, checksummed 17 KB file.
            if filename == "LICENSE.txt":
                url += "?inline="
            partial = download(url, target)
            if sha256(partial) != expected:
                raise ValueError("SHA-256 mismatch; partial file retained for inspection")
            partial.replace(target)
            print("Verified", target.relative_to(ROOT), flush=True)
        except (HTTPError, URLError, OSError, ValueError) as exc:
            failures.append("{}: {}".format(filename, exc))
    if not args.skip_paper:
        paper = manifest["papers"][0]
        target = ROOT / paper["local_path"]
        expected_paper_hash = paper.get("sha256_observed")
        if is_pdf(target) and (not expected_paper_hash or sha256(target) == expected_paper_hash):
            print("OK", target.relative_to(ROOT), "SHA-256", sha256(target))
        elif args.verify_only:
            failures.append("missing or invalid PDF: {}".format(target.relative_to(ROOT)))
        else:
            try:
                partial = download(paper["pdf_url"], target)
                if not is_pdf(partial):
                    raise ValueError("response is not a complete PDF")
                if expected_paper_hash and sha256(partial) != expected_paper_hash:
                    raise ValueError("paper SHA-256 differs from the pinned copy")
                partial.replace(target)
                print("Downloaded", target.relative_to(ROOT), "SHA-256", sha256(target))
            except (HTTPError, URLError, OSError, ValueError) as exc:
                failures.append("paper: {}".format(exc))
    for failure in failures:
        print("ERROR", failure, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
