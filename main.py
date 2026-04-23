import argparse
import time
import re
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from multiprocessing import Pool
from urllib.parse import urlparse


def parse_submission_url(url: str) -> tuple[str, str]:
    path = urlparse(url).path.rstrip("/") + "/"
    m = re.search(r"/hardware/([^/]+)/submission/([^/]+)/", path)
    if not m:
        raise ValueError(f"URL doesn't match expected form: {url}")
    return m.group(1), m.group(2)


def download(url: str, sessionid: str, csrftoken: str, dest: Path):
    req = urllib.request.Request(url)
    req.add_header("Cookie", f"sessionid={sessionid}; csrftoken={csrftoken}")
    req.add_header("Referer", url)
    with urllib.request.urlopen(req) as resp, dest.open("wb") as f:
        while chunk := resp.read(1 << 16):
            f.write(chunk)


def extract(archive: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:*") as tf:
        tf.extractall(out_dir)


def process(url: str, sessionid: str, csrftoken: str, output_dir: Path):
    hardware_id, submission_id = parse_submission_url(url)
    name = f"{hardware_id}_{submission_id}"
    data_url = url.rstrip("/") + "/data/"
    out_dir = output_dir / name
    if out_dir.exists():
        return

    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        download(data_url, sessionid, csrftoken, tmp_path)
        extract(tmp_path, out_dir)
    finally:
        tmp_path.unlink(missing_ok=True)


def _process(args):
    val = 1
    try:
        return process(*args)
    except Exception:
        val += 1
        if val == 6:
            raise
        time.sleep(val)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download and extract C3 submission archives."
    )
    parser.add_argument(
        "--sessionid", required=True, help="C3 sessionid cookie"
    )
    parser.add_argument(
        "--csrftoken", required=True, help="C3 csrftoken cookie"
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path.cwd(),
        help="Directory to extract submissions into (default: cwd)",
    )
    parser.add_argument(
        "submissions",
        nargs="+",
        help="Submission URLs, e.g. https://certification.canonical.com/hardware/<hw>/submission/<id>/",
    )
    args = parser.parse_args()

    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    failures: list[tuple[str, Exception]] = []
    args = [
        (url, args.sessionid, args.csrftoken, output_dir)
        for url in args.submissions
    ]
    tot = len(args)
    with Pool() as p:
        for i, _ in enumerate(p.imap_unordered(_process, args)):
            print(f"Done [{i}/{tot}]")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
