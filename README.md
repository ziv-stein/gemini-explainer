# Gemini Explainer

Explains PowerPoint presentations with Gemini.

The system has three parts:

| Folder | Part | What it does |
|---|---|---|
| `web_api/` | Web API | Receives files and answers status requests. |
| `explainer/` | Explainer | Explains new files with Gemini. |
| `client/` | Client | Sends requests to the Web API from Python. |

The parts do not import each other.
The Web API and the Explainer share two folders: `uploads/` and `outputs/`.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export GEMINI_API_KEY="your-api-key"
```

## Run

### Web API

```bash
python web_api/app.py
```

Test it from another terminal:

```bash
curl -F "file=@tests/demo.pptx" http://127.0.0.1:5001/upload
curl -i http://127.0.0.1:5001/status/<uid>
```

### Explainer

```bash
python explainer/worker.py
```

It checks `uploads/` every 10 seconds and explains each new file.
Stop it with `Ctrl+C`.

### Python client

Run from the `client/` folder, while the Web API and the Explainer are running:

```python
from explainer_client import ExplainerClient, UploadNotFoundError

client = ExplainerClient()  # or ExplainerClient("http://host:port")
uid = client.upload("../tests/demo.pptx")

status = client.status(uid)
if status.is_done():
    for slide in status.explanation:
        print(slide["slide_number"], slide["explanation"])
else:
    print("Still working, uploaded at", status.timestamp)
```

Errors:

| Exception | When |
|---|---|
| `UploadNotFoundError` | No upload with this UID. |
| `ServerUnreachableError` | The server is off, or did not answer in 10 seconds. |
| `ExplainerError` | Any other error. The base class of the two above. |

### One file, without the server

```bash
python explainer/main.py tests/demo.pptx
```

The result is saved to `tests/demo.json`.

## Tests

```bash
python -m pytest
```

- `test_system.py` runs the stage 1 script on the demo deck.
- `test_end_to_end.py` starts the Web API and the Explainer, uploads the demo
  deck with the client, and waits until it is done. It can take a few minutes.
- Both need `GEMINI_API_KEY`. Without it they are skipped.
- Stop any server you started on port 5001 first.
- The end-to-end test uses a temporary data folder, not `uploads/` and `outputs/`.

To check the tests with pylint: `PYTHONPATH=client pylint tests`.

## Contract

Rules that all parts must follow.

### 1. Folders

- `uploads/` and `outputs/` are in the project root.
- Each part finds them from its own file location, so it works from any folder.
- The Web API and the Explainer create them on startup.
- To use another folder, set `GEMINI_EXPLAINER_DATA_DIR` to the same path
  for both the Web API and the Explainer. The tests use this.

### 2. Endpoints

Server: `http://127.0.0.1:5001` (port 5000 is used by macOS).

| Method | Path | What it does |
|---|---|---|
| `POST` | `/upload` | Uploads a file |
| `GET` | `/status/<uid>` | Returns the status of a file |

### 3. Upload

- The file goes in the field `file`.
- Only `.pptx` files are accepted.
- Success: `200` with `{"uid": "<uid>"}`.
- No file, or not a `.pptx`: `400`.
- Original name longer than 206 bytes: `400`.
  (The saved name must fit in 255 bytes. A Hebrew letter is 2 bytes.)

### 4. File name in `uploads/`

```
<timestamp>_<uid>_<original name>
```

The name is split on the first two `_` only, so the original name can have `_` too.

```
my_deck v2.final.pptx  →  20261214-002312_<uid>_my_deck v2.final.pptx
```

The UID is 32 lowercase hex characters (`uuid4().hex`).

### 5. Time

- Always UTC.
- In file names: `20261214-002312` (format `%Y%m%d-%H%M%S`).
- In the status response: `2026-12-14T00:23:12+00:00` (ISO 8601).

### 6. Result file

- `outputs/<uid>.json`, same content as in stage 1.
- If this file exists, the upload is done.
- If processing fails, no result file is written and the upload stays `pending`.
  The Explainer tries it again after 5 minutes.

### 7. Status response

```json
{
  "status": "done",
  "filename": "my_deck v2.final.pptx",
  "timestamp": "2026-12-14T00:23:12+00:00",
  "explanation": [{"slide_number": 1, "original_text": "...", "explanation": "..."}]
}
```

| `status` | Code | `filename`, `timestamp` | `explanation` |
|---|---|---|---|
| `"done"` | 200 | filled | the result file |
| `"pending"` | 200 | filled | `null` |
| `"not found"` | 404 | `null` | `null` |

### Half-written files

- The Explainer skips uploads that changed in the last 5 seconds.
- The Explainer writes `outputs/<uid>.json.tmp` first, then renames it.

## Note

This project uses `google-genai` with `gemini-3.5-flash`,
because the package in the assignment (`google-generativeai`) is deprecated.
