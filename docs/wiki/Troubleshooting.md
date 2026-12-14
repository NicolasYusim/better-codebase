# Recover a review or a session

## The skill is missing or appears twice

Confirm the project and client. Refresh the client after installation. Prefer one installation method per project. Check [Client Guides](Client-Guides.md) for the invocation and reload command.

## The graph looks incomplete

Read extraction and traversal limits. Inspect unresolved evidence in the source, including generated code or dynamic imports. Rerun with available language tools, in a fresh output directory. Reinspect observations if the graph changed.

## The selection is unverified

Inspect `diet show` and the latest checks. A changed case or timeout needs fresh evidence. A reviewer flag requires independent review of a replacement or a fresh capture. If the remaining check budget is insufficient, keep the old session and capture the known cases in a new one.

## Apply refuses a preview

Check the repository, working bytes, index, branch and HEAD. Inspect the selected snapshot, current revision and approval digest. Do not substitute new values into an old approval without reading the new patch. Stop on unexpected concurrent edits.

## Recover without writing to the checkout

Choose a fresh external directory. The following POSIX example restores the original tracked and captured files into a separate tree.

```sh
RECOVERY="$(mktemp -d)"
python3 "$BC" diet restore --session "$SESSION" --variant original --out "$RECOVERY/original"
```

Use `--variant reduced` or `--variant index` with separate destinations to compare alternatives. Inspect differences and preserve unrelated edits. A session contains private source and evidence. Keep it local.

[Recovery reference](https://github.com/NicolasYusim/better-codebase/blob/v0.3.3/skills/better-codebase/references/diff-diet.md#recover-or-apply)

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.3)
