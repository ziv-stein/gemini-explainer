# Gemini Explainer

Explains PowerPoint presentations with Gemini.

| Folder | Part | What it does |
|---|---|---|
| `web_api/` | Web API | Receives uploads and answers status requests. |
| `explainer/` | Explainer | Explains waiting uploads with Gemini. |
| `client/` | Client | Python client for the Web API. |
| `database/` | `explainer_db` package | The database tables and the data paths. A library, not a component: it does not run by itself. |

The Web API and the Explainer do not import each other. Both import
`explainer_db`, and share the database and the `uploads/` and `outputs/`
folders. The client talks to the Web API over HTTP only, and does not need
`explainer_db`.

## Setup

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export GEMINI_API_KEY="your-api-key"
```

- Run `pip install` from the root. It installs `./database` by a relative
  path, and pip reads that path from the current folder.
- `explainer_db` is installed in editable mode (`-e`). It finds the project
  from its own location, so its code must stay inside the project.

The Web API and the Explainer create missing tables when they start, and keep
existing data. To delete all the data and rebuild the tables, for example
after changing the classes in `models.py`:

```bash
python -m explainer_db.init_db
```

## Run

### Web API

```bash
python web_api/app.py
```

From another terminal:

```bash
curl -F "file=@tests/demo.pptx" http://127.0.0.1:5001/upload
curl -F "file=@tests/demo.pptx" -F "email=you@example.com" http://127.0.0.1:5001/upload
curl http://127.0.0.1:5001/status/<uid>
curl "http://127.0.0.1:5001/status?filename=demo.pptx&email=you@example.com"
```

### Explainer

```bash
python explainer/worker.py
```

- It takes the oldest waiting upload from the database, explains it, and
  takes the next one. When there is nothing to do, it checks every 10 seconds.
- A failed upload is tried again after 5 minutes, up to 3 attempts in total.
- If it stops in the middle (Ctrl+C, a crash), the upload goes back in line
  when it starts again.
- Run only one Explainer at a time.

### Python client

Run from the `client/` folder, while the Web API and the Explainer run:

```python
from explainer_client import ExplainerClient

client = ExplainerClient()  # or ExplainerClient("http://host:port")
uid = client.upload("../tests/demo.pptx", email="you@example.com")  # email is optional

status = client.wait_until_finished(uid)  # checks again and again, up to 5 minutes
if status.is_done():
    for slide in status.explanation:
        print(slide["slide_number"], slide["explanation"])
else:
    print("Failed:", status.error)

# One check, by UID or by filename and email (the user's latest upload):
status = client.status(uid)
status = client.latest_status("../tests/demo.pptx", "you@example.com")
```

`Status` has the fields of the status response (see the contract), and
`is_pending()`, `is_processing()`, `is_done()`, `is_failed()` and
`is_finished()` (done or failed). `timestamp` is the old name of
`upload_time`, and is deprecated.

| Exception | When |
|---|---|
| `InvalidRequestError` | The server rejected the request (400). The message says why. |
| `UploadNotFoundError` | No such upload (404). |
| `ServerError` | An error on the server (5xx). |
| `ServerUnreachableError` | The server is off, or did not answer in 10 seconds. |
| `WaitTimeoutError` | `wait_until_finished` ran out of time. `last_status` has the last status. |
| `ExplainerError` | The base class of all the above. |

## Tests

```bash
python -m pytest
```

| File | What it tests | Needs Gemini |
|---|---|---|
| `test_database.py` | The `explainer_db` package | No |
| `test_explainer_queue.py` | How the Explainer picks uploads and retries | No |
| `test_web_api.py` | The Web API, through the client | No |
| `test_end_to_end.py` | The whole system, on the demo deck | Yes. Skipped without `GEMINI_API_KEY` |

- The tests use temporary data folders, never the real database.
- Stop any server on port 5001 first.
- pylint: `PYTHONPATH=client:explainer pylint tests`

## Contract

Rules that all parts must follow.

### 1. Folders

The data folder is the project root, or `GEMINI_EXPLAINER_DATA_DIR` if it is
set. The Web API and the Explainer must get the same value. Importing
`explainer_db` creates its three folders:

| Folder | Content |
|---|---|
| `uploads/` | `<uid>.pptx`, the uploaded presentation |
| `outputs/` | `<uid>.json`, the explanation: a list with one `{slide_number, original_text, explanation}` per slide that has text |
| `db/` | `explainer.sqlite3`, the database |

The UID is 32 lowercase hex characters. All other details are in the database.

### 2. Database

**users**: `id`, `email` (unique, saved trimmed and lowercase, up to 254 characters).

**uploads**: `id`, `uid` (unique), `filename` (the original name, 1 to 255
characters), `upload_time`, `finish_time`, `status`, `error_message`,
`attempts`, `user_id` (empty for an anonymous upload).

Deleting a user deletes their uploads.

Access the database only through `explainer_db`, never with plain SQLite.
It turns on foreign key checks for every connection (SQLite does not by
default, and the cascade needs them), and saves every time in UTC without
an offset, which the retry query compares as text.

### 3. Statuses

| Status | Meaning |
|---|---|
| `pending` | Saved by the Web API, waiting for the Explainer. |
| `processing` | The Explainer is working on it. |
| `done` | Explained. The result file exists. Final. |
| `failed` | The last attempt failed. `error_message` says why. |

```
pending → processing → done
              ↓   ↑
             failed      (tried again after a while)
processing → pending     (the Explainer restarted in the middle)
processing → failed      (restarted in the middle, no attempts left)
```

- `failed` is not always final: the Explainer may try it again. How long it
  waits and how many attempts it makes is up to the Explainer.
- `finish_time` is set exactly when the status is `done` or `failed`. The
  database rejects anything else.
- `error_message` keeps the error of the last failed attempt, until the
  upload is done.
- `attempts` counts how many times the Explainer started on the upload.
- Only one Explainer may run at a time. Two Explainers could claim the same
  upload.

### 4. Order of writes

- The Web API saves the file first, and the database row after it. So every
  upload in the database has a complete file.
- The Explainer saves the result file first, and the `done` status after it.
  So every `done` upload has a result. The file is written as
  `<uid>.json.tmp` and then renamed.

### 5. Time

Always UTC. In responses: ISO 8601, for example `2026-12-14T00:23:12.123456+00:00`.

### 6. Endpoints

Server: `http://127.0.0.1:5001` (port 5000 is used by macOS).

| Method | Path | What it does |
|---|---|---|
| `POST` | `/upload` | Uploads a file |
| `GET` | `/status/<uid>` | Status of the upload with this UID |
| `GET` | `/status?filename=<name>&email=<email>` | Status of the user's latest upload with this name |

### 7. Upload

- `file` (required): a `.pptx` file. Its name is 1 to 255 characters.
- `email` (optional): links the upload to a user, who is created if new.
  Missing or empty means an anonymous upload. The email is not checked for
  a valid format, only for its length.
- Success: `200` with `{"uid": "<uid>"}`.
- Anything invalid: `400` with `{"error": "<reason>"}`.

### 8. Status

"Latest" means the latest `upload_time`. On a tie, the one saved last.

```json
{
  "uid": "<uid>",
  "status": "done",
  "filename": "my deck.pptx",
  "upload_time": "2026-12-14T00:23:12.123456+00:00",
  "finish_time": "2026-12-14T00:24:01.654321+00:00",
  "error": null,
  "explanation": [{"slide_number": 1, "original_text": "...", "explanation": "..."}]
}
```

`finish_time` is `null` until done or failed. `error` is the error of the
last failed attempt. It stays while the upload is `pending` or `processing`
again (a retry, or after the Explainer restarted), and is `null` before any
failure and when done. `explanation` is `null` unless done.

| Code | When | Body |
|---|---|---|
| `200` | Found | As above |
| `400` | No query, both kinds of query, only one of filename and email, or an invalid UID | `{"error": "<reason>"}` |
| `404` | No such upload | The same keys, all `null`, and `"status": "not found"` |
| `500` | `done` but the result file is missing | `{"error": "<reason>"}` |

## Note

This project uses `google-genai` with `gemini-3.5-flash`, because the
package in the assignment (`google-generativeai`) is deprecated.
