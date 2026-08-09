from dataclasses import dataclass


@dataclass
class Session:
    expires_at: int  # Unix epoch milliseconds, as required by the session store.
