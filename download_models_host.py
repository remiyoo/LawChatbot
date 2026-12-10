import os
from dotenv import load_dotenv
from huggingface_hub import HfApi

load_dotenv()

token = os.getenv("HF_TOKEN")
if not token:
    raise ValueError("HF_TOKEN is not set in .env or environment")

api = HfApi(token=token)
print("Authenticated as:", api.whoami()["name"])

from pathlib import Path
from huggingface_hub import snapshot_download, list_repo_files, hf_hub_download

ROOT = Path("models")
IGNORE = ["onnx/*", "openvino/*", "*.onnx", "*.msgpack", "*.h5", "*.ot", "*.tflite"]

def gguf(repo):
    files = [f for f in list_repo_files(repo) if "q4_k_m" in f.lower()]
    print(repo, "->", files)
    for f in files:                      # nếu file bị chia mảnh thì tải đủ mọi mảnh
        hf_hub_download(repo, f, local_dir=ROOT / "llm")

gguf("Qwen/Qwen2.5-3B-Instruct-GGUF")
gguf("Qwen/Qwen2.5-1.5B-Instruct-GGUF")
snapshot_download("intfloat/multilingual-e5-small",
                  local_dir=ROOT / "embed" / "multilingual-e5-small", ignore_patterns=IGNORE)
snapshot_download("BAAI/bge-reranker-v2-m3",
                  local_dir=ROOT / "rerank" / "bge-reranker-v2-m3", ignore_patterns=IGNORE)
print("xong")