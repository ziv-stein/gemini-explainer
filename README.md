# Gemini Explainer

Explains PowerPoint presentations with Google's Gemini model.
The script reads a `.pptx` file, asks Gemini to explain each slide (concurrently,
with `asyncio`) and saves the explanations to a JSON file with the same name.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your-api-key"
```

## Usage

```bash
python main.py tests/demo.pptx
```

Output: `tests/demo.json`

## Tests

```bash
python -m pytest
```

## Note

The assignment's `google-generativeai` package is deprecated, so this project uses
the current SDK, `google-genai`, with the `gemini-3.5-flash` model.
