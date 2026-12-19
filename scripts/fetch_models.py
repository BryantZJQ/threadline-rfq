"""Install optional pinned model files locally. Never runs a downloaded binary."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / ".models"
EMBED = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"
QWEN = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
REVISIONS = {
    EMBED: "2c4055b12046f11709e9df2c122e59ffbdc2f900",
    QWEN: "91cad51170dc346986eccefdc2dd33a9da36ead9",
}
MODELS = [
    (
        EMBED,
        "tokenizer.json",
        17082913,
        "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441",
    ),
    (
        EMBED,
        "onnx/model_quantized.onnx",
        118308126,
        "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc",
    ),
    (
        QWEN,
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        1117320736,
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
]
RUNTIME = "https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-win-cpu-x64.zip"
RUNTIME_HASH = "6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f"


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch(path: Path, url: str, size: int, checksum: str, check: bool):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size == size and digest(path) == checksum:
        print("Verified", path.name)
        return
    if check:
        raise SystemExit(f"Missing or invalid file: {path}")
    if path.exists():
        raise SystemExit(f"Existing file differs. Move it aside before installing: {path}")
    tmp = path.with_suffix(path.suffix + ".part")
    offset = tmp.stat().st_size if tmp.exists() else 0
    if offset >= size:
        offset = 0
    req = urllib.request.Request(url, headers={"User-Agent": "Threadline-model-setup/0.1"})
    if offset:
        req.add_header("Range", f"bytes={offset}-")
    print(f"Downloading {path.name} ({size / 1_000_000:.1f} MB)")
    with urllib.request.urlopen(req, timeout=100) as response:
        if response.status != 206:
            offset = 0
        elif not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
            raise SystemExit("Unexpected download range.")
        with tmp.open("ab" if offset else "wb") as handle:
            while block := response.read(1024 * 1024):
                handle.write(block)
                if handle.tell() > size:
                    raise SystemExit("Size mismatch.")
    if tmp.stat().st_size != size or digest(tmp) != checksum:
        raise SystemExit(f"Verification failed. Check the source and retry: {tmp}")
    tmp.replace(path)
    print("Verified", path.name)


def windows_runtime(check: bool):
    if os.name != "nt" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit(
            "The optional runtime download is for Windows x64. Use a local chat server on other platforms."
        )
    archive = ROOT / "llama-b13368-win-x64.zip"
    fetch(archive, RUNTIME, 27446602, RUNTIME_HASH, check)
    target = ROOT / "runtime"
    with ZipFile(archive) as bundle:
        if target.exists():
            for item in bundle.infolist():
                if item.is_dir():
                    continue
                path = target / Path(item.filename).name
                if (
                    not path.exists()
                    or digest(path) != hashlib.sha256(bundle.read(item)).hexdigest()
                ):
                    raise SystemExit(f"Local runtime differs from the pinned archive: {path}")
            print("Verified llama.cpp runtime")
            return
        if check:
            raise SystemExit("No local runtime")
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            stage = Path(folder) / "runtime"
            stage.mkdir()
            for item in bundle.infolist():
                if item.is_dir():
                    continue
                with (
                    bundle.open(item) as source,
                    (stage / Path(item.filename).name).open("xb") as file,
                ):
                    shutil.copyfileobj(source, file)
            stage.rename(target)
    print("Installed local runtime. Start it with --local-chat.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["huggingface", "modelscope"], default="huggingface")
    parser.add_argument(
        "--chat", action="store_true", help="Also install Qwen2.5 1.5B Q4_K_M (1.12 GB)"
    )
    parser.add_argument(
        "--windows-runtime",
        action="store_true",
        help="Also install the verified Windows x64 llama.cpp archive",
    )
    parser.add_argument("--check", action="store_true", help="Check files without downloading")
    args = parser.parse_args()
    for repo, name, size, sha in MODELS:
        if repo == QWEN and not args.chat:
            continue
        if args.source == "modelscope":
            url = f"https://modelscope.cn/models/{repo}/resolve/master/{name}"
        else:
            url = f"https://huggingface.co/{repo}/resolve/{REVISIONS[repo]}/{name}"
        dest = ROOT / ("minilm" if repo == EMBED else "qwen") / Path(name).name
        fetch(dest, url, size, sha, args.check)
    if args.windows_runtime:
        windows_runtime(args.check)


if __name__ == "__main__":
    main()
