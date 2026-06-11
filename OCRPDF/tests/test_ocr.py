import pytest
from ocrpdf.ocr import detect_language

def test_detect_language():
    # Detect English
    assert detect_language("This is a simple text in English.") == "eng"
    
    # Detect German
    assert detect_language("Dies ist ein einfacher Text auf Deutsch.") == "deu"
    
    # Detect French
    assert detect_language("Ceci est un texte simple en français.") == "fra"
    
    # Empty string should fallback to eng due to LangDetectException
    assert detect_language("") == "eng"
    
    # Random characters
    assert detect_language("!@#$%^&*()") == "eng"
