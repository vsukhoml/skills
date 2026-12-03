# Search Metadata: Canonicals, Indexing Directives, Link Previews & Structured Data

Load this when a page is meant to be found, indexed, or shared: public marketing, documentation, product, article, or listing pages. Skip it for authenticated app screens, which should be kept out of indexes instead (§2). Search engines and social platforms change which markup they act on; before promising a search appearance, check the consumer's current documentation. Checked for this file: under `script-src 'none'`, headless Chrome reports no violation for a JSON-LD block and blocks an inline script beside it. Not run: any search engine's or platform's validators.

## 1. Canonical URL

A canonical link names the one URL that should represent a set of duplicate or near-duplicate pages. It is a hint, not a directive, so every other signal must agree with it.

```html
<link rel="canonical" href="https://example.com/guides/setup">
```

- **One per page, in `<head>`, absolute `https:` URL**, in the raw HTML (not injected by script). A second canonical, or one in `<body>`, is ignored or makes both be ignored.
- **Self-referencing on the preferred URL.** Variants (tracking parameters, sort orders, trailing-slash or case differences, print views, `http`, alternate hosts) point to the preferred URL.
- **Pick one form and keep it everywhere:** scheme, host, trailing slash, and case are identical in the canonical, internal links, the sitemap, redirects, `hreflang`, and `og:url`.
- **The target must return `200`, be indexable, and hold substantially the same content.** Never point at a redirect, an error page, a `noindex` page, or a page blocked by `robots.txt`.
- **Paginated lists canonicalize to themselves,** not to page one; page two is not a duplicate of page one.
- **Filtered or faceted views** canonicalize to the unfiltered list unless the filtered page is a deliberate landing page with its own content.
- **Use a redirect, not a canonical, when the duplicate should not be visited at all.** For syndicated copies on another site, a cross-domain canonical to the original is the request to make.
- **Templates:** build the canonical from the route's known preferred path, never by echoing the request URL (which copies arbitrary query strings and hosts into the page; escape it as a URL attribute either way).

## 2. Indexing Directives

```html
<meta name="robots" content="noindex">            <!-- keep this page out of indexes -->
<meta name="robots" content="max-image-preview:large">  <!-- allow large image previews -->
```

- **`noindex` works only if the crawler can fetch the page.** Blocking the same URL in `robots.txt` hides the directive, and the URL can still be listed from links alone. Block crawling *or* set `noindex`, by intent: `robots.txt` to save crawl effort, `noindex` to keep a page out.
- **Do not combine `noindex` with a canonical to a different URL;** the signals conflict. Decide which the page is.
- **Non-HTML resources** (PDFs, images, feeds) take the `X-Robots-Tag` response header instead.
- **Keep out of indexes:** internal search results, carts and checkouts, account pages, staging hosts, thin tag or filter pages, and thank-you pages. Staging should also require authentication; `noindex` is not access control.
- **Leave it off indexable pages.** `index, follow` is the default and adds nothing.

## 3. Title, Description & Language Alternates

- **`<title>`:** unique per page, the specific topic first and the site name last, written for a person choosing among results. Search engines may rewrite it and cut it off; lengths are not fixed in characters, so keep the meaning in the first words.
- **`<meta name="description">`:** one or two plain sentences, unique per page, describing what the page delivers. It is a suggested snippet, not a ranking input; an inaccurate or duplicated one is replaced.
- **One `<h1>`** that agrees with the title; the heading outline rule in the main skill already applies.
- **Language and region alternates:**

  ```html
  <link rel="alternate" hreflang="en" href="https://example.com/en/pricing">
  <link rel="alternate" hreflang="de" href="https://example.com/de/preise">
  <link rel="alternate" hreflang="x-default" href="https://example.com/pricing">
  ```

  Every version lists every version including itself (links must be reciprocal), uses absolute URLs, and points at canonical URLs. Each language version canonicalizes to itself, never to another language. `hreflang` values are language codes with an optional region (`en`, `en-GB`), and the page's own `<html lang>` matches.

## 4. Link Previews (Open Graph)

Chat apps and social platforms build link cards from these. They use the `property` attribute, not `name`:

```html
<meta property="og:title" content="Set up in ten minutes">
<meta property="og:description" content="Connect a data source and send the first report.">
<meta property="og:type" content="article">
<meta property="og:url" content="https://example.com/guides/setup">
<meta property="og:image" content="https://example.com/img/setup-card.png">
<meta property="og:image:alt" content="Setup screen with a connected data source">
<meta name="twitter:card" content="summary_large_image">
```

- **Absolute `https:` URLs** for `og:url` (same as the canonical) and `og:image`. The image is fetched by the platform's servers: it must be public, not behind auth, and allowed by `robots.txt`.
- **Give the image its own alt text,** and take required dimensions and file-size limits from the platform's documentation.
- **Previews are cached by each platform;** a change needs that platform's re-scrape tool.
- **Emit them server-side.** Most preview fetchers do not run scripts.

## 5. Structured Data (JSON-LD)

Structured data states, in Schema.org vocabulary, facts already visible on the page. Use JSON-LD in a data block; it keeps the facts out of the visual markup.

```html
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "Organization", "@id": "https://example.com/#org",
      "name": "Example", "url": "https://example.com/",
      "logo": "https://example.com/img/logo.png" },
    { "@type": "BreadcrumbList", "itemListElement": [
      { "@type": "ListItem", "position": 1, "name": "Guides", "item": "https://example.com/guides" },
      { "@type": "ListItem", "position": 2, "name": "Setup" } ] }
  ]
}
</script>
```

- **Mark up only what the visitor can see on this page, and keep it true.** A price, rating, availability, date, or author in the data block must match the visible page and the real source. Hardcoded or invented values (a permanent five-star rating, a price nobody charges) are a deception and a policy violation; generate the block from the same data that renders the page.
- **Self-serving reviews earn nothing:** search engines generally ignore ratings a business publishes about itself, and review markup must reflect real reviews shown on the page.
- **Valid vocabulary is not eligibility.** A type can be valid Schema.org and still produce no search feature; engines add and retire supported types. Check the engine's current supported-types documentation before implementing markup to obtain an appearance, and ask which consumer the markup is for.
- **Common types:** `Organization` and `WebSite` on the home page; `BreadcrumbList` wherever breadcrumbs are shown; `Article` or `BlogPosting` (headline, dates, author); `Product` with `offers`; `SoftwareApplication`; `Event`; `LocalBusiness`. Take required and recommended properties from the consumer's documentation, not from memory.
- **Link entities with `@id`** and combine several in one `@graph`, as above, instead of repeating the organization in every block.
- **Absolute URLs and ISO 8601 dates** (`2026-12-02`, with offset for times).
- **Escaping:** serialize with a JSON encoder, then make it safe inside `<script>`: escape `<` as `<` (and `>`, `&` likewise) so no value can close the element with `</script>` or open a comment. Never build the block by string concatenation of interpolated values.
- **Strict CSP:** a JSON-LD block is data, not executed script, so `script-src` does not block it and it needs no nonce or hash (checked in Chrome).
- **Emit it in the server-rendered HTML.** Blocks injected by client script are seen late or not at all by some consumers.
- **Microdata and RDFa** remain valid; keep one syntax per fact so the two cannot drift apart.

## 6. Sitemap & `robots.txt`

- **Sitemap:** lists only canonical, indexable, `200` URLs, absolute, with `lastmod` only when it is the real modification date. Reference it from `robots.txt` (`Sitemap: https://example.com/sitemap.xml`).
- **`robots.txt`:** controls crawling, not indexing and not access. Do not block the CSS, scripts, or images a page needs to render, and never list private paths in it as a way of hiding them.

## 7. Verification

- Fetch the **raw HTML without running scripts** (`curl -s URL`) and confirm the canonical, robots meta, title, description, `hreflang`, Open Graph tags, and JSON-LD are present once each and correct.
- Parse every JSON-LD block as JSON in a conformance test, and assert that key values equal the rendered page's values (price, rating, dates).
- Assert exactly one canonical per rendered page, that it is absolute, and that it returns `200` without redirecting.
- Validate structured data with the Schema.org validator and the target engine's own rich-result test; the second checks only that engine's supported features.
- Check each `hreflang` set for reciprocity and each sitemap URL for `200`, self-canonical, and no `noindex`.
