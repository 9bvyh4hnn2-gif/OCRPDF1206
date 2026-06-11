from langdetect import DetectorFactory

# --------------------------------------------------------------------------------------
# Deterministic langdetect
# --------------------------------------------------------------------------------------
DetectorFactory.seed = 0

# --------------------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------------------
DEFAULT_DPI = 300
# Size / compression tuning (reduce output PDF size)
TARGET_DPI = 200          # render / embedded DPI for generated PDFs
JPEG_QUALITY = 70         # JPEG quality for color pages (0-100)
MAX_PIXEL_WIDTH = 2500    # downscale very wide pages to this width
