# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=10"]
# ///
"""Вырезки из снимков работающего цифрового двойника для слайдов PRES-001."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

SRC = Path(r"R:/Aspa/docs/Материалы/План_генератора_2026-10/visuals/runtime")
OUT = Path(__file__).resolve().parent.parent / "document" / "assets" / "generated"
MANIFEST = OUT / "manifest.json"
CROPS = [
    ("full-connectome/whole-body-60ms.png", "twin-body", (520, 150, 1440, 845),
     "Полный граф ЦНС MaleCNS в теле мухи: 166 700 нейронов, электроды E1 и REF"),
    ("full-connectome/whole-body-60ms.png", "twin-recording", (260, 925, 1920, 1015),
     "Панель записи E1 - REF: локальный потенциал в окне 200 мс"),
    ("body-routes/abdominal-nerve-response.png", "twin-route", (240, 900, 1920, 1075),
     "Отклик брюшного нерва на стимуляцию: времена событий и потенциал"),
]
manifest = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.exists() else []
manifest = [m for m in manifest if not m["asset"].split("/")[-1].startswith("twin-")]
for rel, name, box, note in CROPS:
    img = Image.open(SRC / rel).crop(box)
    path = OUT / f"{name}.png"
    img.save(path)
    manifest.append({
        "asset": f"document/assets/generated/{name}.png",
        "generated_by": "scripts/crop_twin.py",
        "sources": [str(SRC / rel)],
        "crop": list(box),
        "note": note,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })
    print(name, img.size)
text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
MANIFEST.write_text(text, "utf-8")
