"""Reproducible, small-footprint Ollama models for Study Synth benchmarks.

Sizes are approximate Ollama download sizes; quantization and registry updates
can change them. Models are loaded one at a time by the benchmark runner.
"""

OLLAMA_BENCHMARK_MODELS = [
    {"name": "qwen3:0.6b", "family": "Qwen 3", "parameters": "0.6B", "approx_download": "523 MB"},
    {"name": "qwen3:1.7b", "family": "Qwen 3", "parameters": "1.7B", "approx_download": "1.4 GB"},
    {"name": "qwen3:4b", "family": "Qwen 3", "parameters": "4B", "approx_download": "2.5 GB", "already_installed": True},
    {"name": "gemma3:1b", "family": "Gemma 3", "parameters": "1B", "approx_download": "815 MB"},
    {"name": "gemma3:4b", "family": "Gemma 3", "parameters": "4B", "approx_download": "3.3 GB"},
    {"name": "llama3.2:1b", "family": "Llama 3.2", "parameters": "1B", "approx_download": "1.3 GB"},
    {"name": "llama3.2:3b", "family": "Llama 3.2", "parameters": "3B", "approx_download": "2.0 GB"},
    {"name": "phi3.5:3.8b", "family": "Phi 3.5", "parameters": "3.8B", "approx_download": "2.2 GB"},
    {"name": "phi4-mini:3.8b", "family": "Phi 4 mini", "parameters": "3.8B", "approx_download": "2.5 GB"},
    {"name": "deepseek-r1:1.5b", "family": "DeepSeek R1 distilled", "parameters": "1.5B", "approx_download": "1.1 GB"},
]

