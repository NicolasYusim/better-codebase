# Choose a client

Install Git and Python 3.10 or later for the local runtime. Choose one installation method. The package contains one orchestrator and seven specialist skills. Start with a read-only review in a trusted checkout.

## Codex

Run in your terminal.

```sh
codex plugin marketplace add NicolasYusim/better-codebase
codex plugin add better-codebase@better-codebase
```

Open the target checkout in Codex and enter `$better-codebase`.

## Claude Code

Run inside Claude Code.

```text
/plugin marketplace add NicolasYusim/better-codebase
/plugin install better-codebase@better-codebase
```

Use `/better-codebase:better-codebase`. After updates, run `/reload-plugins` or start a fresh session.

## Mistral Vibe

From the target project, run the following installer with Node.js and npm available.

```sh
npx skills@1.10.0 add NicolasYusim/better-codebase --agent mistral-vibe --skill '*'
```

In Vibe, use `/reload` if needed. Check `/skills` and invoke `/better-codebase`.

## Google Antigravity

```sh
npx skills@1.10.0 add NicolasYusim/better-codebase --agent antigravity antigravity-cli --skill '*'
```

In an existing CLI session, run `/skills reload`, then `/better-codebase`. In the IDE, inspect **Customizations** and ask the agent to use the skill.

See [native plugin alternatives](https://github.com/NicolasYusim/better-codebase/blob/v0.3.3/README.md#install). Review the client's permissions before running checks.

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.3)
