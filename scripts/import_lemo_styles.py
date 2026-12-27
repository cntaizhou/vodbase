"""从 vendor/lemo-opuscar 生成风格元数据副本 references/lemo-opuscar/catalog.json。

用法：python scripts/import_lemo_styles.py
只读取 styles/*/style.json 的元数据（名称/分类/用途），不复制上游风格文档与演示素材。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "vendor" / "lemo-opuscar"
OUT = ROOT / "references" / "lemo-opuscar"


def main() -> None:
    rows = []
    for path in sorted(SRC.glob("styles/*/style.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        slug = str(data.get("slug") or path.parent.name)
        if path.parent.name.startswith("_") or slug == "my-style":
            continue
        rows.append(
            {
                "slug": slug,
                "en": str(data.get("en") or slug),
                "cn": str(data.get("cn") or ""),
                "category_en": str(data.get("category_en") or ""),
                "category_cn": str(data.get("category_cn") or ""),
                "uses": [str(item) for item in (data.get("uses") or [])[:4]],
                "folder": path.parent.name,
            }
        )
    payload = {
        "about": "千幕本地风格目录：只保留 Lemo-Opuscar 风格的名称、分类和用途元数据，用于风格选择；不复制其风格文档（CC BY-NC 4.0）与演示素材。渲染由千幕自写代码完成。",
        "source": "https://github.com/lemomo-ai/lemo-opuscar",
        "license_note": "代码 MIT；风格文档 CC BY-NC 4.0（未复制）；演示素材未带入",
        "count": len(rows),
        "styles": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "catalog.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    license_src = SRC / "LICENSE"
    if license_src.is_file():
        shutil.copyfile(license_src, OUT / "LICENSE")
    print(f"已写入 {OUT / 'catalog.json'}（{len(rows)} 种风格）")


if __name__ == "__main__":
    main()
