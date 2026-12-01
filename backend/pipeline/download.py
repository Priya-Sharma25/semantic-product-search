"""Step 1: download review and metadata files for the three categories (~4.9 GB).

    python -m pipeline.download                 # all three categories
    python -m pipeline.download --categories All_Beauty

Files already downloaded are skipped, so the command can be re-run after an interruption.
"""
import argparse
from pathlib import Path

from huggingface_hub import hf_hub_download

from app.config import CATEGORIES, HF_REPO, get_settings


def raw_paths(raw_dir: Path, category: str) -> tuple[Path, Path]:
    return (raw_dir / "raw" / "review_categories" / f"{category}.jsonl",
            raw_dir / "raw" / "meta_categories" / f"meta_{category}.jsonl")


def download(categories: list[str], raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    for cat in categories:
        for remote in (f"raw/review_categories/{cat}.jsonl", f"raw/meta_categories/meta_{cat}.jsonl"):
            print(f"Downloading {remote} …", flush=True)
            path = hf_hub_download(repo_id=HF_REPO, repo_type="dataset", filename=remote, local_dir=raw_dir)
            print(f"  saved {path} ({Path(path).stat().st_size / 1e9:.2f} GB)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="+", default=CATEGORIES, choices=CATEGORIES)
    args = parser.parse_args()
    download(args.categories, get_settings().raw_dir)


if __name__ == "__main__":
    main()
