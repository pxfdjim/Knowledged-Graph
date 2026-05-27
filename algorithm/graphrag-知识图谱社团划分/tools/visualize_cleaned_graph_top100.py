#!/usr/bin/env python3
"""
从 graphiti_output/cleaned 读取 relations + 实体表，构建无向图，
取度数 Top-N 节点及其导出子图，生成交互式 HTML（vis-network，自写模板，不依赖 Pyvis）。

说明：NebulaGraph 需在集群中导入数据后由 Nebula Studio 连接；
本脚本直接导出可在浏览器打开的 HTML。

用法:
  python tools/visualize_cleaned_graph_top100.py
  python tools/visualize_cleaned_graph_top100.py --top-n 100 --output path.html

依赖: pip install networkx
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from pathlib import Path

import networkx as nx

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def read_csv_dicts(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        fields = list(r.fieldnames or [])
        rows = [{str(k).lstrip("\ufeff"): (v or "") for k, v in row.items()} for row in r]
    return fields, rows


def load_name_set(cleaned_dir: Path, filename: str, column: str) -> set[str]:
    path = cleaned_dir / filename
    if not path.is_file():
        return set()
    fields, rows = read_csv_dicts(path)
    if column not in fields:
        return set()
    return {str(row.get(column, "")).strip() for row in rows if str(row.get(column, "")).strip()}


def classify_node(
    node: str,
    sets: dict[str, set[str]],
) -> str:
    n = node.strip()
    if not n:
        return "Other"
    if n in sets["email"]:
        return "Email"
    if n in sets["person"]:
        return "Person"
    if n in sets["organization"]:
        return "Organization"
    if n in sets["topic"]:
        return "Topic"
    if n in sets["event"]:
        return "Event"
    if n in sets["location"]:
        return "Location"
    if n in sets["task"]:
        return "Task"
    if n in sets["thread"]:
        return "Thread"
    if n in sets["time"]:
        return "Time"
    if EMAIL_RE.search(n):
        return "Email"
    if "_email_" in n or (n.startswith("HOUSE_OVERSIGHT_") and "email" in n.lower()):
        return "Email"
    return "Other"


TYPE_COLOR = {
    "Person": "#2563eb",
    "Organization": "#dc2626",
    "Email": "#64748b",
    "Topic": "#16a34a",
    "Event": "#ea580c",
    "Location": "#0d9488",
    "Task": "#db2777",
    "Thread": "#a16207",
    "Time": "#475569",
    "Other": "#94a3b8",
}


def short_label(s: str, max_len: int = 36) -> str:
    s = s.strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 1] + "…"


def build_standalone_html(
    *,
    top_n: int,
    cleaned_dir: Path,
    nodes_payload: list[dict],
    edges_payload: list[dict],
) -> str:
    legend_rows = "".join(
        f"<tr><td><span class='sw' style='background:{c}'></span></td>"
        f"<td>{html.escape(t)}</td></tr>"
        for t, c in [
            ("Person", TYPE_COLOR["Person"]),
            ("Organization", TYPE_COLOR["Organization"]),
            ("Email", TYPE_COLOR["Email"]),
            ("Topic", TYPE_COLOR["Topic"]),
            ("Event", TYPE_COLOR["Event"]),
            ("Location", TYPE_COLOR["Location"]),
            ("Task", TYPE_COLOR["Task"]),
            ("Thread", TYPE_COLOR["Thread"]),
            ("Time", TYPE_COLOR["Time"]),
            ("Other", TYPE_COLOR["Other"]),
        ]
    )
    nodes_json = json.dumps(nodes_payload, ensure_ascii=False)
    edges_json = json.dumps(edges_payload, ensure_ascii=False)
    cleaned_esc = html.escape(str(cleaned_dir))

    # 无 SRI：避免哈希与 CDN 版本不一致导致脚本完全不加载；国内可换本地 vis-network.min.js
    vis_cdn = "https://cdn.jsdelivr.net/npm/vis-network@9.1.9/standalone/umd/vis-network.min.js"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>清洗后 Top-{top_n} 子图</title>
  <script src="{vis_cdn}"></script>
  <style>
    body {{ margin: 0; font-family: system-ui, sans-serif; background: #f1f5f9; }}
    #graphiti-legend {{
      padding: 12px 16px; background: #fff; border-bottom: 1px solid #e2e8f0;
    }}
    #graphiti-legend h2 {{ margin: 0 0 8px 0; font-size: 1.1rem; }}
    #graphiti-legend p {{ margin: 0 0 8px 0; color: #64748b; font-size: 0.9rem; }}
    .sw {{
      display: inline-block; width: 14px; height: 14px; border-radius: 3px;
      margin-right: 6px; vertical-align: middle; border: 1px solid #ccc;
    }}
    #graph-wrap {{
      padding: 12px;
      box-sizing: border-box;
      width: 100%;
      min-height: calc(100vh - 220px);
    }}
    #graph {{
      width: 100%;
      height: 80vh;
      min-height: 560px;
      border: 1px solid #94a3b8;
      border-radius: 8px;
      background: #f8fafc;
      box-sizing: border-box;
    }}
  </style>
</head>
<body>
  <div id="graphiti-legend">
    <h2>图 1：清洗后 Top-{top_n} 子图（按度）</h2>
    <p>
      节点大小 = 无向度（子图内）；颜色 = 实体类型。边为无向（原有多重有向关系合并计数）。<br />
      数据目录：<code>{cleaned_esc}</code>
    </p>
    <table style="border-collapse:collapse;font-size:0.85rem;">
      <thead><tr><th></th><th align="left">类型</th></tr></thead>
      <tbody>{legend_rows}</tbody>
    </table>
    <p style="margin:10px 0 0 0;font-size:0.8rem;color:#64748b;">
      若页面空白：请检查网络能否访问 cdn.jsdelivr.net；也可下载 vis-network.min.js 到本目录并改脚本中 vis_cdn 为相对路径。
    </p>
  </div>
  <div id="graph-wrap">
    <div id="graph"></div>
  </div>
  <script>
    (function () {{
      if (typeof vis === "undefined") {{
        document.getElementById("graph").innerHTML =
          "<p style='padding:24px;color:#b91c1c'>未加载 vis-network（CDN 可能被拦截）。请联网或改用本地 JS 文件。</p>";
        return;
      }}
      var nodes = new vis.DataSet({nodes_json});
      var edges = new vis.DataSet({edges_json});
      var container = document.getElementById("graph");
      var data = {{ nodes: nodes, edges: edges }};
      var options = {{
        nodes: {{
          font: {{ size: 12, color: "#0f172a" }},
          borderWidth: 1,
          shape: "dot"
        }},
        edges: {{
          color: {{ color: "#cbd5e1", highlight: "#64748b" }},
          smooth: {{ type: "continuous" }}
        }},
        physics: {{
          enabled: true,
          barnesHut: {{
            gravitationalConstant: -8000,
            centralGravity: 0.35,
            springLength: 140,
            springConstant: 0.02,
            damping: 0.5,
            avoidOverlap: 0.2
          }},
          stabilization: {{ iterations: 250, updateInterval: 25 }}
        }},
        interaction: {{ hover: true, tooltipDelay: 120 }}
      }};
      new vis.Network(container, data, options);
    }})();
  </script>
</body>
</html>
"""


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--cleaned-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "graphiti_output" / "cleaned",
    )
    ap.add_argument("--top-n", type=int, default=100)
    ap.add_argument(
        "--output",
        type=Path,
        default=None,
        help="默认: <cleaned-dir>/graph_top100.html",
    )
    args = ap.parse_args()
    cleaned: Path = args.cleaned_dir
    out_path = args.output or (cleaned / "graph_top100.html")
    top_n = max(1, args.top_n)

    rel_path = cleaned / "relations.csv"
    if not rel_path.is_file():
        raise SystemExit(f"未找到 {rel_path}，请先运行 clean_graphiti_output.py")

    sets = {
        "person": load_name_set(cleaned, "entities_person.csv", "Name"),
        "organization": load_name_set(cleaned, "entities_organization.csv", "Name"),
        "email": load_name_set(cleaned, "entities_email.csv", "Email_ID"),
        "topic": load_name_set(cleaned, "entities_topic.csv", "Name"),
        "event": load_name_set(cleaned, "entities_event.csv", "Name"),
        "location": load_name_set(cleaned, "entities_location.csv", "Name"),
        "task": load_name_set(cleaned, "entities_task.csv", "Name"),
        "thread": load_name_set(cleaned, "entities_thread.csv", "Thread_ID"),
        "time": load_name_set(cleaned, "entities_time.csv", "Name"),
    }

    G = nx.Graph()
    _, rel_rows = read_csv_dicts(rel_path)
    for row in rel_rows:
        h = str(row.get("Head", "")).strip()
        t = str(row.get("Tail", "")).strip()
        if not h or not t:
            continue
        if G.has_edge(h, t):
            G[h][t]["weight"] = G[h][t].get("weight", 1) + 1
        else:
            G.add_edge(h, t, weight=1)

    deg = dict(G.degree())
    ranked = sorted(deg.keys(), key=lambda n: deg[n], reverse=True)[:top_n]
    top_set = set(ranked)
    sub = G.subgraph(top_set).copy()

    sub_deg = dict(sub.degree())
    dmin = min(sub_deg.values()) if sub_deg else 0
    dmax = max(sub_deg.values()) if sub_deg else 1
    span = max(1, dmax - dmin)

    nodes_payload: list[dict] = []
    for n in sub.nodes():
        d = sub_deg[n]
        typ = classify_node(n, sets)
        color = TYPE_COLOR.get(typ, TYPE_COLOR["Other"])
        size = 12 + (d - dmin) / span * 48
        nodes_payload.append(
            {
                "id": n,
                "label": short_label(n),
                "title": f"{n}\n类型: {typ}\n度(无向): {d}",
                "color": color,
                "size": size,
            }
        )

    edges_payload: list[dict] = []
    for eid, (u, v, data) in enumerate(sub.edges(data=True)):
        w = int(data.get("weight", 1))
        edges_payload.append(
            {
                "id": eid,
                "from": u,
                "to": v,
                "title": f"合并边数: {w}" if w > 1 else "",
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_standalone_html(
        top_n=top_n,
        cleaned_dir=cleaned,
        nodes_payload=nodes_payload,
        edges_payload=edges_payload,
    )
    out_path.write_text(doc, encoding="utf-8")

    print(f"节点数: {sub.number_of_nodes()}  边数: {sub.number_of_edges()}")
    print(f"已写入: {out_path}")


if __name__ == "__main__":
    main()
