"""Fixtures for the tests.

The Web API and the Explainer run as real processes. Each test gets its own
temporary data folder for them, so the tests never touch the project's data
and never see old uploads.

Tests that use the database inside the test process have one more problem:
explainer_db reads the data folder only once, when it is first imported.
So this file, which pytest loads before any test file, points the test
process at its own temporary folder before anything imports explainer_db.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from explainer_client import (
    ExplainerClient,
    ServerUnreachableError,
    UploadNotFoundError,
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
WEB_API_SCRIPT = PROJECT_DIR / "web_api" / "app.py"
EXPLAINER_SCRIPT = PROJECT_DIR / "explainer" / "worker.py"
DATA_DIR_VARIABLE = "GEMINI_EXPLAINER_DATA_DIR"
STARTUP_TIMEOUT_SECONDS = 15
SHUTDOWN_TIMEOUT_SECONDS = 10
UNKNOWN_UID = "0" * 32

# Deleted when the test run ends.
TEST_PROCESS_DATA_DIR = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
os.environ[DATA_DIR_VARIABLE] = TEST_PROCESS_DATA_DIR.name


def start_process(script: Path, log_path: Path, data_dir: Path) -> subprocess.Popen:
    """Start a script in the background with this test's data folder.

    Its output goes to log_path, so a full pipe can never block it and the
    log can be read when a test fails.
    """
    environment = {**os.environ, DATA_DIR_VARIABLE: str(data_dir)}
    with log_path.open("w", encoding="utf-8") as log_file:
        # The process outlives this function; stop_process() ends it.
        return subprocess.Popen(  # pylint: disable=consider-using-with
            [sys.executable, str(script)],
            stdout=log_file,
            stderr=subprocess.STDOUT,
            env=environment,
        )


def stop_process(process: subprocess.Popen) -> None:
    """Ask the process to stop, and kill it if it does not stop in time."""
    process.terminate()
    try:
        process.wait(SHUTDOWN_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def server_is_up(client: ExplainerClient) -> bool:
    """Return True if a server answers at the client's address."""
    try:
        client.status(UNKNOWN_UID)
    except UploadNotFoundError:
        return True
    except ServerUnreachableError:
        return False
    return True


@pytest.fixture(name="client")
def fixture_client() -> ExplainerClient:
    """A client for the Web API at its default address."""
    return ExplainerClient(timeout=5)


@pytest.fixture(name="data_dir")
def fixture_data_dir(tmp_path: Path) -> Path:
    """An empty data folder for this test only."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    return data_dir


@pytest.fixture(name="web_api")
def fixture_web_api(client: ExplainerClient, data_dir: Path, tmp_path: Path):
    """Run the Web API for one test and stop it afterwards."""
    if server_is_up(client):
        pytest.fail(
            f"Another server already answers at {client.base_url}. "
            "Stop it first, or the test would talk to the wrong server."
        )
    log_path = tmp_path / "web_api.log"
    process = start_process(WEB_API_SCRIPT, log_path, data_dir)
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while not server_is_up(client):
            if process.poll() is not None or time.monotonic() > deadline:
                pytest.fail(f"The Web API did not start. See {log_path}")
            time.sleep(0.2)
        yield process
    finally:
        stop_process(process)


@pytest.fixture(name="explainer")
def fixture_explainer(data_dir: Path, tmp_path: Path):
    """Run the Explainer for one test and stop it afterwards."""
    process = start_process(EXPLAINER_SCRIPT, tmp_path / "explainer.log", data_dir)
    try:
        yield process
    finally:
        stop_process(process)
