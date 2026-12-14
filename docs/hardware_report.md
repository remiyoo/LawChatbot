# Hardware and speed report

Values below are generated from `results/hardware_benchmark.json`.

## Runtime

- Platform: Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.41
- Processor: Intel(R) Core(TM) Ultra 7 255H
- Logical CPUs: 16
- Memory visible to container (bytes): 16510730240
- Profile: cpu

## Measurements

- Embedding chunks per second: 16.060162672170343
- Reranker mean latency (seconds): 20.119992371999977
- LLM model ID: /models/qwen2.5-3b-instruct-q4_k_m.gguf
- LLM GGUF: qwen2.5-3b-instruct-q4_k_m.gguf (2104932768 bytes)
- LLM prefill to first token (seconds): 7.515517139666637
- LLM prefill throughput (tokens/second): 198.65565765527938
- LLM generation throughput (tokens/second): 0.38583749507834497
- Measured characters per prompt token: 3.3489618218352306
- Estimated single-turn time (seconds): 406.37545530184633 (1500 prompt tokens + 150 generated tokens + 10-candidate rerank)
- Estimate source: three sequential LLM-only runs; rerank time scaled from 20 pairs in results/hardware_benchmark.json.

## Decisions

- Development model: qwen2.5-3b-instruct-q4_k_m.gguf
- Demo model: qwen2.5-3b-instruct-q4_k_m.gguf
- Reranker top-N: 10
- Character-to-token setting: 3.3489618218352306
