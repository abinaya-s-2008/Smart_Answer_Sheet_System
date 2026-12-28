import json
import os
import fitz
from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image

load_dotenv()

PROMPT = """
Extract details from this exam answer sheet front page and return ONLY valid JSON with these exact keys:
{
  "register_number": "",
  "roll_no": "",
  "year": "",
  "branch": "",
  "section": "",
  "semester": "",
  "subject_code": "",
  "subject_name": "",
  "exam_type": "",
  "exam_date": "",
  "part_a_total": "",
  "q6": "",
  "q7": "",
  "q8": "",
  "grand_total": ""
}
Rules:
- Read handwritten digits and text carefully.
- Extract year (e.g., 1, 2, 3, 4 or I–IV), branch (e.g., CSE, IT, AI&DS), section (e.g., A, B), and semester (e.g., 1–8 or I–VIII) if visible.
- If a field is blank or unclear, use "".
- Return JSON only.
"""


def _extract_from_pil_image(image: Image.Image) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[image, PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    return json.loads(response.text)


def extract_fields_from_file(file_path: str) -> dict:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()

    if ext in [".jpg", ".jpeg", ".png"]:
        with Image.open(file_path) as img:
            return _extract_from_pil_image(img.convert("RGB"))

    if ext == ".pdf":
        doc = fitz.open(file_path)
        try:
            page = doc[0]
            pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            return _extract_from_pil_image(img)
        finally:
            doc.close()

    raise ValueError("Unsupported file format. Use JPG, JPEG, PNG, or PDF.")


def extract_text(file_path: str) -> str:
    """Backward-compatible wrapper if existing callers expect a string."""
    data = extract_fields_from_file(file_path)
    return json.dumps(data, indent=2)