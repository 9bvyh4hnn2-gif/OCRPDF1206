import os
import io
import logging
from typing import Optional
from PIL import Image
import fitz
import pytesseract
from langdetect import detect
from langdetect.lang_detect_exception import LangDetectException

from .config import MAX_PIXEL_WIDTH, TARGET_DPI
from .tesseract import tessdata_dir

def ocr_image_bytes(img_bytes: bytes, lang: str) -> Optional[bytes]:
    """Worker-friendly OCR: accept image bytes, return PDF bytes or None."""
    try:
        pil = Image.open(io.BytesIO(img_bytes)).convert('RGB')
        # Downscale if too wide
        if pil.width > MAX_PIXEL_WIDTH:
            new_h = int(pil.height * (MAX_PIXEL_WIDTH / pil.width))
            pil = pil.resize((MAX_PIXEL_WIDTH, new_h), Image.LANCZOS)
        pdf_bytes = pytesseract.image_to_pdf_or_hocr(
            pil, lang=lang, extension='pdf', config=f'--dpi {TARGET_DPI}'
        )
        return pdf_bytes
    except Exception as e:
        logging.error(f"Worker OCR failed: {e}")
        return None

def detect_language(text: str) -> str:
    """Map langdetect code to tessdata code."""
    try:
        detected_lang = detect(text)
        lang_code_map = {
            "en": "eng",
            "de": "deu",
            "it": "ita",
            "es": "spa",
            "fr": "fra",
        }
        return lang_code_map.get(detected_lang, "eng")
    except LangDetectException:
        return "eng"

def detect_lang_for_pdf(input_pdf_path: str) -> str:
    """Detect language from first 1–3 pages with text; fallback to deu+eng."""
    try:
        with fitz.open(input_pdf_path) as doc:
            texts = []
            for i in range(min(3, doc.page_count)):
                t = doc.load_page(i).get_text().strip()
                if t:
                    texts.append(t)
            if texts:
                detected = detect(" ".join(texts))
                if detected in {"de", "en"}:
                    return {"de": "deu", "en": "eng"}[detected]
                return detect_language(" ".join(texts))
    except Exception as e:
        logging.warning(f"Language detection fallback for {input_pdf_path}: {e}")
        
    # Check if we have tessdata dir configured
    from .tesseract import tessdata_dir
    if not tessdata_dir:
        return "eng"
        
    # Fallback combo (ensure both exist)
    parts = ["deu", "eng"]
    missing = [p for p in parts if not os.path.exists(os.path.join(tessdata_dir, f"{p}.traineddata"))]
    return "eng" if missing else "deu+eng"
