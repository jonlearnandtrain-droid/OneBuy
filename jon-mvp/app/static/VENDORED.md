# Third-party files served by OneBuy

These used to load from public CDNs. They're now served by the app itself, so
OneBuy still works if a CDN is down or blocked, and nobody can change them
without it showing up in git (NCSC secure design principles 1.3 and 3.4).

| File | What | Version | Downloaded from (2 Dec 2026) | SHA-256 |
|---|---|---|---|---|
| `vendor/tailwind-3.4.5.js` | Tailwind CSS (Play CDN build) | 3.4.5 | https://cdn.tailwindcss.com/3.4.5 | `6cdb72b843779c37d7b3c45d22ece8989cfad2b929dbe590bcffd84c634de9b0` |
| `vendor/htmx-1.9.12.min.js` | htmx | 1.9.12 | https://unpkg.com/htmx.org@1.9.12/dist/htmx.min.js | `449317ade7881e949510db614991e195c3a099c4c791c24dacec55f9f4a2a452` |
| `fonts/inter-latin-wght-normal.woff2` | Inter font (variable, Latin), SIL Open Font Licence | 5.0.18 (fontsource) | https://cdn.jsdelivr.net/npm/@fontsource-variable/inter@5.0.18/files/inter-latin-wght-normal.woff2 | `88df0b5a7bc397dbc13a26bb8b3742cc62cd1c9b0dded57da7832416d6f52f42` |

**Checked:** the htmx file matches the integrity hash htmx publishes for 1.9.12
(`sha384-ujb1lZYygJmzgSwoxRggbCHcjc0rB2XoQrxeTUQyRjrOnlCoYta87iKBWq3EsdM2`).

**Check them again:** `shasum -a 256 app/static/vendor/* app/static/fonts/*`

**Before real use:** the Tailwind Play CDN build turns class names into styles
in the browser and isn't meant for production. Build a CSS file with the
Tailwind command-line tool instead.
