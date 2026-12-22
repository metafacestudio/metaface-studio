# MetaFace Studio website

Static site for GitHub Pages: `index.html` and `assets/`. No build step.

- `assets/head.bin`, `head.json`: the hero particle cloud. Made from Google GNM's average head model
  (Apache 2.0, see `assets/GNM-LICENSE.txt`) by `tools/make_points.py`. No Epic content.
- `assets/fonts/`: Geist (SIL Open Font License, see `assets/fonts/OFL.txt`).

Preview locally: `python -m http.server 8420 --directory website`, then open http://127.0.0.1:8420.
- `assets/portrait.webp`, `landmarks.json`, `head-turn.webp`, `head-poster.webp`: the demo portrait (used with the
  owner's permission), the 478 face markers MetaFace found on it, and a Blender turntable of the app's real
  result for that photo (`tools/render_turntable.py`).

## Releasing a new version
After uploading a new installer to Gumroad, change `version` (and `notes`, one sentence) in `version.json` and
publish the site. Installed apps show the notice within a day. The address is sealed into the app
(`update_url` in `backend/metahead/license_config.json`), so keep the site at that address.
