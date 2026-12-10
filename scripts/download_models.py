"""Download only missing local GGUF, embedding, and reranker model assets."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_ROOT = ROOT / "models"
GGUF_FILES = {
    "qwen2.5-1.5b-instruct-q4_k_m.gguf": "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
    "qwen2.5-3b-instruct-q4_k_m.gguf": "Qwen/Qwen2.5-3B-Instruct-GGUF",
}
MODEL_FILES = {
    "embed": (
        MODEL_ROOT / "embed" / "multilingual-e5-small",
        ("config.json", "tokenizer.json", "sentencepiece.bpe.model"),
        ("model.safetensors", "pytorch_model.bin"),
        "intfloat/multilingual-e5-small",
    ),
    "rerank": (
        MODEL_ROOT / "rerank" / "bge-reranker-v2-m3",
        ("config.json", "tokenizer.json", "sentencepiece.bpe.model"),
        ("model.safetensors", "pytorch_model.bin"),
        "BAAI/bge-reranker-v2-m3",
    ),
}
SNAPSHOT_FILES = [
    "config.json",
    "model.safetensors",
    "pytorch_model.bin",
    "modules.json",
    "sentence_bert_config.json",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "1_Pooling/**",
]


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _complete(folder: Path, required: tuple[str, ...], weights: tuple[str, ...]) -> bool:
    return all(
        (folder / name).is_file() and (folder / name).stat().st_size > 0 for name in required
    ) and any((folder / name).is_file() and (folder / name).stat().st_size > 0 for name in weights)


def _validate_gguf_files() -> None:
    missing = [
        path
        for filename in GGUF_FILES
        if not (path := MODEL_ROOT / "llm" / filename).is_file() or path.stat().st_size == 0
    ]
    if missing:
        raise RuntimeError(
            "Required GGUF files are absent or empty: " + ", ".join(map(str, missing))
        )


def _enable_downloads() -> None:
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)


def _download_llm() -> None:
    missing = [name for name in GGUF_FILES if not (MODEL_ROOT / "llm" / name).is_file()]
    if not missing:
        return

    _enable_downloads()
    from huggingface_hub import HfApi, hf_hub_download

    api = HfApi()
    for filename in missing:
        repo_id = GGUF_FILES[filename]
        candidates = [
            item
            for item in api.list_repo_files(repo_id)
            if item.lower().endswith(".gguf") and "q4_k_m" in item.lower()
        ]
        if not candidates:
            raise RuntimeError(f"No Q4_K_M GGUF was found in the verified repository {repo_id}.")
        MODEL_ROOT.joinpath("llm").mkdir(parents=True, exist_ok=True)
        for candidate in candidates:
            hf_hub_download(
                repo_id=repo_id,
                filename=candidate,
                local_dir=str(MODEL_ROOT / "llm"),
            )


def _download_transformer(name: str) -> None:
    folder, required, weights, repo_id = MODEL_FILES[name]
    if _complete(folder, required, weights):
        return

    _enable_downloads()
    from huggingface_hub import snapshot_download

    folder.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=repo_id,
        local_dir=str(folder),
        allow_patterns=SNAPSHOT_FILES,
    )
    if not _complete(folder, required, weights):
        raise RuntimeError(f"The downloaded files for {repo_id} are incomplete at {folder}.")


def _report() -> None:
    for filename in GGUF_FILES:
        path = MODEL_ROOT / "llm" / filename
        if path.is_file():
            print(f"present {path.relative_to(ROOT)} bytes={_size(path)}")
        else:
            print(f"missing {path.relative_to(ROOT)}")
    for _name, (folder, required, weights, _) in MODEL_FILES.items():
        state = "present" if _complete(folder, required, weights) else "missing or incomplete"
        print(
            f"{state} {_name} {folder.relative_to(ROOT)} "
            f"bytes={_size(folder) if folder.exists() else 0}"
        )


def _validate_transformers(selected: set[str]) -> None:
    if not selected.intersection({"embed", "rerank"}):
        return
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from sentence_transformers import CrossEncoder, SentenceTransformer

    if "embed" in selected:
        embedder = SentenceTransformer(str(MODEL_FILES["embed"][0]), device="cpu")
        vectors = embedder.encode(
            ["query: kiểm tra mô hình cục bộ"],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        if len(vectors) != 1:
            raise RuntimeError("The local embedding model did not return one vector.")
        print("loaded embedding model offline")
    if "rerank" in selected:
        reranker = CrossEncoder(str(MODEL_FILES["rerank"][0]), max_length=384, device="cpu")
        scores = reranker.predict(
            [["Kiểm tra mô hình xếp hạng.", "Đây là văn bản thử nghiệm."]],
            show_progress_bar=False,
        )
        if len(scores) != 1:
            raise RuntimeError("The local reranker did not return one score.")
        print("loaded reranker offline")


def main(only: str | None = None) -> None:
    if only not in (None, "llm", "embed", "rerank"):
        raise ValueError("only must be one of: llm, embed, rerank")
    selected = {only} if only else {"llm", "embed", "rerank"}
    if "llm" in selected:
        _download_llm()
        _validate_gguf_files()
    for name in ("embed", "rerank"):
        if name in selected:
            _download_transformer(name)
    _report()
    _validate_transformers(selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("llm", "embed", "rerank"))
    main(parser.parse_args().only)
