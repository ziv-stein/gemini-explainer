"""Save slide explanations to a JSON file next to the presentation."""

import json
from pathlib import Path

from pptx_parser import SlideText


def get_output_path(pptx_path: str) -> Path:
    """Return a JSON path with the same base name as the presentation."""
    return Path(pptx_path).with_suffix(".json")


def build_results(slides: list[SlideText], explanations: list[str]) -> list[dict]:
    """Pair each slide with its explanation in a JSON-ready structure."""
    return [
        {
            "slide_number": slide.number,
            "original_text": slide.text,
            "explanation": explanation,
        }
        for slide, explanation in zip(slides, explanations, strict=True)
    ]


def save_results(results: list[dict], output_path: Path) -> None:
    """Write the results to a JSON file, keeping non-English text readable.

    The file is written under a temporary name and then renamed, so a reader
    never sees a half-written file.
    """
    temp_path = output_path.with_name(output_path.name + ".tmp")
    with temp_path.open("w", encoding="utf-8") as output_file:
        json.dump(results, output_file, ensure_ascii=False, indent=2)
    temp_path.replace(output_path)
