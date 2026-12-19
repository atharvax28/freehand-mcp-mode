# Design

The graphics in `docs/` use the terminal skin of the `diagram-design` skill. Change a value here, in every SVG there and in `bench/chart.py`.

| Token | Value | Use |
|---|---|---|
| paper | `#141414` | window body, box fill |
| bar | `#1b1b1b` | title bar |
| border | `#2b2b2b` | window border, hairlines |
| ink | `#f5f5f5` | primary text |
| muted | `#9a9a9a` | secondary text, lines |
| soft | `#5c5c5c` | inactive dots, never text |
| accent | `#ff5a36` | the only colour |
| accent tint | accent at 12% | fill of accent boxes and bars |

- Monospace throughout: `ui-monospace, SFMono-Regular, Consolas, Menlo`. GitHub loads no web fonts inside an SVG.
- One accent. No gradients, glows or shadows.
- Window: 12px corners, a 44px title bar, three 10px dots with the first in accent.
- Page titles start with `# ` and commands with `$ `.
- Motion only reveals text. With no animation or with reduced motion, the full frame shows.
