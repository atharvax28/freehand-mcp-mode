"""Draws docs/costs.svg from bench/results.json: model cost without and with FreeHand MCP mode. See DESIGN.md.

    python bench/chart.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
# gpt-6.3-astra, USD per 1M tokens: input, cached input, output. OpenAI's model page, December 2026.
ASTRA = (8.0, 0.40, 40.0)
TASKS = ("split", "cron", "calc")
X, SCALE = 192, 640 / 1.5  # bars start at X; 640px is $1.50


def astra_usd(row: dict[str, float]) -> float:
    fresh = row["fh_in"] - row["fh_cached"]
    return (fresh * ASTRA[0] + row["fh_cached"] * ASTRA[1] + row["fh_out"] * ASTRA[2]) / 1e6


def costs() -> dict[str, tuple[float, float, float]]:
    """task -> (Claude without FreeHand, Claude with it, FreeHand's model with it), in USD."""
    rows = {(r["task"], r["arm"]): r for r in json.loads((HERE / "results.json").read_text(encoding="utf-8"))}
    out = {}
    for task in TASKS:
        alone, handed = rows[task, "claude-code"], rows[task, "claude-freehand"]
        # A missing FreeHand count would draw its model as free.
        assert handed.get("fh_out"), f"{task}: no FreeHand token count, rerun bench.py claude-freehand"
        out[task] = (alone["usd"], handed["usd"], astra_usd(handed))
    out["all three"] = tuple(sum(out[t][i] for t in TASKS) for i in range(3))
    return out


def bar(x: float, y: int, usd: float, kind: str) -> str:
    return f'<rect class="{kind}" x="{x:.1f}" y="{y}" width="{usd * SCALE:.1f}" height="20"/>'


def svg(data: dict[str, tuple[float, float, float]]) -> str:
    total = data["all three"]
    body = []
    for task, y in zip((*TASKS, "all three"), (184, 252, 320, 400)):
        alone, claude, astra = data[task]
        body += [f'<text x="40" y="{y + 27}" font-size="15" font-weight="700">{task}</text>',
                 f'<text x="180" y="{y + 15}" text-anchor="end" font-size="13" class="m">without</text>',
                 f'<text x="180" y="{y + 39}" text-anchor="end" font-size="13" class="m">with</text>',
                 bar(X, y, alone, "c"),
                 f'<text x="{X + alone * SCALE + 10:.1f}" y="{y + 15}" font-size="13">${alone:.2f}</text>',
                 bar(X, y + 24, claude, "c"), bar(X + claude * SCALE, y + 24, astra, "f"),
                 f'<text x="{X + (claude + astra) * SCALE + 10:.1f}" y="{y + 39}" font-size="13">${claude + astra:.2f}</text>']
    saved = 1 - (total[1] + total[2]) / total[0]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 560" role="img" aria-labelledby="costs-title costs-desc">
<title id="costs-title">Model cost without and with FreeHand MCP mode</title>
<desc id="costs-desc">Three coding tasks cost ${total[0]:.2f} without FreeHand and ${total[1] + total[2]:.2f} with it: ${total[1]:.2f} for Claude and ${total[2]:.2f} for the model inside FreeHand.</desc>
<style>
text{{font-family:ui-monospace,SFMono-Regular,Consolas,Menlo,monospace;fill:#f5f5f5}}
.m{{fill:#9a9a9a}}
.c{{fill:#9a9a9a;fill-opacity:.25;stroke:#9a9a9a}}
.f{{fill:#ff5a36;fill-opacity:.3;stroke:#ff5a36}}
</style>
<rect x=".5" y=".5" width="959" height="559" rx="12" fill="#141414" stroke="#2b2b2b"/>
<path d="M1,44 V12 Q1,1 12,1 H948 Q959,1 959,12 V44 Z" fill="#1b1b1b"/>
<line x1="1" y1="44" x2="959" y2="44" stroke="#2b2b2b"/>
<circle cx="24" cy="22" r="5" fill="#ff5a36"/><circle cx="44" cy="22" r="5" fill="#5c5c5c"/><circle cx="64" cy="22" r="5" fill="#5c5c5c"/>
<text x="480" y="27" text-anchor="middle" font-size="13" class="m">bench/results.json</text>
<text x="40" y="84" font-size="14"><tspan fill="#ff5a36">$ </tspan><tspan class="m">python bench/chart.py</tspan></text>
<text x="40" y="122" font-size="22" font-weight="700"><tspan class="m"># </tspan>model cost in this test: {saved:.0%} less with FreeHand</text>
<text x="40" y="150" font-size="13" class="m">Three tasks, one run each, extra Claude Code plugins loaded. USD at list prices, Dec 2026.</text>
<line x1="40" y1="382" x2="920" y2="382" stroke="#2b2b2b"/>
{chr(10).join(body)}
<line x1="40" y1="468" x2="920" y2="468" stroke="#2b2b2b"/>
<rect class="c" x="40" y="486" width="14" height="14"/><text x="66" y="498" font-size="13">Claude Sonnet 5.5<tspan class="m">, $2 in and $10 out per 1M tokens</tspan></text>
<rect class="f" x="40" y="512" width="14" height="14"/><text x="66" y="524" font-size="13">GPT-6.3 Astra, inside FreeHand<tspan class="m">, $8 in and $40 out per 1M tokens</tspan></text>
</svg>
"""


if __name__ == "__main__":
    data = costs()
    (HERE.parent / "docs" / "costs.svg").write_text(svg(data), encoding="utf-8")
    for task, (alone, claude, astra) in data.items():
        print(f"{task:10} without ${alone:.3f}   with ${claude + astra:.3f} (Claude ${claude:.3f} + FreeHand ${astra:.3f})")
