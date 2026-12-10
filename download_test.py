import os
from dotenv import load_dotenv
from huggingface_hub import HfApi

load_dotenv()

token = os.getenv("HF_TOKEN")
if not token:
    raise ValueError("HF_TOKEN is not set in .env or environment")

api = HfApi(token=token)
print("Authenticated as:", api.whoami()["name"])



from huggingface_hub import hf_hub_download, list_repo_files
repo = "Qwen/Qwen2.5-3B-Instruct-GGUF"
name = [f for f in list_repo_files(repo) if "q4_k_m" in f.lower()][0]
print("tải:", name)
print("xong:", hf_hub_download(repo, name, local_dir="models"))