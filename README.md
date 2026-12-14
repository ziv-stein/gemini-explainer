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
changing more than one component, so they are written down here first.

### 1. Shared folders

- `uploads/` and `outputs/` sit in the project root, next to this README.
- Each component finds them from the location of its own source file, never from
  the current working directory:
  `Path(__file__).resolve().parent.parent / "uploads"`.
  This works no matter which folder the component is started from.
- Both the Web API and the Explainer create the two folders at startup
  (`mkdir(parents=True, exist_ok=True)`). Git does not store empty folders, and
  either component may be started first.
- `uploads/`, `outputs/` and `logs/` are runtime data and are listed in
  `.gitignore`.

### 2. Endpoints

Base URL: `http://127.0.0.1:5001`. Port 5000 is avoided because macOS uses it
for the AirPlay Receiver.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/upload` | Upload a presentation |
| `GET` | `/status/<uid>` | Get the status of an upload |

The UID is part of the path, not a query parameter: it identifies the resource
being asked about, and a request without it does not match the route at all.

### 3. Upload request

- Content type: `multipart/form-data`.
- File field name: `file`.
- Only `.pptx` files are accepted.
- Success: HTTP 200, body `{"uid": "<uid>"}`.
- Missing field, empty filename or a non-`.pptx` file: HTTP 400, body
  `{"error": "<reason>"}`.

### 4. Upload filename

```
<timestamp>_<uid>_<original filename>
```

- UID: `uuid.uuid4().hex`, 32 lowercase hex characters (no hyphens or
  underscores).
- Timestamp: see section 5. It contains no underscores.
- The original filename comes last because it is the only free-form part.
  Parsing uses `name.split("_", 2)`: the first two underscores are always the
  separators, so underscores inside the original name never matter.
- Only the base name of the uploaded filename is kept (`Path(name).name`), so a
  name like `../../evil.pptx` cannot escape the folder. `secure_filename` is not
  used, because it replaces spaces and drops Hebrew letters, and the status must
  return the original name.
- The timestamp comes first so that the files sort by upload time.

Check against a name with underscores, dots and spaces:

```
original:  my_deck v2.final.pptx
saved as:  20261214-002312_3f2a9c0d8e7b41a6b5c4d3e2f1a0b9c8_my_deck v2.final.pptx
split:     ["20261214-002312", "3f2a9c0d8e7b41a6b5c4d3e2f1a0b9c8", "my_deck v2.final.pptx"]
```

The Web API first saves an upload under a temporary name that starts with `.`,
then renames it to the final name. The Explainer skips names that start with `.`,
so it never reads a half-written file.

### 5. Timestamp

- Always UTC. Local time in Israel repeats an hour when the clocks go back, so
  local timestamps can collide or sort out of order.
- In filenames: `%Y%m%d-%H%M%S`, for example `20261214-002312`. No colons
  (not allowed in macOS and Windows filenames) and no underscores (the
  separator). Parsing back:
  `datetime.strptime(text, "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)`.
- In the status response: ISO 8601, for example `2026-12-14T00:23:12+00:00`.
  The client parses it with `datetime.fromisoformat`.

### 6. Output file

- Path: `outputs/<uid>.json`.
- Content: the same list as in stage 1, one object per slide with
  `slide_number`, `original_text` and `explanation`.
- The Explainer writes to `outputs/<uid>.json.tmp` and then renames it, so the
  Web API never reads a half-written JSON.
- An upload counts as processed exactly when `outputs/<uid>.json` exists. The
  Explainer uses the same rule to find new uploads, so old uploads are never
  processed again.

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

A UID that is not 32 lowercase hex characters is answered as `"not found"`
without searching the folder, so characters like `*` never reach a file search.

### Open question

If a file cannot be processed (for example a corrupt `.pptx`), the rule above
would make the Explainer retry it every iteration. To be decided when the
Explainer is written.

## Dependencies

Each component has its own `requirements.txt`, so it can be installed and
deployed on its own, without the packages of the others (the client does not
need Gemini, the Explainer does not need Flask). `requirements-dev.txt` in the
root includes all three plus `pytest`, for developing and testing the whole
system in one virtual environment.

## Note

The assignment's `google-generativeai` package is deprecated, so this project uses
the current SDK, `google-genai`, with the `gemini-3.5-flash` model.
