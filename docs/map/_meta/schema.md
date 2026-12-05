# Map schema - the closed set of node types

| type | Folder | Required front matter | Required sections |
|---|---|---|---|
| object | `objects/<cluster>/` | type, cluster, universe, status, entity | Why this shape, Shape, Connected to, If you change this, Surfaces, See |
| process | `processes/` | type, status, consumes, produces | Input → Movement → Output, Why this shape, Steps, If you change this, See |

`status`: `stub`, `verified YYYY-MM-DD <commit>`, or `stale`. `universe`: live, leftover, ghost.
