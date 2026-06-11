import os
import pytest
from datetime import datetime
from ocrpdf.naming import sanitize_filename, extract_date_from_filename

def test_extract_date_from_filename():
    assert extract_date_from_filename("2026 06 02 - file.pdf") == datetime(2026, 6, 2).date()
    assert extract_date_from_filename("20260602_file.pdf") == datetime(2026, 6, 2).date()
    assert extract_date_from_filename("260602_file.pdf") == datetime(2026, 6, 2).date()
    assert extract_date_from_filename("02 06 2026 file.pdf") == datetime(2026, 6, 2).date()
    
    # Negative cases
    assert extract_date_from_filename("file_without_date.pdf") is None
    assert extract_date_from_filename("9999 99 99 - invalid.pdf") is None

def test_sanitize_filename_adds_date():
    sanitized = sanitize_filename("myfolder/myfile.pdf")
    basename = os.path.basename(sanitized)
    today = datetime.now().strftime("%Y %m %d")
    assert basename.startswith(today)
    assert basename.endswith("myfile.pdf")

def test_sanitize_filename_preserves_existing_date():
    original = "myfolder/2026 06 02 - myfile.pdf"
    sanitized = sanitize_filename(original)
    assert os.path.basename(sanitized) == "2026 06 02 - myfile.pdf"

def test_sanitize_filename_fixes_double_extension():
    sanitized = sanitize_filename("myfolder/myfile.pdf.pdf")
    basename = os.path.basename(sanitized)
    assert not basename.endswith(".pdf.pdf")
    assert basename.endswith("myfile.pdf")

def test_sanitize_filename_max_length():
    long_name = "a" * 300 + ".pdf"
    sanitized = sanitize_filename(f"myfolder/{long_name}", max_length=150)
    assert len(sanitized) <= 150
    assert sanitized.endswith(".pdf")
    
def test_sanitize_filename_impossible_length():
    # If the directory name itself is longer than max_length, it cannot be sanitized
    dir_name = "a" * 150
    sanitized = sanitize_filename(f"{dir_name}/file.pdf", max_length=100)
    assert sanitized is None
