"""Downloads the CLIP models used to check what images show.

Run once from the backend folder:

    python -m evaluation.download_clip              (both models, about 580 MB)
    python -m evaluation.download_clip --fast-only  (only the fast one, about 150 MB)

The files go to backend/ai_models/, which is not committed to git. They
are the 8-bit (quantized) ONNX exports of OpenAI's CLIP ViT-B/32 (fast)
and ViT-L/14 (accurate), published at huggingface.co/Xenova. Without the
accurate model, the fast one checks every image.
"""

import sys
import urllib.request

from app.services.ai_validation.image_subject import ACCURATE, FAST, MODEL_FILES, MODELS_DIR, vocabulary_vectors

SOURCE = "https://huggingface.co/Xenova/{folder}/resolve/main/{path}"
REMOTE_PATHS = {
    "vision_model_quantized.onnx": "onnx/vision_model_quantized.onnx",
    "text_model_quantized.onnx": "onnx/text_model_quantized.onnx",
    "tokenizer.json": "tokenizer.json",
}


def download(folder: str):
    target_dir = MODELS_DIR / folder
    target_dir.mkdir(parents=True, exist_ok=True)

    for name in MODEL_FILES:
        target = target_dir / name
        if target.is_file() and target.stat().st_size > 0:
            print(f"{folder}/{name}: already downloaded")
            continue

        print(f"{folder}/{name}: downloading…", flush=True)
        partial = target.with_suffix(target.suffix + ".part")
        urllib.request.urlretrieve(SOURCE.format(folder=folder, path=REMOTE_PATHS[name]), partial)
        partial.replace(target)
        print(f"{folder}/{name}: {target.stat().st_size / 1e6:.0f} MB")


def main():
    folders = [FAST.folder] if "--fast-only" in sys.argv else [FAST.folder, ACCURATE.folder]
    for folder in folders:
        download(folder)
        # Prepared now, so the first real check does not wait for it.
        print(f"{folder}: preparing the everyday-things vocabulary…", flush=True)
        vocabulary_vectors(folder)
    print(f"CLIP models ready in {MODELS_DIR}")


if __name__ == "__main__":
    sys.exit(main())
