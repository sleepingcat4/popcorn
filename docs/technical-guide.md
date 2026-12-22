# PopCorn · Technical guide

Commands in this guide run from the repository root.

**[pop-corn.sleeping-ai.com](https://pop-corn.sleeping-ai.com/)** · An open-source image and video search engine by [Sleeping AI](https://www.sleeping-ai.com/).

PopCorn combines **200,000 images and 100,000 videos** from [Threads-200K](https://huggingface.co/datasets/teamsleeping/Threads-200K) with verified uploaded videos from the **ongoing [Yappy-100K collection](https://huggingface.co/datasets/teamsleeping/Yappy-100K)**. The page shows the current Yappy count and its 100,000-video target, and offers All collections / Threads / Yappy filters. Search captions, creators and source categories, filter images/videos, and open media in a detail viewer. The design uses Sleeping AI's system-font stack, light canvas, blue/red/gold background gradients and ocean-blue controls and restrained cards. Vanilla HTML/CSS/JavaScript frontend; FastAPI backend.

## Search structure

A real, memory-mapped **MARISA RecordTrie** stores the compact vocabulary and posting-list offsets. Posting records are packed `<IH` document IDs/term counts in a memory-mapped binary file. A read-only SQLite catalog holds only metadata and searchable text; it does not contain media bytes.

Search uses Unicode-normalized tokens, exact matching for earlier words, and bounded predictive/prefix matching for the final word. BM25 ranks matches, with literal creator/category boosts. Media-type-prefixed posting keys allow image/video filtering without scanning the wrong media type. Facets, sorting and pagination operate on indexed metadata.

This is **metadata search**, not visual or semantic image understanding. Empty captions cannot support visual-content queries unless relevant creator/category metadata exists. Source categories are incomplete, sometimes broad, and not independently verified. Query expansion, postings and result pools are capped for predictable resource use. Responses marked `limited` represent a bounded top-match subset, not exhaustive counts. Search results are not a quality, identity, age or demographic assessment.

## Media delivery and browser visibility

The browser requests opaque, same-origin `/media/<id>` routes. The backend maps those IDs to immutable HF dataset paths and streams public HF/CDN bytes in bounded chunks. No media file is downloaded to disk, cached on the origin, transcoded or copied into this repository. Only metadata and index files are stored on the server. Images are lazy-loaded; videos fetch bytes on opening/playback and use bounded byte-range responses for seeking. Video cards use text placeholders because the collection does not provide a complete HF-hosted thumbnail set.

The proxy strips upstream redirects, cookies and provider headers, so normal frontend JSON/media requests do not expose HF URLs or credentials. **It cannot hide the browser's own requests, prevent saving visible media, or conceal the implementation of an open-source project.** The server handles media bandwidth in transit; same-origin proxying does not provide direct-to-browser HF bandwidth offload. Public results omit usernames and original-post links; captions and media may still identify creators.

The fixed catalog/path map and upstream-host allowlist prevent arbitrary URL proxying. This dataset is publicly listed but manually gated by HF. Production uses a separate root-managed, unprivileged Unix-socket resolver with a systemd-managed credential to obtain CDN redirects. The public web process receives only short-lived CDN URLs and never receives the HF token. The resolver accepts only opaque IDs from the fixed catalog and cannot proxy arbitrary HF endpoints. Credential files and sockets are not exposed through the website or GitHub. For a fully ungated dataset, the web process can also resolve public media anonymously without the sidecar. Nginx disables proxy disk buffering, applies connection/request limits, and caps per-request bandwidth. App-level concurrency, response-size and range limits bound resource use. CSP restricts browser resources to the same origin. No browser analytics or external frontend assets are used.

## Viewing experience and logo

Media stays in PopCorn's viewer: no Threads navigation links, download buttons or original asset paths are exposed. Video controls request `nodownload`/no remote playback; picture-in-picture and native image dragging are disabled where supported. Media context menus are suppressed, previews carry a subtle display watermark, and responses request private/no-store caching and inline display. These are **casual-saving deterrents, not DRM**. A browser necessarily receives viewable bytes; users can still inspect requests, save content with other tools or take screenshots. Do not rely on these controls to enforce access rights or prevent redistribution.

The logo is a transparent, tightly cropped version of the supplied photographic popcorn kernel, served locally as a PNG. The prior Three.js prototype remains in the source but is not loaded by the page.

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

The **code** is MIT licensed; see [LICENSE](../LICENSE). That license does not apply to third-party media or metadata. Images/videos remain subject to their creators' and other rights holders' applicable rights and source terms. This project is not affiliated with Threads, Meta or Hugging Face.

For corrections or removal requests: **research@sleeping-ai.com**, including the original post URL or PopCorn result ID. Removed/unavailable source assets may display an unavailable state until the catalog is refreshed.

Public result records omit usernames and original post URLs. This reduces direct attribution in the interface; it does not anonymize captions or media, which may contain identifying information. Original metadata remains intact in the source catalog.


## Growing Yappy collection

The completed Threads MARISA/postings/catalog files remain immutable. A separate SQLite FTS5 Yappy database is updated incrementally; it does not rebuild or replace the Threads index. Text search uses Unicode literal words and final-token prefix matching. All-collection relevance interleaves source-local ranks; recent/most-liked sorting compares the stored timestamps/counts. Empty-query browsing merges both catalogs. Yappy autocomplete uses its FTS vocabulary alongside the Threads MARISA vocabulary. Source categories are not inferred from video appearance; Yappy currently uses `general` when no normalized source category exists.

The root-managed `deploy/yappy_indexer.py`:

- Reads only HF metadata directories at the repository root and under known `workers/NAME/` prefixes; it does not read comment shards, backups or recovered raw state, and never contacts the Yappy website.
- Pins the current dataset commit for each pass. Checks downloaded metadata against its Git blob/LFS digest, then checks every referenced uploaded MP4's existence, byte count and HF LFS SHA-256 against its metadata before committing the shard.
- Commits each verified shard atomically. Missing/mismatched videos cause that shard to be deferred for a future pass. Already indexed immutable shards must retain their blob identity; unexpected replacement stops the refresh while retaining the existing index.
- Deduplicates by Yappy source ID and exact video SHA-256. It does not claim perceptual deduplication or content deduplication across Threads and Yappy.
- Stores only normalized caption, dimensions, duration, date, reported likes, internal ID/path/checksum/revision. Creator names, source URLs and comments are not added to the public API. Existing source text or the video itself may still identify creators.
- Keeps one persistent incremental database; no original database is deleted. It stops before the host's free storage drops below 2 GiB.

`popcorn-yappy-refresh.timer` runs about **hourly**. Its isolated `popcorn-indexer` service has a 384 MiB memory cap, 20% CPU quota, low I/O/CPU priority, and writes only its Yappy data/cache directory. The HF credential is delivered using systemd `LoadCredential`. The indexer script and its dedicated Python environment are root-owned and isolated from GitHub-controlled web releases. The public web process cannot read the credential. Initial metadata backfill is built locally and transferred; the host never stores downloaded videos.

The resolver now accepts opaque IDs from exactly two fixed catalogs/repos: Threads and Yappy. Each Yappy video is streamed from the immutable HF revision verified when its shard was ingested. Newly committed rows become searchable without restarting the website. The page refreshes its progress summary every five minutes and marks delayed refreshes; already displayed result cards remain until the next search/reload.

Local bootstrap (uses an existing authorized HF login):

```bash
.venv/bin/python deploy/yappy_indexer.py --root data/yappy --workers 2
POPCORN_YAPPY_DB=data/yappy/catalog.sqlite3 .venv/bin/uvicorn app.main:app
```

Production requires an administrative apply of the reviewed root-managed indexer, isolated environment, service/timer and updated resolver templates. Ordinary UI/API code still deploys automatically on `main` pushes. Refreshing a growing dataset makes HF read requests only; it creates no HF commits or uploads and does not change collector scheduling.


## Crawlable pages

The homepage now includes real result cards in its initial HTML, with regular `<a href>` links to stable `/view/OPAQUE_ID` pages. `/browse/images`, `/browse/videos`, `/browse/threads`, `/browse/yappy` and source-topic pages work without JavaScript and have linked, self-canonical pagination. Media pages render an actual image or prominent in-page video with a title and caption. They omit creator usernames, original-post links and upstream HF URLs.

`/robots.txt` allows the public site and advertises `/sitemap.xml`. The sitemap index splits all indexed item pages into shards of at most 10,000 URLs, plus collection/topic landing pages. New Yappy rows enter the sitemaps as the index grows. Arbitrary internal search/filter URLs use `noindex,follow`; API responses have a `noindex` header but remain fetchable for JavaScript rendering. Unknown media and out-of-range pages return genuine 404s.

Canonical/Open Graph metadata and truthful WebSite, CollectionPage, ItemList and image-page structured data are included. Videos use ordinary crawlable watch pages; no unique video thumbnails are invented and no unsupported VideoObject rich-result claim is made. Humans and Googlebot receive the same HTML. Crawlability does not guarantee Google indexing or a particular search appearance; Search Console submission/URL Inspection can verify Google's eventual view.

The optional local BRISQUE/MobileNet quality-training pipeline and measured pilot results are documented in [quality/README.md](../quality/README.md). Source samples remain local. The trained model is released at [teamsleeping/PopCorn](https://huggingface.co/teamsleeping/PopCorn) and powers an optional experimental quality sort; default relevance ranking remains unchanged.


## Deployed experimental quality

The 929,893-parameter quality model and BRISQUE run in a separate CPU-only ONNX worker. The public web process loads no ML libraries. Model export is checked against PyTorch, including a real held-out image. The active checkpoint is `e8da70dd5389d1b17b81a9530ab73f1d1800fde5951885b15ed8fd3ccf3f7365`; its release, card and evaluation are at https://huggingface.co/teamsleeping/PopCorn.

Select **Quality · experimental** to order scored items by the model's predicted inverse BRISQUE score. Unscored items remain unrated and follow scored items; they are not assigned zero or labelled low quality. For a text query, quality sorting operates within a bounded 5,000-result lexical candidate pool. Existing source/type/category filters still apply. The UI displays corpus-wide scoring coverage and identifies video estimates as sampled spatial quality, not temporal quality or aesthetic appeal. No human-review ratings or AggregateRating structured data are invented.

`/api/search` queues only returned IDs, with a hard cap of 5,000 pending jobs. `/api/quality?ids=...` returns up to 60 statuses, and `/api/quality/ID` can queue a known catalog item. Item pages have an explicit scoring button; ordinary crawler requests do not start corpus-wide inference. Scores appear as the worker finishes, without restarting the website. The growing HF collections are not modified.

The `popcorn-quality` service uses one CPU inference thread, a 20% CPU quota, 512 MiB memory cap, low priority, and no HF token. It resolves only known IDs through the existing private resolver. Image/video downloads are capped at 16/64 MiB respectively. Videos use three sampled frames, with up to five native-resolution patches per frame. Temporary media copies are removed after scoring; persistent output is a separate website-only SQLite score/queue store. Oversized, unavailable or invalid items remain unscored. Failures are retried at most three times with a six-hour delay. No source databases are deleted.

Model artifacts and the isolated inference environment are installed administratively; normal UI/API code updates on GitHub `main` pushes. The long-running inference worker requires an administrative restart after worker-code changes. Model scores are experimental technical estimates trained from BRISQUE pseudo-labels, not established human quality or preference judgments. Default relevance ordering and the original source files are preserved.


## Visual excitement experiment

The optional [98,177-parameter visual excitement experiment](../excitement/README.md)
uses a separate site-only score store. Its full encoder is included in the parameter
budget. The `Exciting · experimental` topic stays hidden unless an installed model
passes the documented held-out gate and the sidecar enables it. Existing categories
and HF datasets are preserved. Coverage counts distinguish analyzed media from the
entire collection. Videos use sampled full frames, without temporal analysis.

Set `POPCORN_EXCITEMENT_DB` for the web process only after preparing annotations.
For the existing CPU quality worker, set `POPCORN_EXCITEMENT_MODEL` and
`POPCORN_EXCITEMENT_DB` together to score both outputs during the same bounded
download. Keep the 20% CPU / 512 MiB limits and grant write access only to the new
sidecar directory. No extra collection process or public training-image release is
needed. See the experiment's upstream non-commercial research terms.
