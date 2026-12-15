"""Explain a PowerPoint presentation with Gemini and save the result as JSON."""

import asyncio
import sys
from pathlib import Path

from google import genai

from slide_explainer import explain_slides
from json_writer import build_results, get_output_path, save_results
from pptx_parser import extract_slide_texts


async def explain_presentation(pptx_path: str) -> Path:
    """Run the whole flow for one presentation and return the JSON path."""
    slides = extract_slide_texts(pptx_path)
    client = genai.Client()
    explanations = await explain_slides(client, slides)
    output_path = get_output_path(pptx_path)
    save_results(build_results(slides, explanations), output_path)
    return output_path


def main() -> None:
    """Read the presentation path from the command line and explain it."""
    if len(sys.argv) != 2:
        print("Usage: python main.py <presentation.pptx>")
        sys.exit(1)
    output_path = asyncio.run(explain_presentation(sys.argv[1]))
    print(f"Saved explanations to {output_path}")


if __name__ == "__main__":
    main()
