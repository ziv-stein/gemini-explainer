# Gemini Explainer

Explains PowerPoint presentations with Google's Gemini model.

The project is a small system of three independent components that never import
each other:

| Folder | Component | What it does |
|---|---|---|
| `web_api/` | Web API | Flask server. Receives uploads and answers status requests. |
| `explainer/` | Explainer | Background process. Explains new uploads with Gemini. |
| `client/` | Python client | Small library for sending requests to the Web API. |

The Web API and the Explainer talk to each other only through two shared folders,
`uploads/` and `outputs/`. The client talks only to the Web API, over HTTP.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export GEMINI_API_KEY="your-api-key"
```

## Usage

### Web API

```bash
python web_api/app.py
```

The server listens on `http://127.0.0.1:5001` and can be started from any
folder. Try it from another terminal:

```bash
curl -F "file=@tests/demo.pptx" http://127.0.0.1:5001/upload
curl -i http://127.0.0.1:5001/status/<uid>
```

### Single file

The stage 1 script still works on a single file:

```bash
python explainer/main.py tests/demo.pptx
```

Output: `tests/demo.json`

## Tests

```bash
python -m pytest
```

## System contract

These are the interfaces between the components. Changing any of them means
changing more than one component.

### 1. Shared folders

- `uploads/` and `outputs/` sit in the project root, next to this README.
- Each component finds them from the location of its own source file, not from
  the current working directory:
  `Path(__file__).resolve().parent.parent / "uploads"`.
- The Web API and the Explainer both create the folders at startup, because
  either of them may start first.

### 2. Endpoints

Base URL: `http://127.0.0.1:5001` (port 5000 is taken by AirPlay on macOS).

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/upload` | Upload a presentation |
| `GET` | `/status/<uid>` | Get the status of an upload |

The UID is part of the path, not a query parameter.

### 3. Upload request

- File field name: `file`.
- Success: HTTP 200, body `{"uid": "<uid>"}`.
- A request without a file, or with a file that is not `.pptx`: HTTP 400.

### 4. Upload filename

```
<timestamp>_<uid>_<original filename>
```

- UID: `uuid.uuid4().hex` (32 hex characters, no underscores).
- The filename is parsed with `name.split("_", 2)`, so underscores inside the
  original filename do not matter.

Check against a name with underscores, dots and spaces:

```
original:  my_deck v2.final.pptx
saved as:  20261214-002312_3f2a9c0d8e7b41a6b5c4d3e2f1a0b9c8_my_deck v2.final.pptx
split:     ["20261214-002312", "3f2a9c0d8e7b41a6b5c4d3e2f1a0b9c8", "my_deck v2.final.pptx"]
```

### 5. Timestamp

- UTC, so that changing the clocks never repeats an hour.
- In filenames: `%Y%m%d-%H%M%S`, for example `20261214-002312`
  (no colons, no underscores).
- In the status response: ISO 8601, for example `2026-12-14T00:23:12+00:00`.

### 6. Output file

- Path: `outputs/<uid>.json`, with the same content as in stage 1.
- An upload is processed exactly when this file exists.

### 7. Status response

```json
{
  "status": "done",
  "filename": "my_deck v2.final.pptx",
  "timestamp": "2026-12-14T00:23:12+00:00",
  "explanation": [{"slide_number": 1, "original_text": "...", "explanation": "..."}]
}
```

| `status` | HTTP | `filename`, `timestamp` | `explanation` |
|---|---|---|---|
| `"done"` | 200 | filled | content of `outputs/<uid>.json` |
| `"pending"` | 200 | filled | `null` |
| `"not found"` | 404 | `null` | `null` |

### Known limitation

Files are written in place, without a temporary name. The Explainer may
therefore pick up an upload that is still being written, and the Web API may
read an output JSON that is still being written. This will be handled when the
Explainer is written; any fix that changes how files are named belongs in this
contract.

## Note

The assignment's `google-generativeai` package is deprecated, so this project uses
the current SDK, `google-genai`, with the `gemini-3.5-flash` model.
