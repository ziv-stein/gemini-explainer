"""Explain all the slides of a presentation concurrently with Gemini."""

import asyncio

from google import genai
from google.genai import errors

from gemini_client import explain_slide
from pptx_parser import SlideText

MAX_CONCURRENT_REQUESTS = 5
MAX_ATTEMPTS = 4
FIRST_RETRY_DELAY_SECONDS = 2
RETRYABLE_STATUS_CODES = {429, 503}


async def explain_with_retry(client: genai.Client, slide: SlideText) -> str:
    """Explain one slide, waiting and retrying while Gemini is busy or throttled."""
    for attempt in range(1, MAX_ATTEMPTS):
        try:
            return await explain_slide(client, slide)
        except errors.APIError as error:
            if error.code not in RETRYABLE_STATUS_CODES:
                raise
            await asyncio.sleep(FIRST_RETRY_DELAY_SECONDS * 2 ** (attempt - 1))
    return await explain_slide(client, slide)


async def explain_slides(client: genai.Client, slides: list[SlideText]) -> list[str]:
    """Explain all slides concurrently, sending only a few requests at a time."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def explain_limited(slide: SlideText) -> str:
        async with semaphore:
            return await explain_with_retry(client, slide)

    return await asyncio.gather(*(explain_limited(slide) for slide in slides))
