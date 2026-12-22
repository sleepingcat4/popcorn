# PopCorn

**[pop-corn.sleeping-ai.com](https://pop-corn.sleeping-ai.com/)** · An open-source image and video search engine by [Sleeping AI](https://www.sleeping-ai.com/).

PopCorn indexes **200,000 images and 100,000 videos** from the public [Threads-200K dataset](https://huggingface.co/datasets/teamsleeping/Threads-200K). Search captions, creators and source categories, filter images/videos, and open media in a detail viewer. The design uses Sleeping AI's system-font stack, light canvas, blue/coral/gold gradients and restrained cards. Vanilla HTML/CSS/JavaScript frontend; FastAPI backend.

## Search structure

A real, memory-mapped **MARISA RecordTrie** stores the compact vocabulary and posting-list offsets. Posting records are packed `<IH` document IDs/term counts in a memory-mapped binary file. A read-only SQLite catalog holds only metadata and searchable text; it does not contain media bytes.

Search uses Unicode-normalized tokens, exact matching for earlier words, and bounded predictive/prefix matching for the final word. BM25 ranks matches, with literal creator/category boosts. Media-type-prefixed posting keys allow image/video filtering without scanning the wrong media type. Facets, sorting and pagination operate on indexed metadata.

This is **metadata search**, not visual or semantic image understanding. Empty captions cannot support visual-content queries unless relevant creator/category metadata exists. Source categories are incomplete, sometimes broad, and not independently verified. Query expansion, postings and result pools are capped for predictable resource use. Responses marked `limited` represent a bounded top-match subset, not exhaustive counts. Search results are not a quality, identity, age or demographic assessment.

## Media delivery and browser visibility

The browser requests opaque, same-origin `/media/<id>` routes. The backend maps those IDs to immutable HF dataset paths and streams public HF/CDN bytes in bounded chunks. No media file is downloaded to disk, cached on the origin, transcoded or copied into this repository. Only metadata and index files are stored on the server. Images are lazy-loaded; videos fetch bytes on opening/playback and use bounded byte-range responses for seeking. Video cards use text placeholders because the collection does not provide a complete HF-hosted thumbnail set.

The proxy strips upstream redirects, cookies and provider headers, so normal frontend JSON/media requests do not expose HF URLs or credentials. **It cannot hide the browser's own requests, prevent saving visible media, or conceal the implementation of an open-source project.** The server handles media bandwidth in transit; same-origin proxying does not provide direct-to-browser HF bandwidth offload. Creator attribution remains visible, but original-post links and source URLs are not exposed in the public API or viewer.

The fixed catalog/path map and upstream-host allowlist prevent arbitrary URL proxying. This dataset is publicly listed but manually gated by HF. Production uses a separate root-managed, unprivileged Unix-socket resolver with a systemd-managed credential to obtain CDN redirects. The public web process receives only short-lived CDN URLs and never receives the HF token. The resolver accepts only opaque IDs from the fixed catalog and cannot proxy arbitrary HF endpoints. Credential files and sockets are not exposed through the website or GitHub. For a fully ungated dataset, the web process can also resolve public media anonymously without the sidecar. Nginx disables proxy disk buffering, applies connection/request limits, and caps per-request bandwidth. App-level concurrency, response-size and range limits bound resource use. CSP restricts browser resources to the same origin. No browser analytics or external frontend assets are used.

## Viewing experience and logo

Media stays in PopCorn's viewer: no Threads navigation links, download buttons or original asset paths are exposed. Video controls request `nodownload`/no remote playback; picture-in-picture and native image dragging are disabled where supported. Media context menus are suppressed, previews carry a subtle display watermark, and responses request private/no-store caching and inline display. These are **casual-saving deterrents, not DRM**. A browser necessarily receives viewable bytes; users can still inspect requests, save content with other tools or take screenshots. Do not rely on these controls to enforce access rights or prevent redistribution.

The logo uses self-hosted **Three.js 0.188.0**, smooth marching-cubes kernel surfaces, a toasted cavity, procedural grain/bump maps, physical materials, studio lighting and soft shadows. It renders once and on interaction/resize, pauses offscreen/background, and respects reduced-motion preferences. An illustrated fallback remains when WebGL is unavailable. Dependencies and their MIT license are under `web/vendor/`; no external model, image or JavaScript CDN is needed.

## Run locally

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
HF_HUB_DISABLE_XET=1 .venv/bin/python scripts/build_index.py --output data/index
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18920
```

Open `http://127.0.0.1:18920`. Only public metadata is fetched during indexing. The build pins the dataset revision in `manifest.json`; media resolves against that same revision. Use a new output directory to rebuild: the builder does not overwrite existing catalog databases. The first release indexes all 36 metadata manifests at dataset revision `03c352d430e406f195999c76e4875b244f27ac81`.

Default index files:

```text
data/index/catalog.sqlite3
data/index/terms.marisa
data/index/postings.bin
data/index/manifest.json
```

Override `POPCORN_INDEX_DIR` to use another built index. Index/data/cache/venv files are excluded from Git. Source metadata may contain personal information or material unsuitable for a particular audience; this release has not undergone comprehensive content or rights review. Source availability does not establish reuse permission.

## Deployments

Every push to **`main`** runs tests and deploys the current production commit through GitHub Actions. Older superseded workflow runs do not deploy over newer commits. Repository secrets: `POPCORN_DEPLOY_KEY`, `POPCORN_KNOWN_HOSTS`, and `POPCORN_DEPLOY_HOST`.

The deployment key belongs to a dedicated account with a forced command, no SSH forwarding/PTY, and permission to restart only `popcorn.service`. The script accepts only the current public `main` commit. It creates a release environment, tests it, switches an atomic symlink, restarts the isolated app and checks health. A failed health check restores the prior release where available. Application updates do not rebuild or overwrite the shared index. Releases and source/index databases are retained.

The runtime runs as an unprivileged user on loopback `127.0.0.1:18920`, behind Nginx and HTTPS. It has a read-only filesystem view, no access to home directories, bounded CPU/RAM, and no access to scraper credentials. Existing Sleeping AI sites and scraper services are separate.

## Tests

```sh
.venv/bin/python -m pytest tests -q
node --check web/app.js
node --test tests/logo.test.mjs
```

Tests cover literal/prefix search, creator/category/type filtering, pagination, SQL/URL validation, opaque public results, streaming headers, bounded video ranges, HEAD responses and blocked redirects.

The root-managed resolver and host setup templates under `deploy/` are infrastructure: changing those files requires applying them administratively. Normal application, frontend and dependency changes deploy automatically from `main`.

## License and attribution

The **code** is MIT licensed; see [LICENSE](LICENSE). That license does not apply to third-party media or metadata. Images/videos remain subject to their creators' and other rights holders' applicable rights and source terms. This project is not affiliated with Threads, Meta or Hugging Face.

For corrections or removal requests: **research@sleeping-ai.com**, including the original post URL or PopCorn result ID. Removed/unavailable source assets may display an unavailable state until the catalog is refreshed.

Public result records omit usernames and original post URLs. This reduces direct attribution in the interface; it does not anonymize captions or media, which may contain identifying information. Original metadata remains intact in the source catalog.
