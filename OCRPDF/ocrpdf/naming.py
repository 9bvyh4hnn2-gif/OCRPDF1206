import os
import re
import logging
from datetime import datetime
from typing import Optional

DATE_PATTERNS = [
    r"^\d{4} \d{2} \d{2}",  # YYYY MM DD
    r"^\d{4}\d{2}\d{2}",    # YYYYMMDD
    r"^\d{2}\d{2}\d{2}",    # YYMMDD
    r"^\d{2} \d{2} \d{4}",  # DD MM YYYY
    r"^\d{2} \d{2} \d{4}",  # MM DD YYYY (regex identical to above, handles both)
    r"^\d{2} \d{4}",        # MM YYYY
]

def sanitize_filename(filepath: str, max_length: int = 250) -> Optional[str]:
    """Prefix date if missing, avoid .pdf.pdf and enforce max path length.
    
    Returns None if filename cannot be shortened to fit max_length.
    """
    directory, filename = os.path.split(filepath)

    # Remove double .pdf endings
    base, ext = os.path.splitext(filename)
    if ext.lower() == ".pdf" and base.lower().endswith(".pdf"):
        base = base[:-4]
        filename = base + ext

    # Date prefix logic
    date_prefix = datetime.now().strftime("%Y %m %d - ")
    if not any(re.match(pattern, base) for pattern in DATE_PATTERNS):
        filename = date_prefix + filename
        base, ext = os.path.splitext(filename)

    # Enforce path length
    full_path = os.path.join(directory, filename)
    if len(full_path) > max_length:
        excess = len(full_path) - max_length
        if excess >= len(base):
            # Fallback: try a numbered filename (e.g., "1.pdf", "2.pdf", etc.)
            counter = 1
            while counter <= 999999:
                numbered_filename = f"{counter}{ext}"
                test_path = os.path.join(directory, numbered_filename)
                if len(test_path) <= max_length:
                    return test_path
                counter += 1
            # If even numbered filenames don't work, return None to skip the file
            logging.warning(f"Cannot sanitize filename within max_length {max_length}: {filepath}")
            return None
        shortened_base = base[:-excess]
        filename = shortened_base + ext

    return os.path.join(directory, filename)

def extract_date_from_filename(filename: str):
    for pattern in DATE_PATTERNS:
        m = re.match(pattern, filename)
        if not m:
            continue
        date_str = m.group()
        try:
            if " " in date_str:
                # try most specific first
                for fmt in ("%Y %m %d", "%d %m %Y", "%m %d %Y", "%m %Y"):
                    try:
                        return datetime.strptime(date_str, fmt).date()
                    except ValueError:
                        continue
            else:
                if len(date_str) == 6:
                    return datetime.strptime(date_str, "%y%m%d").date()
                return datetime.strptime(date_str, "%Y%m%d").date()
        except ValueError:
            continue
    return None
