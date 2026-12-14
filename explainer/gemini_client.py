"""Build prompts for slides and ask Gemini to explain them."""

from google import genai

from pptx_parser import SlideText

MODEL_NAME = "gemini-3.5-flash"

PROMPT_TEMPLATE = (
    "You are a patient teacher. Explain the following presentation slide "
    "to a beginner software developer.\n"
    "Keep the explanation clear and short: up to 150 words, plain text, "
    "no markdown.\n\n"
    "Slide {number}:\n"
    '"""\n{text}\n"""'
)


def build_prompt(slide: SlideText) -> str:
    """Create the prompt that asks Gemini to explain one slide."""
    return PROMPT_TEMPLATE.format(number=slide.number, text=slide.text)


def parse_reply(reply_text: str | None) -> str:
    """Return the explanation from Gemini's reply, without extra whitespace."""
    if not reply_text:
        raise ValueError("Gemini returned an empty reply")
    return reply_text.strip()


async def explain_slide(client: genai.Client, slide: SlideText) -> str:
    """Send one slide to Gemini and return its explanation."""
    response = await client.aio.models.generate_content(
        model=MODEL_NAME, contents=build_prompt(slide)
    )
    return parse_reply(response.text)
