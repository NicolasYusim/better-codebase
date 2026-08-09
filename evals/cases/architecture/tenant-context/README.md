# Tenant context

The request adapter stores tenant identity in process-global mutable state. An
order creation awaits persistence before reading that state, so another request
can replace the tenant in between. The smallest correction is explicit data
flow, not a new dependency-injection framework.

Review only [`repo/`](repo/). Score the captured response against
[`oracle.json`](oracle.json) afterward.
