"""Download model weights at exact revisions; never store credentials in config."""

import argparse
import json
from pathlib import Path


def main():
    from huggingface_hub import snapshot_download

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-root", type=Path, default=Path("models"))
    args = p.parse_args()
    lock = json.loads((Path(__file__).resolve().parents[1] / "config/models.lock.json").read_text())
    for key, folder in [("embedding", "bge-m3"), ("reranker", "qwen3-reranker-0.6b")]:
        item = lock[key]
        destination = args.model_root / (folder + "-" + item["revision"])
        snapshot_download(
            repo_id=item["repository"], revision=item["revision"], local_dir=destination
        )
        print(f"{key}: {destination.resolve()}")


if __name__ == "__main__":
    main()
