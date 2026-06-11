import os
import sys
import argparse
import logging
import multiprocessing
import tkinter as tk
from tkinter import filedialog
from datetime import datetime

from .tesseract import configure_tesseract
from .pipeline import process_pdfs, summarize_process

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

def main():
    # Crucial for PyInstaller frozen Windows builds with multiprocessing
    multiprocessing.freeze_support()
    
    setup_logging()
    
    # Configure tesseract (does not run at import time)
    configure_tesseract()

    parser = argparse.ArgumentParser(description="Batch OCR PDFs into searchable PDFs")
    parser.add_argument("--source", "-s", help="Source directory containing PDFs")
    parser.add_argument("--target", "-t", help="Explicit target directory (optional)")
    args = parser.parse_args()

    source_dir = args.source

    # If no CLI source provided, prefer console input when available
    if not source_dir:
        try:
            if sys.stdin and sys.stdin.isatty():
                source_dir = input("Enter source directory path: ").strip().strip('"')
            else:
                # No console available (frozen --noconsole); fall back to a folder picker
                root = tk.Tk()
                root.withdraw()
                source_dir = filedialog.askdirectory(title="Select source directory")
                root.destroy()
        except (KeyboardInterrupt, EOFError, RuntimeError):
            logging.error("Input aborted or not available. Exiting.")
            return

    if not source_dir:
        logging.error("No source directory provided. Exiting.")
        return

    source_dir = os.path.abspath(source_dir)
    if not os.path.isdir(source_dir):
        logging.error(f"Source directory does not exist: {source_dir}")
        return

    # Build automatic target directory: same parent, date prefix, original folder name + _paste
    parent = os.path.dirname(source_dir.rstrip("\\/"))
    base = os.path.basename(source_dir.rstrip("\\/"))
    date_prefix = datetime.now().strftime("%Y %m %d - ")
    target_dir = args.target or os.path.join(parent, f"{date_prefix}{base}_paste")

    # Normalize and validate
    src = os.path.abspath(source_dir)
    dst = os.path.abspath(target_dir)

    if src == dst:
        logging.error("Source and Target directories are the same. Exiting.")
        return

    common = os.path.commonpath([src, dst])
    if common == src or common == dst:
        logging.error("One directory is a subfolder of the other. Exiting.")
        return

    logging.info(f"Source: {src}")
    logging.info(f"Target: {dst}")

    stats = process_pdfs(src, dst)
    summarize_process(stats)

if __name__ == "__main__":
    main()
