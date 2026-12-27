from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    audio = Path(sys.argv[1])
    from funasr import AutoModel

    device = "cpu"
    try:
        import torch

        if torch.cuda.is_available():
            device = "cuda"
    except Exception:
        device = "cpu"
    model = AutoModel(model="paraformer-zh", vad_model="fsmn-vad", punc_model="ct-punc", device=device)
    result = model.generate(input=str(audio), sentence_timestamp=True, batch_size_s=60)
    item = result[0] if result else {}
    sentences = []
    for row in item.get("sentence_info") or []:
        start = float(row.get("start") or 0) / 1000.0
        end = float(row.get("end") or 0) / 1000.0
        text = str(row.get("text") or row.get("sentence") or "").strip()
        if text:
            sentences.append({"start": start, "end": end, "text": text})
    if not sentences and item.get("timestamp"):
        stamps = item.get("timestamp") or []
        if stamps:
            sentences.append(
                {
                    "start": float(stamps[0][0]) / 1000.0,
                    "end": float(stamps[-1][1]) / 1000.0,
                    "text": str(item.get("text") or ""),
                }
            )
    print(json.dumps({"text": item.get("text") or "", "sentences": sentences, "device": device}, ensure_ascii=False))


if __name__ == "__main__":
    main()
