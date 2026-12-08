# Agent-Callable Forms: WebMCP Declarative API (Experimental)

Load this only when the project asks for forms that browser AI agents can call as tools.

**Status (read 2026-11-28):** Chrome **origin trial**; webstatus.dev lists "Form-associated WebMCP attributes" as limited availability with no shipping browser. The API is under active discussion and may change. Re-read the sources before writing code, and do not add these attributes to a project that has not opted in to the trial: Requires a secure context (HTTPS or `localhost`).

- `https://developer.chrome.com/docs/ai/webmcp/declarative-api`
- `https://developer.chrome.com/docs/modern-web-guidance/guides/webmcp/agentic-forms`
- Spec and explainer: `https://webmachinelearning.github.io/webmcp/`

Browsers without WebMCP ignore the `tool*` attributes and the form keeps working as an ordinary form, so no feature detection is needed for the markup itself.

## Attributes

| Attribute | On | Purpose |
| --- | --- | --- |
| `toolname` | `<form>` | Unique tool name. Required. |
| `tooldescription` | `<form>` | What the tool does and when an agent should use it. Required. Do not repeat field names, options, or limits: the browser builds the JSON Schema from the form controls. |
| `toolparamdescription` | a control, or the parent `<fieldset>` for a radio/checkbox group | Optional description of what the value means. Without it the browser uses the associated `<label>` text, then `aria-description`. |
| `toolautosubmit` | `<form>` | Optional. The agent may submit without waiting for the user. Without it the browser fills the form and the user must press Submit. |

Removing `toolname` or `tooldescription` unregisters the tool.

```html
<form toolname="search-cars" tooldescription="Search the inventory by make and model." toolautosubmit
      action="/search" method="GET">
  <label for="make">Vehicle make</label>
  <input id="make" name="make" required>
  <label for="model">Vehicle model</label>
  <input id="model" name="model" toolparamdescription="For example 330i or F-150" required>
  <button type="submit">Search</button>
</form>
```

## `toolautosubmit` guardrail

Add `toolautosubmit` **only** to:

- read-only queries: search, filter, fetch details, status checks;
- low-risk actions the user can easily undo: add to cart, apply a coupon, save a draft, change a temporary view option.

**Omit it** so the browser pauses for the user to review and submit, on:

- destructive or irreversible actions (delete, reset, clear);
- financial and transactional commits (checkout, transfers, subscriptions, final order placement);
- outbound communication to other people or public publishing (send a message, submit an application, post content);
- sensitive account settings (passwords, roles and permissions, billing or profile data).

The pause is a browser convenience, not an authorization control: the server still authenticates, authorizes, and validates every submission, and consequential actions keep their normal in-app confirmation.

## When not to use the declarative form

Use the imperative API (`document.modelContext.registerTool()`, see `references/ts-browser-agent-and-auth-apis.md`) or leave the form un-annotated when:

- fields change options or visibility based on other fields (the synthesized schema cannot express the dependency);
- the form relies on custom widgets that do not serialize as form values (canvas, rich text editors);
- the workflow spans several submissions (multi-step wizards).

Framework form libraries may register tools themselves (the Chrome guide names Angular Signal Forms); do not annotate the same form twice.

## Handling agent submissions in script

`SubmitEvent` gains `agentInvoked` (boolean) and `respondWith(promise)`. To return a result to the agent without navigation, call `preventDefault()` first, then pass a promise; its resolved value is serialized as the tool output. Return validation failures as a value too, so the agent can correct its input.

```js
form.addEventListener('submit', (event) => {
  event.preventDefault();
  const errors = validate(form);
  if (errors.length > 0) {
    if (event.agentInvoked) {
      event.respondWith(Promise.resolve({ error: 'validation failed', fields: errors }));
    }
    showErrors(errors);
    return;
  }
  const result = runSearch(new FormData(form));
  if (event.agentInvoked) event.respondWith(result);
});
```

Lifecycle events `toolactivated` (fields pre-filled) and `toolcancel` (the user cancelled or the form was reset) carry a `toolName` and are not cancelable. From Chrome 156 they are dispatched on `document.modelContext`; earlier trial builds dispatched them on `window`.

## Styling the active state

While an agent is using a form, the browser applies `:tool-form-active` to the `<form>` and `:tool-submit-active` to its submit button (the latter while it waits for the user's review). Chrome ships a default dashed outline. If you restyle them, keep the rules in their own block (an unknown pseudo-class invalidates a whole selector list), use the project's semantic tokens, and respect `prefers-reduced-motion`.
