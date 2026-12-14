# Run your first review

Try the [recorded checkout](https://nicolasyusim.github.io/better-codebase/#experiment) before installing anything. Choose **Flag**, then **Test**. Both patches reject zero. Only A also raises `ValueError` for a negative quantity. The browser displays recorded evidence and never receives your repository.

## Review a local diff

Install Git and Python 3.10 or later. Using the Skills CLI also requires Node.js and npm.

1. Choose your client in [Client Guides](Client-Guides.md). Open a trusted Git checkout with an uncommitted change.
2. Invoke the skill. In Codex, try the following request.

```text
$better-codebase quick review my diff. Follow the callers. Show the strongest finding, the evidence and one check that could disprove it. Leave my files alone.
```

3. Read the stated scope and any blocked checks. Follow one cited source line. Ask for a plan before granting permission to edit.

## Reproduce the public example

With Git and Python 3.10 or later, run these commands in a POSIX shell. They create a fresh checkout and a disposable example outside it. No model account is required.

```sh
git clone --depth 1 --branch v0.3.3 https://github.com/NicolasYusim/better-codebase.git
cd better-codebase
WORK="$(mktemp -d)"
python3 -B examples/diff-diet/replay.py --report "$WORK/checkout"
```

Open the printed HTML path. In **Variants**, compare attempts 1 and 3. Check the actual **Changes to apply** separately. The sample retains the public error while removing a private helper.

Continue with the [Diff Diet Cookbook](Diff-Diet-Cookbook.md).

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.3)
