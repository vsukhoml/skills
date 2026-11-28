# Installable Web Apps: Manifest & Install Button

Load this when adding a web app manifest or a custom install affordance. Installation is a progressive enhancement: the site must work fully without it.

## Manifest

- Link it from every page: `<link rel="manifest" href="/manifest.webmanifest">`.
- Serve it over HTTPS as `application/manifest+json`, without redirects and without requiring authentication.
- Include an explicit, stable `id` (decoupled from `start_url`, so the app identity survives a URL change), `name`, `short_name`, `start_url`, `display: "standalone"`, and `192×192` and `512×512` PNG icons.

webstatus.dev lists the web app manifest as limited availability (read 2026-11-28): Chromium, Firefox for Android, and Safari process it, but desktop Firefox does not install apps. Browsers that do not support it ignore the link.

## Install button

- Keep any custom install button `hidden` until the page has detected an install path, then reveal it:
  - `beforeinstallprompt` (Chromium only): store the event and call `prompt()` from the button's click handler.
  - `navigator.install` (Web Install API): experimental; it was not confirmed against a primary source in the 2026-11-28 check, so feature-detect it (`'install' in navigator`) and confirm current status before relying on it.
- Never block core functionality behind installation, and never show an install prompt on page load.
