# Local Mac technical-quality training

This optional environment is separate from the website runtime. It reads the authorized HF collections and local catalogs, preserves their files, and writes samples, checkpoints, reports and a PopCorn-only score database locally. It makes no HF commits or uploads.

## Completed pilot

- Apple M4, 16 GB; PyTorch MPS acceleration.
- **929,893 total model parameters**, including the replacement five-output classifier. ImageNet initialization; the entire original MobileNetV3-Small classifier is removed.
- 384 images, 64 videos with two sampled frames each; 512 native 224px patches and six versions per patch, producing 3,072 examples.
- Source-group splits: 365 training / 39 validation / 44 test sources; 2,490 / 264 / 318 examples. All frames and variants of one exact source file remain together.
- Four epochs, approximately 46 seconds of training after approximately 508 seconds of sample preparation.
- Held-out BRISQUE agreement: **9.206 MAE points, 0.734 Spearman** across original and synthetic examples. Unaltered test patches alone: **10.661 MAE, 0.525 Spearman**, 53 examples.
- Constant training-mean baseline test MAE: 15.165 points.

These are **BRISQUE pseudo-label results, not human aesthetic/quality validation**. Auxiliary heads classify known synthetic blur/noise/compression/exposure alterations; they are not calibrated production defect detectors. Test compression F1 is only 0.486. Center-patch training and sampled-frame inference do not establish temporal video quality, freeze/stutter detection, or whole-image aesthetics. The model is deployed as an optional experimental quality sort on PopCorn; the default relevance sort is preserved.

Local artifacts are in `quality/runs/pilot-v1/`: `best.pt`, `report.json`, `MODEL_CARD.md`, held-out predictions, exact environment versions and example scores. They are intentionally ignored by Git; the checkpoint, CPU export and model card are published at https://huggingface.co/teamsleeping/PopCorn. Original source downloads and training patches are retained under `quality/data/pilot-v1/`.

## Reproduce

Run from the PopCorn repository in a normal Mac terminal with hardware access:

```bash
python3 -m venv quality/.venv
quality/.venv/bin/pip install -r quality/requirements.txt
quality/.venv/bin/python -m quality.setup_assets

# Uses your existing authorized HF login. Keep the original catalogs unchanged.
quality/.venv/bin/python -m quality.prepare --root quality/data/new-run --images 384 --videos 64

caffeinate -i nice -n 10 quality/.venv/bin/python -m quality.train \
  --data quality/data/new-run --run quality/runs/new-run --epochs 4 --batch 16 --device mps
```

Use a new data/run directory to preserve previous artifacts. Data preparation limits image/video object sizes, keeps an 8 GiB local disk reserve, and downloads a bounded sample. BRISQUE is computed on native-resolution patches rather than resized full images. The original source media remains intact. Asset downloads use TLS verification and pinned OpenCV checksums; pretrained initialization comes from the official TorchVision checkpoint.

## Score an image or video

```bash
quality/.venv/bin/python -m quality.score /path/to/image.jpg \
  --output quality/runs/pilot-v1/image-score.json

quality/.venv/bin/python -m quality.score /path/to/video.mp4 --kind video --frames 8 \
  --output quality/runs/pilot-v1/video-score.json

# Optional local website-side annotations; this never writes the source catalog.
quality/.venv/bin/python -m quality.score /path/to/image.jpg \
  --quality-db data/quality-scores.sqlite3 --media-id THE_POPCORN_OPAQUE_ID
```

Raw BRISQUE: lower is better. Learned score: higher predicts better agreement with inverse clipped BRISQUE. Multiple native patches are scored; video scores aggregate sampled spatial patches and explicitly report that temporal quality was not assessed. The optional sidecar contains scores keyed by PopCorn ID and checkpoint hash. The current example database contains one held-out image and one held-out video, not corpus-wide coverage.

BRISQUE can be unreliable on anime, screenshots, deliberate grain or blur, and other stylized content. Human-rated, domain-specific evaluation is still needed before using scores to suppress content or drive default rankings. No category classifier was trained in this quality run.

## Checks

```bash
quality/.venv/bin/python -m pytest quality/tests -q
```

The website's normal dependencies and CI tests do not require PyTorch/OpenCV. Upstream OpenCV BRISQUE assets and TorchVision pretrained weights retain their applicable rights; the repository code license does not relicense source media or model assets.


## CPU deployment

`python -m quality.export` creates `model.onnx` and a checked preprocessing/config manifest. `quality/runtime.py` uses ONNX Runtime, NumPy, Pillow and OpenCV, with no PyTorch dependency. `quality/worker.py` consumes a bounded website-side queue and writes scores to `app.quality_store`; deployment limits and experimental-score semantics are documented in the root README. Model export and actual-image inference were compared numerically with the saved PyTorch checkpoint.
