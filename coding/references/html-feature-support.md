# HTML Feature Support Status

Load this when the project's browser support target is strict, or before relying on a feature that `references/html.md` tags *(newly)* or *(limited)*.

Status was read from the webstatus.dev API on **2026-11-28**. Re-check a feature before a decision depends on it:

```sh
curl -s https://api.webstatus.dev/v1/features/<feature-id>   # e.g. dialog-closedby, hidden-until-found, popover
```

The project's support target always wins over this table.

| Tier | Meaning | Rule |
| --- | --- | --- |
| Widely | Baseline Widely available | Use freely. |
| Newly | Baseline Newly available (all major engines, recent versions only) | Check against the project target; confirm the page still works where the feature is missing. |
| Limited | Missing from at least one major engine | Progressive enhancement only: feature-detect or rely on a fallback that keeps content and operability intact. |

| Feature | Tier | Detail (first supporting versions) | Without it |
| --- | --- | --- | --- |
| `<dialog>`, `inert`, `<search>`, `enterkeyhint`, Declarative Shadow DOM, form-associated custom elements (`ElementInternals`) | Widely | `<search>` Widely since 2026-04-13; Declarative Shadow DOM since 2026-08-20 | |
| `[popover]` / `popovertarget` | Newly (2025-01-27) | Chrome 116, Firefox 125, Safari 17 (iOS 18.3) | Content stays in flow; hide it with a class and toggle in script if the target is older |
| `<details name>` | Newly (2024-09-03) | Chrome 120, Firefox 130, Safari 17.2 | Panels open independently |
| `fetchpriority` | Newly (2024-10-29) | Chrome 103, Firefox 132, Safari 17.2 | Default priority |
| `autocorrect` attribute | Newly (2026-09-11) | Chrome 153, Firefox 136, Safari 14.1 | Platform default autocorrection |
| `closedby` on `<dialog>` | Limited | Chrome 134, Firefox 141; no Safari | Only `Esc` and the close button dismiss |
| `hidden="until-found"` | Limited | Chrome 102, Firefox 148; no Safari | Behaves as `hidden`: content is not found by Find-in-Page |
| `loading="lazy"` on `<video>` / `<audio>` | Limited | Chromium 150 only | `preload` governs loading |
| Sanitizer API (`setHTML`) | Limited | Chrome 146, Firefox 148; no Safari | Use `textContent`, DOM construction, or a vetted sanitizer |
| Web app manifest / install | Limited | See `references/html-installable-web-apps.md` | Not installable |
| WebMCP form attributes | Limited (origin trial) | See `references/html-webmcp-declarative-forms.md` | Ordinary form |

Not checked individually: `loading="lazy"` and `decoding="async"` on `<img>`, `<picture>` format negotiation, `inputmode`, and `autocomplete` tokens are long established and were treated as Widely available.
