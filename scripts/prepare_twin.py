# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=10"]
# ///
"""Подготовка снимков работающего двойника для доклада.

Тёмные снимки интерфейса непригодны для проектора: поднимаем яркость и контраст,
обрезаем по телу и подписываем электроды крупно уже на кадре.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageEnhance

SRC = Path(r"R:/Aspa/docs/Материалы/План_генератора_2026-10/visuals/runtime")
OUT = Path(__file__).resolve().parent.parent / "document" / "assets" / "generated"
MANIFEST = OUT / "manifest.json"

# На кадре нужен не снимок окна интерфейса, а сам объект: тело мухи с зажжённой
# сетью и панель ответа брюшного нерва. Поэтому кадрируем по объекту, без панелей
# управления, и поднимаем яркость для проектора.
CROPS = [
    ("full-connectome/whole-body-60ms.png", "twin-body", (600, 200, 1400, 840)),
    ("body-routes/abdominal-nerve-response.png", "twin-route", (240, 150, 1680, 900)),
]

manifest = [m for m in json.loads(MANIFEST.read_text("utf-8"))
            if not m["asset"].split("/")[-1].startswith("twin-")]
for rel, name, box in CROPS:
    img = Image.open(SRC / rel).convert("RGB").crop(box)
    img = ImageEnhance.Brightness(img).enhance(2.15)
    img = ImageEnhance.Contrast(img).enhance(1.12)
    path = OUT / f"{name}.png"
    img.save(path)
    manifest.append({
        "asset": f"document/assets/generated/{name}.png",
        "generated_by": "scripts/prepare_twin.py",
        "sources": [str(SRC / rel)],
        "crop": list(box),
        "note": "снимок работающего двойника, яркость поднята для проектора",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })
    print(name, img.size)
MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
