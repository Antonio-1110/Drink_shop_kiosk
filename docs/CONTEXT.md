# docs - reference shelf for the kiosk project

One job: hold the reference documents people and agents read before deciding or changing something. Code lives elsewhere; these files cite it.

| File or folder | What it is | Edited how |
|---|---|---|
| [hardware-spec.md](hardware-spec.md) | Equipment spec and the 9 open buying decisions | Snapshot of the Claude Doc master; update the doc first |
| [payments.md](payments.md) | How payments work and how to test them | By hand, when `kiosk_backend/checkout/` changes |
| [business/](business/CONTEXT.md) | Business plan: unit economics, payment fees, break-even, charts | Change `business/assumptions.toml`, rerun the model |
| [map/](map/AGENTS.md) | System map of the code: nouns, flows, what a change hits | Cards cite code; re-verify after big changes |

Status: each file's own front matter or first lines say when it was last checked.
