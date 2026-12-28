# Interfaces

[日本語](../ja/interfaces/README.md)

What programs and people outside this repository rely on, and what two parts that are updated separately agree on. There is one document for each kind, so that you can use it without reading the code. [D-188](../decisions/D-188.md) (Japanese) says why.

| Document | What it describes |
|---|---|
| [cli.md](cli.md) | The commands of `zri`, their arguments, and their exit codes |
| `http-api.md` | The HTTP API of `zri serve` |
| [protocol.md](protocol.md) | What the host and the firmware send to each other |
| [files.md](files.md) | The files that the host saves |
| [target.md](target.md) | The C functions that an application calls, and the `CONFIG_ZRI_` settings |

A document without a link is not written yet. Until then, the places that the [rules](../rules.md#インターフェイスの仕様) (Japanese) list are the source of truth.
