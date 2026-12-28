# Cosmic Daily

Cosmic Daily generates a daily NASA APOD entry for the site's `_apod/` collection (published under `/sky/`) while respecting the project’s conventions and safety checks.

## Local setup

```bash
cd tools/cosmic-daily
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -U pip
python -m pip install -e .[dev]
```

Create a local `.env` file from `.env.example` and set `NASA_API_KEY`.

For the GitHub Actions publishing flow, add the same value as a repository secret named
`NASA_API_KEY_OFFICIAL` (the name the `Cosmic Daily` workflow reads) in the repository settings.

## Commands

```bash
python -m cosmic_daily preview
python -m cosmic_daily generate
python -m cosmic_daily check
```

The default mode is `preview`.

## Notes

- `preview` generates and validates only in a temporary directory and never touches tracked files.
  Missing or blank rights metadata is reported as manual review and still exits 0.
  Preview-only runs do not open failure issues.
- `generate` writes `_apod/YYYY-MM-DD-slug.md` and the corresponding WebP image for an
  explicitly allowed image or for a validated manual-review candidate.
  The entry stays factual: title, date, credit, NASA's explanation and the source link. An optional
  `note:` field can be added by hand to the front matter; the generator never writes it. Missing or
  blank rights metadata is preserved as `Rights metadata unavailable`, never rewritten as NASA.
- Old entries were migrated from `_posts/`; their former `/blog/...` URLs redirect through
  `redirect_from`. Duplicate detection still scans both folders.
- `check` validates front matter and image references for a generated article.
- Video entries (owner's choice, 2026-10-16): when the APOD is a video file from the APOD media
  library (an MP4 on `assets.science.nasa.gov`), the video is downloaded to a temporary folder,
  one frame from its middle becomes the entry's WebP picture (`cosmic_daily/video_frame.py`,
  ffmpeg from the `imageio-ffmpeg` wheel), and the entry gets `media_type: video` and
  `video_url` (NASA's page). On the site the picture carries a "▶ Video" badge and opens the
  video on NASA's page in a new tab; the video itself is never copied or embedded. The credit
  follows the image rule.
- YouTube videos (owner's choice, 2026-10-18): when the NASA page embeds a YouTube player
  (`www.youtube.com/embed/<id>`), the video's YouTube thumbnail becomes the picture
  (`i.ytimg.com/vi/<id>/maxresdefault.jpg`, then `sddefault.jpg`, then `hqdefault.jpg`). The
  entry is otherwise a normal video entry: "▶ Video" badge, link to NASA's page, credit rule
  unchanged. Nothing from YouTube is embedded on the site. A video in another embedded player
  (Vimeo) is still skipped with `Skipped: …` and exit 0.
- APOD moved to `science.nasa.gov` in autumn 2026, and `api.nasa.gov` now answers some days with
  placeholder data (title `NASA Science`, the NASA logo as image). When that happens the entry is
  read from `https://science.nasa.gov/apod/?date=YYMMDD` instead: title, explanation (without the
  footer: it ends at the first bold label placed after a line break, such as "Tomorrow's picture:",
  "Jigsaw Challenge:" or "APOD Submissions Gallery:"), credit line and image or video from the APOD media library. The
  hero is a photo, an "original / annotated" image rollover (only the original is used, as on
  13 October 2026), or a video. The credit is
  passed to the rights policy unchanged. If the page is for another date or its title, image or credit cannot be found, the
  day is skipped with `Skipped: APOD entry unavailable (...)` and exit 0.
- Every request to NASA (API, entry page, image, video) goes through `cosmic_daily/http.py`: up to
  three attempts, 5 then 15 seconds apart, on network errors and HTTP 502/503/504. HTTP 429 (the
  api.data.gov hourly quota) and 500 fail at once: a short retry cannot fix them. Error messages
  never include the request URL, and the API key travels in the `X-Api-Key` header, never in the URL.
- When api.nasa.gov stays down after its attempts, the entry is read from the science.nasa.gov page
  directly (as on placeholder days). When the page itself cannot be fetched, the run fails and opens
  an issue: only a page that answered but cannot be trusted (wrong date, missing title, media or
  credit) is a silent skip.
- The image is fetched from `hdurl` first, then from `url` when the HD file answers 403/404 or
  cannot fit the size budget; the command fails only when every candidate fails.
- PRs and merges made with the default `GITHUB_TOKEN` fire no workflow, so the job dispatches
  `ci.yml` on the generated PR branch and waits for it (a red CI stops the run before any merge),
  then dispatches `pages.yml` on `main` after an auto-merge so the entry is actually deployed.
  GitHub still creates an empty `pull_request` CI run for the bot's PR that never starts a job and
  turns red once the branch is deleted; the job cancels and deletes it (cosmetic, never blocking).
- The repository workflow dispatch action supports `publish=false` for preview-only runs and `publish=true` to generate a branch and PR.
- Rights policy (owner's choice, 2026-10-11): every credited still image is republished and
  auto-merged with its credit, third-party credits included (photographers, ESA, NOIRLab, NSF...),
  as on apod.nasa.gov itself. Third-party images stay their owners' property; the site credits
  them and removes one on request. Only a missing or blank credit (written as
  `Rights metadata unavailable`) is held for manual review:
  validated manual-review candidates remain open in a PR and are never auto-merged.
  Invalid images or content still fail and open an issue titled
  `Cosmic Daily: echec le YYYY-MM-DD`; a re-run of the same day comments on the existing open
  issue instead of creating another one.
