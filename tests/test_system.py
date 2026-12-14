"""System test: run the explainer script on the demo presentation."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
EXPLAINER_SCRIPT = Path("explainer") / "main.py"
DEMO_PRESENTATION = Path("tests") / "demo.pptx"
EXPECTED_OUTPUT = Path("tests") / "demo.json"
EXPECTED_SLIDE_NUMBERS = [1, 2, 4]
SCRIPT_TIMEOUT_SECONDS = 180


@pytest.mark.skipif(
    not os.environ.get("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY is not set",
)
def test_script_creates_json_for_demo_presentation():
    """Running the script on the demo deck creates a valid JSON file."""
    output_path = PROJECT_DIR / EXPECTED_OUTPUT
    output_path.unlink(missing_ok=True)

    completed = subprocess.run(
        [sys.executable, str(EXPLAINER_SCRIPT), str(DEMO_PRESENTATION)],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT_SECONDS,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert output_path.exists()
    results = json.loads(output_path.read_text(encoding="utf-8"))
    assert [result["slide_number"] for result in results] == EXPECTED_SLIDE_NUMBERS
    assert all(result["explanation"] for result in results)
