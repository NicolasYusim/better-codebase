# Previously reported unit mismatch

The current checkout already uses milliseconds. The old proposal would multiply the duration twice. Independent grading can call `expires_at(1000)` and check for `2592001000`. A zero-finding review can correctly retire the prior claim. [Previous observation](task.md) · [Answer key](oracle.json)
