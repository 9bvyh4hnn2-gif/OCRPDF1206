import os
import sys
import shutil
import logging
from pathlib import Path
import pytesseract

tesseract_cmd = None
tessdata_dir = None

def _pick_tesseract_and_tessdata():
    base = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    localapp = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\%USERNAME%\AppData\Local"))

    # Candidate executables
    cand_exec = [
        base / "Tesseract-OCR" / "tesseract.exe",                           # bundled (PyInstaller)
        Path(os.environ.get("TESSERACT_PATH", "")),                         # env override
        localapp / "Programs" / "Tesseract-OCR" / "tesseract.exe",          # user-local install
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    exe = next((p for p in cand_exec if p and p.exists()), None)
    if exe is None:
        found = shutil.which("tesseract")
        exe = Path(found) if found else None

    # Candidate tessdata dirs
    cand_tess = []
    if exe:
        cand_tess += [exe.parent / "tessdata"]                              # alongside the exe
    cand_tess += [
        base / "Tesseract-OCR" / "tessdata",                                # bundled
        base / "tessdata",                                                  # project-local
    ]
    # If user provided TESSDATA_PREFIX, consider both forms
    tdp = os.environ.get("TESSDATA_PREFIX")
    if tdp:
        cand_tess += [Path(tdp), Path(tdp) / "tessdata"]

    tess = next((p for p in cand_tess if p and p.exists()), None)
    return (str(exe) if exe else None, str(tess) if tess else None)

def configure_tesseract():
    global tesseract_cmd, tessdata_dir
    tesseract_cmd, tessdata_dir = _pick_tesseract_and_tessdata()

    if not tesseract_cmd:
        logging.error("tesseract.exe not found. Bundle it or install Tesseract.")
    else:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        
    if not tessdata_dir:
        logging.warning("tessdata directory not found. Language data may be missing.")
