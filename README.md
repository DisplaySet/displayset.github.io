# DisplayPreset website

This repository contains the static marketing, support, privacy, terms, and user-guide pages for DisplayPreset.

The current App Store MVP is focused on saving and restoring display profiles on macOS. The website documents the product and links to the Mac App Store; it does not process payments or provide a remote authorization service.

## Pages

- `index.html` / `zh-hans.html` — English and Simplified Chinese product pages for DisplayPreset
- `displaypilot.html` / `zh-hans-displaypilot.html` — English and Simplified Chinese product pages for DisplayPilot
- `guide.html` / `zh-hans-guide.html` — user guides
- `privacy.html` — privacy policy
- `terms.html` / `zh-hans-terms.html` — terms of use
- `support.html` / `zh-hans-support.html` — support, troubleshooting, and DisplayPilot authorization FAQ

The site is published as a GitHub Pages static site at https://displayset.github.io/.

## Build and preview

Run `python3 scripts/build_site.py` to update the static files in the repository root.
The build renders the bilingual app directory from `site_data/site.json`, adds the
site favicon link to each page, and validates SEO metadata, language alternates,
sitemap URLs, app links, local icons, screenshot attributes, and the existing
HDDevTeam cross-promotion. Run `python3 scripts/build_site.py --check` to validate
without writing. GitHub Pages publishes the root of `main` directly; this build does
not use a separate deployment workflow or output directory.

For development only, preview the root on loopback:
`python3 -m http.server 18768 --bind 127.0.0.1 --directory .`.
Open `http://127.0.0.1:18768/` in Playwright. Use browser viewport or device emulation
for responsive checks. Bind only to `127.0.0.1` or `::1`; never expose the preview on
a LAN interface, wildcard address, tunnel, or port forward. Stop the local server
after testing.

The current Lite screenshot assets in `assets/screenshots/display-profiles.png` and
`assets/screenshots/display-profiles-zh.png` show the display-profile-only MVP. The
legacy window-layout images are retained as historical assets and are not linked
from the Lite product pages.
