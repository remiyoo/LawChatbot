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
- LLM prefill to first token (seconds): 12.28179137099994
- LLM generation tokens per second: 0.5713276456858014
- Measured characters per prompt token: 3.348961821835231

## Decisions

- Development model: qwen2.5-1.5b-instruct-q4_k_m.gguf
- Demo model: qwen2.5-3b-instruct-q4_k_m.gguf
- Reranker top-N: 10
- Character-to-token setting: 3.348961821835231
