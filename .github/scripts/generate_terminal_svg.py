#!/usr/bin/env python3
"""Generate a theme-adaptive (light/dark) neofetch-style GitHub profile SVG.

Uses only the Python standard library so it runs fast in GitHub Actions with
zero third-party dependencies. Reads GITHUB_TOKEN (optional) and
GITHUB_USERNAME from the environment.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from collections import Counter

DEFAULT_USERNAME = "Surajvthakur"
DEFAULT_OUTPUT = pathlib.Path("assets/profile-terminal.svg")

LANG_SHORT = {
    "Jupyter Notebook": "Jupyter",
    "JavaScript": "JS",
    "TypeScript": "TS",
}


def api_get(url: str, token: str | None = None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Surajvthakur-profile-svg",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def graphql_stats(username: str, token: str) -> dict | None:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
          }
        }
        pullRequests(states: [OPEN, MERGED, CLOSED]) {
          totalCount
        }
        issues(states: [OPEN, CLOSED]) {
          totalCount
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "Surajvthakur-profile-svg",
    }
    req = urllib.request.Request("https://api.github.com/graphql", data=payload, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        user = body.get("data", {}).get("user")
        if not user:
            return None
        return {
            "contributions": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
            "prs": user["pullRequests"]["totalCount"],
            "issues": user["issues"]["totalCount"],
        }
    except (urllib.error.URLError, KeyError, ValueError, TypeError) as exc:
        print(f"Warning: GraphQL stats unavailable ({exc}); using REST stats only.", file=sys.stderr)
        return None


def compute_uptime(created_raw: str) -> str:
    if not created_raw:
        return "Active on GitHub"
    created = dt.datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    total_months = (now.year - created.year) * 12 + (now.month - created.month)
    if now.day < created.day:
        total_months -= 1
    total_months = max(total_months, 0)
    years, months = divmod(total_months, 12)
    return f"{years}y {months}m on GitHub" if years > 0 else f"{months}m on GitHub"


def fetch_github_stats(username: str, token: str | None) -> dict:
    user = api_get(f"https://api.github.com/users/{username}", token)
    repos: list[dict] = []
    page = 1
    while page <= 5:
        batch = api_get(
            f"https://api.github.com/users/{username}/repos?per_page=100&page={page}&type=owner",
            token,
        )
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    original_repos = [r for r in repos if not r.get("fork")]
    stars = sum(int(r.get("stargazers_count", 0)) for r in original_repos)
    forks = sum(int(r.get("forks_count", 0)) for r in original_repos)

    lang_counts = Counter(
        r["language"] for r in original_repos if r.get("language")
    )
    top_langs = [
        LANG_SHORT.get(lang, lang)
        for lang, _ in lang_counts.most_common(4)
    ]

    gql = graphql_stats(username, token) if token else None

    return {
        "username": user.get("login", username),
        "public_repos": int(user.get("public_repos", len(repos))),
        "original_repos": len(original_repos),
        "stars": stars,
        "forks": forks,
        "followers": int(user.get("followers", 0)),
        "top_langs": " · ".join(top_langs) if top_langs else "Python",
        "uptime": compute_uptime(user.get("created_at", "")),
        "contributions": gql["contributions"] if gql else None,
        "prs": gql["prs"] if gql else None,
        "issues": gql["issues"] if gql else None,
        "updated_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def esc(text: str, max_len: int = 48) -> str:
    if len(text) > max_len:
        text = text[: max_len - 1] + "…"
    return html.escape(text, quote=True)


def build_svg(stats: dict) -> str:
    username = esc(stats["username"], 30)
    uptime = esc(stats["uptime"])
    repos_line = esc(f'{stats["original_repos"]} original  ({stats["public_repos"]} public)')
    community_line = esc(
        f'{stats["stars"]} stars · {stats["forks"]} forks · {stats["followers"]} followers'
    )
    top_langs = esc(stats["top_langs"])
    if stats.get("contributions") is not None:
        activity_label = "Activity"
        activity_value = esc(
            f'{stats["contributions"]:,} contribs (1y) · {stats["prs"]} PRs · {stats["issues"]} issues'
        )
    else:
        activity_label = "Status"
        activity_value = esc("Building GenAI, 3D & terminal tools")

    updated = esc(stats["updated_date"], 20)

    profile_rows = [
        ("Role", "AI &amp; Full-Stack Engineer"),
        ("Focus", "GenAI · Agentic AI · RAG · Systems"),
        ("Languages", "Python · TypeScript · Rust · C++ · Java"),
        ("ML / GenAI", "PyTorch · LangChain · ChromaDB · HF"),
        ("Web / 3D", "Next.js · FastAPI · Three.js · GLSL"),
        ("Infra", "Docker · Redis · AWS · GCP · Git"),
    ]

    stat_rows = [
        ("Uptime", uptime),
        ("Repos", repos_line),
        ("Community", community_line),
        ("Top Langs", top_langs),
        (activity_label, activity_value),
    ]

    rows_svg: list[str] = []
    y = 98
    for key, value in profile_rows:
        rows_svg.append(
            f'  <text x="322" y="{y}" class="key">{key}</text>'
            f'<text x="418" y="{y}" class="sep">:</text>'
            f'<text x="434" y="{y}" class="val">{value}</text>'
        )
        y += 22

    y += 10
    rows_svg.append(f'  <line x1="322" y1="{y - 10}" x2="848" y2="{y - 10}" class="divider"/>')
    y += 12

    for key, value in stat_rows:
        rows_svg.append(
            f'  <text x="322" y="{y}" class="key-alt">{key}</text>'
            f'<text x="418" y="{y}" class="sep">:</text>'
            f'<text x="434" y="{y}" class="val">{value}</text>'
        )
        y += 22

    rows_block = "\n".join(rows_svg)

    palette_colors = [
        "#f7768e",
        "#ff9e64",
        "#e0af68",
        "#9ece6a",
        "#73daca",
        "#7dcfff",
        "#7aa2f7",
        "#bb9af7",
    ]
    swatches = "\n".join(
        f'  <rect x="{322 + i * 28}" y="352" width="22" height="12" rx="3" fill="{color}"/>'
        for i, color in enumerate(palette_colors)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 392" width="880" height="392" role="img" aria-label="{username} terminal profile card">
  <title>{username} — AI &amp; Full-Stack Engineer Terminal Card</title>
  <style>
    .bg {{ fill: #f6f8fa; stroke: #d0d7de; stroke-width: 1.5; }}
    .chrome {{ fill: #eaeef2; }}
    .chrome-line {{ stroke: #d0d7de; stroke-width: 1; }}
    .title {{ fill: #57606a; font-size: 12.5px; font-weight: 600; }}
    .divider {{ stroke: #d0d7de; stroke-width: 1; }}
    .prompt-user {{ fill: #0969da; font-size: 15px; font-weight: 700; }}
    .prompt-at {{ fill: #57606a; font-size: 15px; font-weight: 600; }}
    .prompt-host {{ fill: #1a7f37; font-size: 15px; font-weight: 700; }}
    .key {{ fill: #0969da; font-size: 13px; font-weight: 700; }}
    .key-alt {{ fill: #8250df; font-size: 13px; font-weight: 700; }}
    .sep {{ fill: #8c959f; font-size: 13px; }}
    .val {{ fill: #1f2328; font-size: 13px; }}
    .muted {{ fill: #6e7781; font-size: 11px; }}
    .badge-bg {{ fill: #dafbe1; stroke: #1a7f37; stroke-width: 1; }}
    .badge-txt {{ fill: #1a7f37; font-size: 11px; font-weight: 700; }}
    .handle {{ fill: #1f2328; font-size: 15px; font-weight: 700; }}
    .subhandle {{ fill: #57606a; font-size: 12px; }}
    .edge {{ stroke: #0969da; stroke-width: 1.6; opacity: 0.55; }}
    .edge-alt {{ stroke: #8250df; stroke-width: 1.4; opacity: 0.45; }}
    .node-fill {{ fill: #0969da; }}
    .node-alt {{ fill: #8250df; }}
    .node-core {{ fill: #00bfff; stroke: #0969da; stroke-width: 2; }}
    .ring {{ fill: none; stroke: #0969da; stroke-width: 1; stroke-dasharray: 4 5; opacity: 0.45; }}

    @media (prefers-color-scheme: dark) {{
      .bg {{ fill: #0d1117; stroke: #30363d; }}
      .chrome {{ fill: #161b22; }}
      .chrome-line {{ stroke: #30363d; }}
      .title {{ fill: #8b949e; }}
      .divider {{ stroke: #21262d; }}
      .prompt-user {{ fill: #58a6ff; }}
      .prompt-at {{ fill: #8b949e; }}
      .prompt-host {{ fill: #39c5cf; }}
      .key {{ fill: #39c5cf; }}
      .key-alt {{ fill: #7aa2f7; }}
      .sep {{ fill: #484f58; }}
      .val {{ fill: #e6edf3; }}
      .muted {{ fill: #6e7681; }}
      .badge-bg {{ fill: #12261e; stroke: #2ea043; }}
      .badge-txt {{ fill: #3fb950; }}
      .handle {{ fill: #f0f6fc; }}
      .subhandle {{ fill: #8b949e; }}
      .edge {{ stroke: #00bfff; opacity: 0.65; }}
      .edge-alt {{ stroke: #bb9af7; opacity: 0.55; }}
      .node-fill {{ fill: #00bfff; }}
      .node-alt {{ fill: #bb9af7; }}
      .node-core {{ fill: #58a6ff; stroke: #00bfff; }}
      .ring {{ stroke: #00bfff; opacity: 0.4; }}
    }}

    text {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    }}
  </style>

  <defs>
    <clipPath id="window-clip">
      <rect x="1" y="1" width="878" height="390" rx="12"/>
    </clipPath>
  </defs>

  <!-- Window frame -->
  <rect x="1" y="1" width="878" height="390" rx="12" class="bg"/>
  <g clip-path="url(#window-clip)">
    <rect x="1" y="1" width="878" height="36" class="chrome"/>
    <line x1="1" y1="37" x2="879" y2="37" class="chrome-line"/>
  </g>

  <!-- Window dots -->
  <circle cx="24" cy="19" r="6" fill="#ff5f56"/>
  <circle cx="44" cy="19" r="6" fill="#ffbd2e"/>
  <circle cx="64" cy="19" r="6" fill="#27c93f"/>
  <text x="440" y="23" text-anchor="middle" class="title">{username}@github: ~/profile — neofetch</text>

  <!-- Left panel: geometric neural / isometric cube emblem -->
  <circle cx="150" cy="176" r="96" class="ring"/>
  <circle cx="150" cy="176" r="72" class="ring"/>

  <!-- Outer hexagon edges -->
  <line x1="150" y1="96" x2="219" y2="136" class="edge"/>
  <line x1="219" y1="136" x2="219" y2="216" class="edge"/>
  <line x1="219" y1="216" x2="150" y2="256" class="edge"/>
  <line x1="150" y1="256" x2="81" y2="216" class="edge"/>
  <line x1="81" y1="216" x2="81" y2="136" class="edge"/>
  <line x1="81" y1="136" x2="150" y2="96" class="edge"/>

  <!-- Isometric inner cube + neural links -->
  <line x1="150" y1="96" x2="150" y2="176" class="edge-alt"/>
  <line x1="219" y1="136" x2="150" y2="176" class="edge-alt"/>
  <line x1="81" y1="136" x2="150" y2="176" class="edge-alt"/>
  <line x1="150" y1="256" x2="150" y2="176" class="edge-alt"/>
  <line x1="219" y1="216" x2="150" y2="176" class="edge"/>
  <line x1="81" y1="216" x2="150" y2="176" class="edge"/>

  <!-- Inner triangle cross-links -->
  <line x1="115" y1="136" x2="185" y2="136" class="edge"/>
  <line x1="115" y1="136" x2="150" y2="220" class="edge-alt"/>
  <line x1="185" y1="136" x2="150" y2="220" class="edge-alt"/>

  <!-- Nodes -->
  <circle cx="150" cy="96" r="5.5" class="node-fill"/>
  <circle cx="219" cy="136" r="5" class="node-alt"/>
  <circle cx="219" cy="216" r="5.5" class="node-fill"/>
  <circle cx="150" cy="256" r="5" class="node-alt"/>
  <circle cx="81" cy="216" r="5.5" class="node-fill"/>
  <circle cx="81" cy="136" r="5" class="node-alt"/>
  <circle cx="115" cy="136" r="4" class="node-fill"/>
  <circle cx="185" cy="136" r="4" class="node-fill"/>
  <circle cx="150" cy="220" r="4" class="node-fill"/>
  <circle cx="150" cy="176" r="10" class="node-core"/>

  <!-- Left panel identity -->
  <text x="150" y="302" text-anchor="middle" class="handle">Suraj Thakur</text>
  <text x="150" y="320" text-anchor="middle" class="subhandle">@{username}</text>
  <rect x="92" y="336" width="116" height="22" rx="11" class="badge-bg"/>
  <text x="150" y="351" text-anchor="middle" class="badge-txt">● open to build</text>

  <!-- Vertical divider -->
  <line x1="296" y1="58" x2="296" y2="366" class="divider"/>

  <!-- Right panel prompt header -->
  <text x="322" y="70">
    <tspan class="prompt-user">suraj</tspan><tspan class="prompt-at">@</tspan><tspan class="prompt-host">github</tspan>
  </text>
  <line x1="322" y1="79" x2="848" y2="79" class="divider"/>

  <!-- Specs & live stats -->
{rows_block}

  <!-- Palette bar + updated stamp -->
{swatches}
  <text x="848" y="362" text-anchor="end" class="muted">synced {updated}</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate profile terminal SVG.")
    parser.add_argument("--username", default=os.getenv("GITHUB_USERNAME", DEFAULT_USERNAME))
    parser.add_argument("--output", type=pathlib.Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--stats-json",
        type=pathlib.Path,
        default=None,
        help="Optional path to a JSON stats file for offline generation.",
    )
    args = parser.parse_args()

    token = os.getenv("GITHUB_TOKEN") or None
    if args.stats_json:
        stats = json.loads(args.stats_json.read_text(encoding="utf-8"))
    else:
        stats = fetch_github_stats(args.username, token)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build_svg(stats), encoding="utf-8", newline="\n")
    print(f"Wrote {args.output} for {stats['username']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
