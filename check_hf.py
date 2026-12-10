from huggingface_hub import HfApi, hf_hub_download
import time
api = HfApi()
checks = [
    ("model", "Qwen/Qwen2.5-3B-Instruct-GGUF"),
    ("model", "Qwen/Qwen2.5-1.5B-Instruct-GGUF"),
    ("model", "intfloat/multilingual-e5-small"),
    ("model", "BAAI/bge-reranker-v2-m3"),
    ("dataset", "GreenNode/zalo-ai-legal-text-retrieval-vn"),
]
ok = True
for kind, repo in checks:
    try:
        files = api.list_repo_files(repo, repo_type=kind)
        print(f"OK   {kind:8} {repo} ({len(files)} file)")
        if "GGUF" in repo:
            print("     q4_k_m:", [f for f in files if "q4_k_m" in f.lower()])
    except Exception as e:
        ok = False
        print(f"LỖI  {kind:8} {repo}: {type(e).__name__}: {str(e)[:120]}")
t = time.time()
hf_hub_download("GreenNode/zalo-ai-legal-text-retrieval-vn", "README.md", repo_type="dataset", local_dir="/tmp/x")
print(f"tải README: {time.time()-t:.1f} giây")
print("TẤT CẢ OK" if ok else "CÓ LỖI, xem phía trên")