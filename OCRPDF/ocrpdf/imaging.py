import io
import fitz
import cv2
import numpy as np
from PIL import Image

def pixmap_to_pil(pixmap: fitz.Pixmap) -> Image.Image:
    # Convert Pixmap samples directly to a PIL Image without PNG roundtrip
    try:
        n = getattr(pixmap, "n", None)
        w = getattr(pixmap, "width", None) or getattr(pixmap, "w")
        h = getattr(pixmap, "height", None) or getattr(pixmap, "h")
        samples = getattr(pixmap, "samples", None)
        if samples is None or w is None or h is None:
            # Fallback to safe PNG route if attributes missing
            img_bytes = pixmap.tobytes("png")
            pil_image = Image.open(io.BytesIO(img_bytes))
            return pil_image.convert("RGB")

        if n == 1:
            mode = "L"
        elif n == 4:
            mode = "RGBA"
        else:
            mode = "RGB"

        # Create image directly from raw bytes
        pil_image = Image.frombytes(mode, (w, h), samples)
        return pil_image.convert("RGB")
    except Exception:
        # Last-resort: use existing PNG fallback
        img_bytes = pixmap.tobytes("png")
        pil_image = Image.open(io.BytesIO(img_bytes))
        return pil_image.convert("RGB")

def preprocess_image(pil_image: Image.Image) -> Image.Image:
    """Simple grayscale + Otsu threshold."""
    open_cv_image = np.array(pil_image)
    open_cv_image = cv2.cvtColor(open_cv_image, cv2.COLOR_RGB2GRAY)
    _, processed_image = cv2.threshold(
        open_cv_image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    return Image.fromarray(processed_image)

def is_page_black_and_white(pil_image: Image.Image) -> bool:
    """Heuristic: return True if the page is effectively black-and-white.

    Strategy:
    - Compute mean saturation in HSV; low saturation implies grayscale/BW.
    - If saturation ambiguous, downsample and count unique colors; very few colors -> BW.
    """
    try:
        arr = np.array(pil_image.convert('RGB'))
        if arr.size == 0:
            return False
        hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
        mean_sat = float(np.mean(hsv[:, :, 1]))
        if mean_sat < 15:  # tuned threshold
            return True

        # downsample to speed up unique color count
        height, width = arr.shape[:2]
        target_w = 200
        target_h = max(1, int(target_w * (height / width)))
        small = cv2.resize(arr, (target_w, target_h), interpolation=cv2.INTER_AREA)
        pixels = small.reshape(-1, 3)
        uniq = np.unique(pixels, axis=0)
        if uniq.shape[0] < 512:
            return True
    except Exception:
        return False
    return False
