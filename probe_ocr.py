from paddleocr import PaddleOCR
import inspect
from PIL import Image, ImageDraw, ImageFont
import tempfile
import os

print("--- ocr() signature ---")
print(inspect.signature(PaddleOCR.ocr))
print()

work = tempfile.mkdtemp()
img_path = os.path.join(work, "sample.png")
img = Image.new("RGB", (800, 200), color="white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("arial.ttf", 60)
except Exception:
    font = ImageFont.load_default()
draw.text((20, 60), "INVOICE 4471", fill="black", font=font)
img.save(img_path)

engine = PaddleOCR(use_textline_orientation=True, lang="en", enable_mkldnn=False)
result = engine.ocr(img_path)

print("--- result type ---")
print(type(result))
print("--- len ---")
print(len(result) if hasattr(result, "__len__") else "no len")
print("--- result[0] type ---")
print(type(result[0]))
print("--- repr of result[0] (first 1500 chars) ---")
print(repr(result[0])[:1500])
if hasattr(result[0], "keys"):
    print("--- result[0] keys ---")
    print(list(result[0].keys()))