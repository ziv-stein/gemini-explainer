"""Extract and clean the text of each slide in a PowerPoint presentation."""

import re
from typing import NamedTuple

from pptx import Presentation
from pptx.exc import PackageNotFoundError


class InvalidPresentationError(ValueError):
    """The file is not a PowerPoint presentation that can be read."""


class SlideText(NamedTuple):
    """The cleaned text of one slide and its position in the presentation."""

    number: int
    text: str


def clean_text(raw_text: str) -> str:
    """Collapse repeated whitespace inside each line and drop empty lines."""
    lines = (re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines())
    return "\n".join(line for line in lines if line)


def get_slide_raw_text(slide) -> str:
    """Join the text of all text boxes on a slide, one box per line."""
    return "\n".join(
        shape.text_frame.text for shape in slide.shapes if shape.has_text_frame
    )


def extract_slide_texts(pptx_path: str) -> list[SlideText]:
    """Return the cleaned text of every slide that contains text.

    Raises InvalidPresentationError if the file is not a presentation.
    """
    try:
        presentation = Presentation(pptx_path)
    except PackageNotFoundError as error:
        # python-pptx says "Package not found" also for a file that exists
        # but is not a presentation, which is misleading.
        raise InvalidPresentationError(
            "The file is not a valid PowerPoint presentation"
        ) from error
    slide_texts = []
    for number, slide in enumerate(presentation.slides, start=1):
        text = clean_text(get_slide_raw_text(slide))
        if text:
            slide_texts.append(SlideText(number, text))
    return slide_texts
