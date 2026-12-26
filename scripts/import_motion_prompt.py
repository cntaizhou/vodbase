"""从 vendor/motion-prompt 重新生成本地术语副本 references/motion-prompt/terms.json。

用法：python scripts/import_motion_prompt.py
需要先克隆 https://github.com/showheyohtaki/motion-prompt 到 vendor/motion-prompt（MIT）。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "vendor" / "motion-prompt"
OUT = ROOT / "references" / "motion-prompt"


def main() -> None:
    catalog = json.loads((SRC / "api" / "v1" / "catalog.json").read_text(encoding="utf-8"))
    rows = []
    for el in catalog.get("elements") or []:
        def pick(field: str) -> dict[str, str]:
            value = el.get(field) or {}
            return {
                "zh": str(value.get("zh-Hans") or value.get("zh-Hant") or ""),
                "en": str(value.get("en") or ""),
            }

        rows.append(
            {
                "id": el.get("id"),
                "pack": el.get("pack"),
                "category": el.get("category"),
                "slug": el.get("slug"),
                "name": pick("name"),
                "meaning": pick("meaning"),
                "ask": pick("ask"),
                "use": pick("use"),
                "summary": pick("summary"),
                "tags": [str(tag) for tag in (el.get("tags") or [])],
            }
        )
    payload = {
        "about": "千幕本地术语副本：摘自 https://github.com/showheyohtaki/motion-prompt （MIT）。只取术语名称、含义、用法和示例提示，不带任何演示素材。",
        "source": "https://github.com/showheyohtaki/motion-prompt",
        "license": "MIT",
        "version": catalog.get("version"),
        "count": len(rows),
        "packs": [
            {
                "pack": pack.get("pack"),
                "order": pack.get("order"),
                "title": (pack.get("title") or {}).get("zh-Hans") or (pack.get("title") or {}).get("en"),
            }
            for pack in catalog.get("packs") or []
        ],
        "terms": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "terms.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    license_src = SRC / "LICENSE"
    if license_src.is_file():
        shutil.copyfile(license_src, OUT / "LICENSE")
    print(f"已写入 {OUT / 'terms.json'}（{len(rows)} 条术语）")


if __name__ == "__main__":
    main()
