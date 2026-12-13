# Hardware and speed report

Values below are generated from `results/hardware_benchmark.json`.

## Runtime

- Platform: Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.41
- Processor: Intel(R) Core(TM) Ultra 7 255H
- Logical CPUs: 16
- Memory visible to container (bytes): 16510726144
- Profile: cpu

## Measurements

- Embedding chunks per second: 15.97026879603681
- Reranker mean latency (seconds): 21.365841043499994
- LLM prefill to first token (seconds): 2.535597695999968
- LLM generation tokens per second: 0.42085855874042066
- Measured characters per prompt token: 3.348961821835231

## Index measurements

Values below are generated from `results/index_benchmark.json`.

- small/fixed: 904.0142012470001 seconds; 16506 chunks; 14337 cache hits; 2169 cache misses.
- small/structure: 2236.2934436339997 seconds; 16070 chunks; 211 cache hits; 15859 cache misses.
- tiny/structure: 106.14592874099998 seconds; 681 chunks; 3 cache hits; 678 cache misses.

## Decisions

- Development model: qwen2.5-1.5b-instruct-q4_k_m.gguf
- Demo model: qwen2.5-3b-instruct-q4_k_m.gguf
- Reranker top-N: 10
- Character-to-token setting: 3.348961821835231
