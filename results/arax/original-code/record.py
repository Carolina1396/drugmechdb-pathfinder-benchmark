"""Record NodeNorm traffic, then use the existing official-suite recorder."""
from test_harness.main import cli  # gevent initialization must come first

import json
import runpy
import sys
from pathlib import Path
import httpx

output = Path(sys.argv[sys.argv.index("--output_dir") + 1]) / "normalization"
output.mkdir(parents=True, exist_ok=True)
original_post = httpx.Client.post
counter = 0


def recorded_post(self, url, *args, **kwargs):
    global counter
    if not str(url).endswith("/get_normalized_nodes"):
        return original_post(self, url, *args, **kwargs)
    counter += 1
    path = output / f"{counter:03d}.json"
    evidence = {"url": str(url), "request": kwargs.get("json")}
    try:
        response = original_post(self, url, *args, **kwargs)
        evidence["status_code"] = response.status_code
        try:
            evidence["response"] = response.json()
        except ValueError:
            evidence["body"] = response.text
        return response
    except Exception as error:
        evidence["error"] = repr(error)
        raise
    finally:
        path.write_text(json.dumps(evidence, indent=2) + "\n")


httpx.Client.post = recorded_post
runpy.run_path(str(Path(__file__).resolve().parents[2] / "pathfinder-assets/run_testharness.py"), run_name="__main__")
