<p align="center">
  <img src="web/popcorn-kernel.png" width="88" alt="PopCorn logo">
</p>

<h1 align="center">PopCorn</h1>

<p align="center">Find your next moment.</p>

<p align="center">
  <a href="https://pop-corn.sleeping-ai.com/">Explore PopCorn</a> ·
  <a href="https://www.sleeping-ai.com/">Sleeping AI</a> ·
  <a href="LICENSE">MIT code</a>
</p>

An open-source image and video search engine by **Sleeping AI**. Discover moments
from Threads and Yappy through captions, topics and a simple, mobile-friendly viewer.

## Explore

- Search captions and topics with MARISA-Trie and SQLite.
- Browse images and videos by collection, category or popularity.
- Try experimental quality sorting and the **Exciting** category.
- Discover new Yappy uploads as the collection's index grows.

The interface follows Sleeping AI's light canvas, system fonts and blue, red and
gold gradients. Media streams through the site from Hugging Face.

## Models

| Model | Purpose | Parameters |
| --- | --- | ---: |
| [PopCorn Quality](https://huggingface.co/teamsleeping/PopCorn) | Spatial quality estimates with BRISQUE | 929,893 |
| [PopCorn Excitement](https://huggingface.co/teamsleeping/PopCorn-Excitement) | Apparent visual energy and drama | 98,177 |

Scores are experimental. Video estimates use sampled frames rather than motion
analysis. The site shows how much of the collection has been scored.

## Run locally

```sh
git clone https://github.com/sleepingcat4/popcorn.git
cd popcorn
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_index.py --output data/index
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18920
```

Open **http://127.0.0.1:18920**. Dataset access may require Hugging Face approval
and `.venv/bin/hf auth login`. Gated media streaming, the growing Yappy index and
optional model workers need the additional setup in the [technical guide](docs/technical-guide.md).

## Built with

FastAPI · MARISA-Trie · SQLite · Vanilla JavaScript · ONNX Runtime

Pushes to `main` test and deploy the website through GitHub Actions. See the
[technical guide](docs/technical-guide.md) for indexing, deployment and model details.

## Data & credits

Collections: [Threads-200K](https://huggingface.co/datasets/teamsleeping/Threads-200K)
and [Yappy-100K](https://huggingface.co/datasets/teamsleeping/Yappy-100K).

Code is [MIT licensed](LICENSE). Media, metadata and model artifacts have their
own rights and terms. Viewing controls do not prevent saving or screenshots.

For corrections or removals: **research@sleeping-ai.com**.

Kwai videos join Threads and Yappy in search, with an hourly refresh of verified
HF metadata. Media streams through the existing same-origin viewer; the web
server stores search indexes, not a local video collection.

Pinterest images are searchable alongside Threads, Yappy and Kwai. Its hourly
metadata-only refresh verifies uploaded image sizes and hashes at a pinned HF
commit. Pinterest captions and discovery topics are indexed; media stays on HF
and renders through PopCorn’s same-origin viewer.
