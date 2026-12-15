"""Flask web API that receives presentation uploads and reports their status."""

from pathlib import Path

from flask import Flask

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = PROJECT_ROOT / "uploads"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

HOST = "127.0.0.1"
PORT = 5001

app = Flask(__name__)


def create_data_folders() -> None:
    """Create the shared uploads and outputs folders if they are missing."""
    for folder in (UPLOADS_DIR, OUTPUTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    """Prepare the shared folders and start the web server."""
    create_data_folders()
    app.run(host=HOST, port=PORT)


if __name__ == "__main__":
    main()
