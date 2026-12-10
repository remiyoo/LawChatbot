# LawChatbot

Local Vietnamese legal question answering with Docker Compose. The application is
designed to run offline after model assets are present; it is not legal advice.
The source corpus is a snapshot through 2021.

## Windows host

Use PowerShell from the repository root. Do not use WSL, `make`, or shell scripts.
The Python task runner only orchestrates Docker Compose; application code runs in
containers.

```powershell
python tasks.py build
python tasks.py models
python tasks.py data
python tasks.py up
```

`python tasks.py models` verifies mounted local models and downloads only missing
files. `python tasks.py data` prepares the dataset from files already staged in
`data/raw/` or `data/zalo-ai-legal-text-retrieval-vn/`. The web service is
available at `http://localhost:3000`.

The generated dataset and local models are intentionally ignored by Git. Never
commit `.env`, model files, indexes, caches, or generated run outputs.