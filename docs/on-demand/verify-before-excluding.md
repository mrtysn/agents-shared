# Verify before writing "not found"

**A negative verdict about a site, shop, price or page is written only after the steps below.
A failed probe means "not checked", never "absent".**

1. **Retry once after the gateway's stated retry time.** A 502 or 503 from the gateway is the
   gateway failing, not the site; a 403 with no page title is a bot check on a live site.
2. **Open the exact page in the user's Chrome.** A bot check or a gateway failure is the case for
   the browser, not for stopping.
3. **Search the bare domain name and the apex domain**, and the brand with its likely
   top-level domains, in a web search engine.
4. **Read the site's own menu or category list** before saying it lacks something.
5. **Only then write it**, as `not checked: tried A, B, C`, with what each returned. Never
   "not found", "none found" or "unconfirmed" for a probe that failed.

A verdict that sits in a generator script's data or a file header is a claim in the deliverable.

Provenance: [docs/provenance/verify-before-excluding.md](../provenance/verify-before-excluding.md).
