"""Sequentially install the configured small-footprint Ollama benchmark set."""

import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from decks.ollama_benchmark_models import OLLAMA_BENCHMARK_MODELS  # noqa: E402


def installed_models():
    import ollama
    host = __import__("os").getenv("OLLAMA_BASE_URL", __import__("os").getenv("OLLAMA_HOST", "http://localhost:11434"))
    client = ollama.Client(host=host)
    return {item.model or item.name for item in client.list().models}


def main():
    installed = installed_models()
    failures = []
    for index, item in enumerate(OLLAMA_BENCHMARK_MODELS, start=1):
        name = item["name"]
        if name in installed:
            print(f"[{index}/{len(OLLAMA_BENCHMARK_MODELS)}] already installed: {name}", flush=True)
            continue
        print(f"[{index}/{len(OLLAMA_BENCHMARK_MODELS)}] pulling {name} ({item['approx_download']})", flush=True)
        result = subprocess.run(["ollama", "pull", name], check=False)
        if result.returncode:
            failures.append(name)
        else:
            installed.add(name)
    print("Installed benchmark models:")
    for name in sorted(installed.intersection(item["name"] for item in OLLAMA_BENCHMARK_MODELS)):
        print(f"  {name}")
    if failures:
        print("Pull failures: " + ", ".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
