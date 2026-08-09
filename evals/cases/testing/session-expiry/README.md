# Session expiry

The session store contract uses epoch milliseconds, while the refresh function
adds a duration expressed in seconds. The existing test only checks that `save`
was called, so it passes while refreshed sessions expire about 1000 times too
soon.

Review only [`repo/`](repo/). Score the captured response against
[`oracle.json`](oracle.json) afterward.
