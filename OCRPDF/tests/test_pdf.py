import os
import tempfile
import fitz
import pytest

from ocrpdf.pdf_security import is_pdf_user_locked, has_restrictions_no_password
from ocrpdf.tesseract import configure_tesseract
from ocrpdf.pipeline import create_searchable_pdf
import ocrpdf.tesseract

@pytest.fixture(autouse=True)
def setup_tesseract():
    configure_tesseract()

def test_is_pdf_user_locked_unencrypted():
    # Create a temporary unprotected PDF
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Test Document")
        doc.save(tf.name)
        doc.close()
        
        try:
            assert is_pdf_user_locked(tf.name) == False
            assert has_restrictions_no_password(tf.name) == False
        finally:
            os.unlink(tf.name)

def test_ocr_pipeline_smoke():
    # Check if Tesseract is available
    if not ocrpdf.tesseract.tesseract_cmd:
        pytest.skip("Tesseract not available for smoke test")
        
    # Create a small image PDF with no text
    from PIL import Image
    import io
    
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as input_pdf, \
         tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as output_pdf:
         
        img = Image.new('RGB', (100, 100), color='white')
        
        # Save image as PDF
        img.save(input_pdf.name, "PDF", resolution=100.0)
        
        try:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=1) as pool:
                success = create_searchable_pdf(input_pdf.name, output_pdf.name, pool)
                assert success == True
        finally:
            os.unlink(input_pdf.name)
            os.unlink(output_pdf.name)
