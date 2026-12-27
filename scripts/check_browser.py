"""Offline dashboard interactions in headless Chromium with responses from the in-process mock API."""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from injection_defense.api import create_app  # noqa: E402
from injection_defense.config import Settings  # noqa: E402


def main() -> int:
    chrome = (os.getenv("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
              or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if not Path(chrome).is_file():
        sys.exit("Set CHROME_BIN to a Chrome or Chromium executable.")
    logging.disable(logging.INFO)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        settings = Settings(_env_file=None, default_model_mode="mock", classifier_provider="none",
                            llm_provider="mock", results_dir=tmp / "results")
        with TestClient(create_app(settings)) as client:
            page = client.get("/app/").text
            js = client.get("/app/app.js").text
            fixtures = {url: client.get(url).json() for url in ("/config", "/findings", "/app/demo_examples.json")}
            request = {"document_text": "The park opens in spring.", "model": "mock",
                       "general_task": True, "preset": "E5v2"}
            fixtures["/summarize"] = client.post("/summarize", json=request).raise_for_status().json()

        # The page has no server or network dependency. Test data never includes real documents.
        data = json.dumps(fixtures).replace("<", r"\u003c")
        test = (ROOT / "tests" / "dashboard.js").read_text(encoding="utf-8")
        document = page.replace('<link rel="stylesheet" href="styles.css">', "")
        document = document.replace('<script src="app.js"></script>',
                                    f"<script>const fixtures = {data};\n{test}</script><script>{js}</script>")
        path = tmp / "dashboard.html"
        path.write_text(document, encoding="utf-8")
        result = subprocess.run([chrome, "--headless", "--disable-background-networking", "--disable-sync",
                                 "--disable-default-apps", "--no-first-run", "--no-default-browser-check",
                                 f"--user-data-dir={tmp / 'profile'}", "--force-prefers-reduced-motion",
                                 "--virtual-time-budget=20000", "--dump-dom", path.as_uri()],
                                capture_output=True, timeout=60, text=True)
        status = re.search(r'data-check="([^"]+)"', result.stdout)
        if result.returncode or not status or status[1] != "passed":
            sys.exit(f"Dashboard failed: {status[1] if status else 'no completion marker'}, exit {result.returncode}")
    print("Dashboard passed: preset parity, customization, mock request, checker warning and skipped scoring")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
