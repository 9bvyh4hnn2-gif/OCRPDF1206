import os
import io
import time
import shutil
import logging
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Optional

import fitz
from tqdm import tqdm

from .config import DEFAULT_DPI
from .tesseract import tessdata_dir
from .pdf_security import is_pdf_user_locked, has_restrictions_no_password, strip_restrictions_inplace
from .imaging import pixmap_to_pil
from .ocr import ocr_image_bytes, detect_lang_for_pdf
from .naming import sanitize_filename, extract_date_from_filename

def is_page_machine_readable(page: fitz.Page) -> bool:
    """Heuristic: page has extractable text."""
    try:
        return bool(page.get_text().strip())
    except Exception:
        return False

def create_searchable_pdf(input_pdf_path: str, output_pdf_path: str, pool: ProcessPoolExecutor) -> bool:
    """
    Create a searchable PDF with per-page OCR only where needed.
    - If PDF is user-locked (encrypted), copy through unchanged (no prompts).
    - After saving, remove catalog/DocMDP restrictions from the OUTPUT only if present.
    Returns True if successful, False if failed.
    """
    try:
        # Skip user-locked files (no prompt)
        if is_pdf_user_locked(input_pdf_path):
            shutil.copyfile(input_pdf_path, output_pdf_path)
            logging.info(f"Copied user-locked PDF without changes: {output_pdf_path}")
            return True

        # Language selection based on readable text
        lang = detect_lang_for_pdf(input_pdf_path)
        if tessdata_dir:
            if "+" in lang:
                ok = all(os.path.exists(os.path.join(tessdata_dir, f"{p}.traineddata")) for p in lang.split("+"))
                use_lang = lang if ok else "eng"
            else:
                use_lang = lang if os.path.exists(os.path.join(tessdata_dir, f"{lang}.traineddata")) else "eng"
        else:
            use_lang = "eng"

        # Build output (OCR only image pages)
        with fitz.open(input_pdf_path) as src, fitz.open() as out:
            # First pass: determine which pages need OCR and render images for them
            pages_to_ocr = []  # list of (page_index, image_bytes)
            page_actions = {}
            for i in range(src.page_count):
                page = src.load_page(i)
                if is_page_machine_readable(page):
                    page_actions[i] = 'copy'
                else:
                    page_actions[i] = 'ocr'
                    try:
                        pix = page.get_pixmap(dpi=DEFAULT_DPI)
                        pil = pixmap_to_pil(pix)
                        try:
                            pix = None
                        except Exception:
                            pass
                        buf = io.BytesIO()
                        pil.save(buf, format='JPEG', quality=85, optimize=True, dpi=(DEFAULT_DPI, DEFAULT_DPI))
                        img_bytes = buf.getvalue()
                        pages_to_ocr.append((i, img_bytes))
                    except Exception as e:
                        logging.error(f"Failed to render page {i} for OCR: {e}")
                        page_actions[i] = 'copy'

            # Submit OCR jobs to the shared pool
            results = {}
            if pages_to_ocr:
                future_to_index = {
                    pool.submit(ocr_image_bytes, img_bytes, use_lang): idx
                    for idx, img_bytes in pages_to_ocr
                }
                for future in as_completed(future_to_index):
                    idx = future_to_index[future]
                    try:
                        pdf_bytes = future.result()
                        results[idx] = pdf_bytes
                    except Exception as e:
                        logging.error(f"Exception in process OCR for page {idx}: {e}")
                        results[idx] = None

            # Insert pages in order, using OCR results when available
            for i in range(src.page_count):
                if page_actions.get(i) == 'copy':
                    out.insert_pdf(src, from_page=i, to_page=i)
                else:
                    pdf_bytes = results.get(i)
                    if pdf_bytes:
                        try:
                            ocrd = fitz.open(stream=pdf_bytes, filetype='pdf')
                            out.insert_pdf(ocrd)
                            ocrd.close()
                        except Exception as e:
                            logging.error(f"Failed inserting OCR page {i}: {e}")
                            out.insert_pdf(src, from_page=i, to_page=i)
                    else:
                        out.insert_pdf(src, from_page=i, to_page=i)

            out.save(output_pdf_path)
            logging.info(f"Saved searchable PDF: {output_pdf_path}")

        # Conditionally strip restrictions on the OUTPUT only if present
        if has_restrictions_no_password(output_pdf_path):
            rewritten = strip_restrictions_inplace(output_pdf_path)
            logging.info(
                f"Restriction cleanup on output {'performed' if rewritten else 'not performed'}: {output_pdf_path}"
            )

        # Optional debug verification
        if logging.getLogger().isEnabledFor(logging.DEBUG):
            try:
                with fitz.open(output_pdf_path) as chk:
                    total_chars = sum(len(p.get_text()) for p in chk)
                    logging.debug(
                        f"Verification {os.path.basename(output_pdf_path)}: "
                        f"total extractable chars = {total_chars}"
                    )
            except Exception as ve:
                logging.debug(f"Verification step failed: {ve}")

        return True

    except Exception as e:
        logging.error(f"Error creating searchable PDF for {input_pdf_path}: {e}")
        return False

def process_single_pdf(filepath: str, source_dir: str, target_dir: str, pool: ProcessPoolExecutor) -> bool:
    relative_path = os.path.relpath(filepath, source_dir)
    target_file = os.path.join(target_dir, os.path.splitext(relative_path)[0] + ".pdf")

    sanitized_target_file = sanitize_filename(target_file)
    if sanitized_target_file is None:
        logging.warning(f"Skipping {relative_path} due to path length constraints")
        return False
        
    os.makedirs(os.path.dirname(sanitized_target_file), exist_ok=True)

    if os.path.exists(sanitized_target_file):
        existing_filename = os.path.basename(sanitized_target_file)
        existing_date = extract_date_from_filename(existing_filename)
        # If already processed today or later, skip; otherwise overwrite
        from datetime import date as _date
        if existing_date and existing_date >= _date.today():
            return True

    try:
        return create_searchable_pdf(filepath, sanitized_target_file, pool)
    except Exception as e:
        logging.error(f"Error processing {relative_path}: {e}")
        return False

def copy_non_pdfs_and_structure(source_dir: str, target_dir: str):
    non_pdf_files = []
    for root, dirs, files in os.walk(source_dir):
        # create dirs
        for d in dirs:
            target_dir_path = os.path.join(target_dir, os.path.relpath(os.path.join(root, d), source_dir))
            os.makedirs(target_dir_path, exist_ok=True)

        # copy non-PDFs
        for file in files:
            if not file.lower().endswith(".pdf"):
                source_file_path = os.path.join(root, file)
                target_file_path = os.path.join(target_dir, os.path.relpath(source_file_path, source_dir))
                sanitized_target_file = sanitize_filename(target_file_path)
                if sanitized_target_file is None:
                    # Skip files that cannot be sanitized
                    logging.warning(f"Skipping file due to path length constraints: {source_file_path}")
                    non_pdf_files.append(os.path.relpath(source_file_path, source_dir))
                    continue
                if not os.path.exists(sanitized_target_file):
                    os.makedirs(os.path.dirname(sanitized_target_file), exist_ok=True)
                    shutil.copy2(source_file_path, sanitized_target_file)
                else:
                    non_pdf_files.append(os.path.relpath(source_file_path, source_dir))
    return non_pdf_files

def process_pdfs(source_dir: str, target_dir: str):
    os.makedirs(target_dir, exist_ok=True)

    # Copy non-PDF files and directory structure
    non_pdf_files = copy_non_pdfs_and_structure(source_dir, target_dir)

    # Collect all PDFs
    pdf_files = []
    for root, _, files in os.walk(source_dir):
        for file in files:
            if file.lower().endswith(".pdf"):
                pdf_files.append(os.path.join(root, file))

    logging.info(f"Total PDF files found: {len(pdf_files)}")

    start_time = time.time()
    total_files = len(pdf_files)
    processed_files = 0
    failed_files = 0

    try:
        # Prefer writing the progress bar to stderr so it appears in terminal windows
        terminal_isatty = (sys.stderr.isatty() or sys.stdout.isatty())
        
        # Use one single shared process pool for all OCR work
        proc_workers = max(1, (os.cpu_count() or 2) - 1)
        with ProcessPoolExecutor(max_workers=proc_workers) as pool:
            with tqdm(
                total=total_files,
                desc="Processing PDFs",
                file=sys.stderr,
                dynamic_ncols=True,
                mininterval=0.5,
                leave=True,
                disable=not terminal_isatty,
            ) as progress_bar:
                # We iterate sequentially over files, but the file processing
                # uses the shared pool to run page OCRs in parallel.
                for pdf in pdf_files:
                    success = process_single_pdf(pdf, source_dir, target_dir, pool)
                    if success:
                        processed_files += 1
                    else:
                        failed_files += 1
                        
                    progress_bar.update(1)
                    if progress_bar.n:
                        elapsed_time = time.time() - start_time
                        remaining_files = max(progress_bar.total - progress_bar.n, 0)
                        eta = (elapsed_time / progress_bar.n) * remaining_files
                        try:
                            progress_bar.set_postfix_str(f"ETA: {eta:.1f}s")
                        except Exception:
                            pass
                            
    except Exception as e:
        logging.error(f"Error during batch processing: {e}")

    elapsed_time = time.time() - start_time
    logging.info(f"Processing completed in {elapsed_time:.2f} seconds")

    print(f"\nTotal files processed: {processed_files}/{total_files} (Failed: {failed_files})")
    print(f"Time taken: {elapsed_time:.2f} seconds")

    return {
        "processed": processed_files,
        "failed": failed_files,
        "total": total_files
    }

def summarize_process(results_stats: dict) -> None:
    logging.info("Summary:")
    logging.info(f"Total files attempted: {results_stats.get('total', 0)}")
    logging.info(f"Total files succeeded: {results_stats.get('processed', 0)}")
    logging.info(f"Total files failed/skipped: {results_stats.get('failed', 0)}")
