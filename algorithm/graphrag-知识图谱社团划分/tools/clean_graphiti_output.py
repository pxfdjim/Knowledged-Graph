#!/usr/bin/env python3
"""
清洗 graphiti_output 下的实体表与 relations.csv：空值、重复边、名称规范化、时间格式、关系类型、可选孤立节点。

用法:
  python tools/clean_graphiti_output.py
  python tools/clean_graphiti_output.py --drop-isolated
  python tools/clean_graphiti_output.py --aliases path/to/aliases.json

aliases.json 格式: { "原名称或别名": "规范名称", ... }（键名大小写不敏感，按整串匹配）
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

# 内置演示用别名（可按领域增删）。未包含单独的 "Clinton" -> "Hillary Clinton"，以免与 Bill Clinton 等冲突。
DEFAULT_ENTITY_ALIASES: dict[str, str] = {
    "un": "United Nations",
    "u.n.": "United Nations",
    "united nations": "United Nations",
    "hillary": "Hillary Clinton",
    "jeevacation@gmail.com": "jeevacation@gmail.com",
    "jeeyacation@gmail.com": "jeevacation@gmail.com",
}

RELATION_ALIASES: dict[str, str] = {
    "belongs_to": "BELONG_TO",
    "belong_to": "BELONG_TO",
    "sent": "SEND",
    "send": "SEND",
    "receive": "RECEIVE",
}

EMAIL_IN_TEXT = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def base_clean(s: str) -> str:
    if s is None:
        return ""
    t = str(s).replace("\xa0", " ").strip()
    t = re.sub(r"\s+", " ", t)
    t = t.strip(" _\t")
    return t


def fold_emails_in_string(s: str) -> str:
    def repl(m: re.Match[str]) -> str:
        addr = m.group(0)
        return addr.lower()

    return EMAIL_IN_TEXT.sub(repl, s)


def normalize_relation(rel: str) -> str:
    r = base_clean(rel)
    if not r:
        return ""
    key = r.upper().replace("-", "_")
    return RELATION_ALIASES.get(key.lower(), key)


def try_normalize_timestamp(s: str) -> str | None:
    """
    将常见 ISO 形式转为 YYYY-MM-DD HH:MM:SS；无法解析则返回 None（调用方可选择丢弃或保留原文）。
    """
    t = base_clean(s)
    if not t:
        return None
    if t.endswith("Z") and "T" in t:
        t = t[:-1]
    fmts = (
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    )
    dt: datetime | None = None
    matched_fmt: str | None = None
    for fmt in fmts:
        try:
            dt = datetime.strptime(t[:26], fmt)
            matched_fmt = fmt
            break
        except ValueError:
            continue
    if dt is None:
        return None
    if matched_fmt == "%Y-%m-%d":
        return dt.strftime("%Y-%m-%d 00:00:00")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def canonicalize_entity_label(s: str, aliases: dict[str, str]) -> str:
    t = base_clean(s)
    if not t:
        return ""
    t = fold_emails_in_string(t)
    lk = t.lower()
    if lk in aliases:
        return aliases[lk]
    return t


def load_aliases(path: Path | None, extra: dict[str, str]) -> dict[str, str]:
    merged: dict[str, str] = {k.lower(): v for k, v in DEFAULT_ENTITY_ALIASES.items()}
    merged.update({k.lower(): v for k, v in extra.items()})
    if path and path.is_file():
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise SystemExit("--aliases 文件必须是 JSON 对象")
        for k, v in raw.items():
            merged[str(k).strip().lower()] = str(v).strip()
    return merged


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    # utf-8-sig：去掉 Excel 导出常见的 BOM，避免首列变成 "\\ufeffHead"
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = [str(n).lstrip("\ufeff") for n in (reader.fieldnames or [])]
        rows = []
        for raw in reader:
            rows.append({str(k).lstrip("\ufeff"): v for k, v in raw.items()})
    return fieldnames, rows


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def entity_primary_key_column(filename: str) -> str:
    mapping = {
        "entities_email.csv": "Email_ID",
        "entities_thread.csv": "Thread_ID",
    }
    return mapping.get(filename, "Name")


def is_blank(v: Any) -> bool:
    if v is None:
        return True
    return base_clean(str(v)) == ""


def clean_entity_rows(
    filename: str,
    fieldnames: list[str],
    rows: list[dict[str, Any]],
    aliases: dict[str, str],
    time_columns: set[str],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = defaultdict(int)
    pk = entity_primary_key_column(filename)
    if pk not in fieldnames and fieldnames:
        # entities_time 仅 Name
        pk = fieldnames[0]

    out: list[dict[str, Any]] = []
    seen_pk: set[str] = set()
    seen_email_rows: set[tuple[str, ...]] = set()

    for row in rows:
        new_row = dict(row)
        for fn in fieldnames:
            val = new_row.get(fn, "")
            if isinstance(val, str):
                new_row[fn] = base_clean(val)
                if fn in time_columns or (filename == "entities_time.csv" and fn == "Name"):
                    nt = try_normalize_timestamp(str(new_row[fn]))
                    if nt is not None:
                        new_row[fn] = nt
                if fn == pk or fn == "Name" or fn == "Email_ID" or fn == "Thread_ID":
                    new_row[fn] = canonicalize_entity_label(str(new_row[fn]), aliases)

        if filename == "entities_email.csv":
            if is_blank(new_row.get("Timestamp")):
                stats["dropped_empty_timestamp"] += 1
                continue
            ts = try_normalize_timestamp(str(new_row.get("Timestamp", "")))
            if ts is None:
                stats["dropped_bad_timestamp"] += 1
                continue
            new_row["Timestamp"] = ts

        key_val = str(new_row.get(pk, ""))
        if is_blank(key_val):
            stats["dropped_empty_pk"] += 1
            continue

        # 邮件表：同一 Email_ID 可对应多封邮件，禁止按 Email_ID 去重；仅去掉完全相同的行
        if filename == "entities_email.csv":
            sig = tuple(str(new_row.get(c, "")) for c in fieldnames)
            if sig in seen_email_rows:
                stats["deduped_entity_row"] += 1
                continue
            seen_email_rows.add(sig)
        else:
            if key_val in seen_pk:
                stats["deduped_entity_row"] += 1
                continue
            seen_pk.add(key_val)

        out.append(new_row)

    stats["kept"] = len(out)
    return out, dict(stats)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="清洗 graphiti_output CSV")
    ap.add_argument(
        "--input-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "graphiti_output",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="默认: <input-dir>/cleaned",
    )
    ap.add_argument("--aliases", type=Path, default=None, help="JSON 实体别名表")
    ap.add_argument(
        "--drop-isolated",
        action="store_true",
        help="删除在 relations 中从未作为 Head 或 Tail 出现的实体行",
    )
    args = ap.parse_args()
    indir: Path = args.input_dir
    outdir: Path = args.output_dir or (indir / "cleaned")
    aliases = load_aliases(args.aliases, {})

    entity_files = sorted(indir.glob("entities_*.csv"))
    rel_path = indir / "relations.csv"
    if not rel_path.is_file():
        print(f"未找到 {rel_path}", file=sys.stderr)
        sys.exit(1)

    time_like_cols = {
        "Timestamp",
        "Start_Time",
        "End_Time",
        "Peak_Time",
        "Deadline",
    }

    # --- relations ---
    _, rel_rows = read_csv_rows(rel_path)
    rel_stats = defaultdict(int)
    cleaned_rels: list[tuple[str, str, str]] = []
    seen_triples: set[tuple[str, str, str]] = set()

    for row in rel_rows:
        h = canonicalize_entity_label(str(row.get("Head", "")), aliases)
        rel = normalize_relation(str(row.get("Relation", "")))
        tail = str(row.get("Tail", ""))

        if rel == "OCCURS_AT":
            nt = try_normalize_timestamp(tail)
            if nt is None:
                if is_blank(tail):
                    rel_stats["dropped_occurs_at_empty"] += 1
                else:
                    rel_stats["dropped_occurs_at_unparsed"] += 1
                continue
            tail = nt
        else:
            tail = canonicalize_entity_label(tail, aliases)

        if is_blank(h) or is_blank(rel) or is_blank(tail):
            rel_stats["dropped_incomplete"] += 1
            continue

        triple = (h, rel, tail)
        if triple in seen_triples:
            rel_stats["deduped_edge"] += 1
            continue
        seen_triples.add(triple)
        cleaned_rels.append(triple)

    rel_stats["kept_edges"] = len(cleaned_rels)
    rel_out = outdir / "relations.csv"
    write_csv(rel_out, ["Head", "Relation", "Tail"], [{"Head": a, "Relation": b, "Tail": c} for a, b, c in cleaned_rels])

    graph_nodes: set[str] = set()
    for a, _, c in cleaned_rels:
        graph_nodes.add(a)
        graph_nodes.add(c)

    # --- entity files ---
    print("=== Graphiti CSV 清洗摘要 ===\n")
    print(f"输入目录: {indir}")
    print(f"输出目录: {outdir}\n")

    print("[关系表 relations.csv]")
    for k, v in sorted(rel_stats.items()):
        print(f"  {k}: {v}")

    print("\n[实体表]")
    for ef in entity_files:
        fieldnames, rows = read_csv_rows(ef)
        tcols = {c for c in fieldnames if c in time_like_cols}
        cleaned, st = clean_entity_rows(ef.name, fieldnames, rows, aliases, tcols)
        if args.drop_isolated:
            pk = entity_primary_key_column(ef.name)
            if pk not in fieldnames and fieldnames:
                pk = fieldnames[0]
            before = len(cleaned)
            cleaned = [r for r in cleaned if str(r.get(pk, "")) in graph_nodes]
            st["removed_isolated"] = before - len(cleaned)
        write_csv(outdir / ef.name, fieldnames, cleaned)
        print(f"  {ef.name}: {st}")

    # --- 演示用 Before/After 样例（与清洗逻辑一致）---
    print("\n=== 规范化示例（与脚本逻辑一致）===\n")
    demos = [
        ("邮箱合并（大小写）", "JEEVACATION@gmail.com", canonicalize_entity_label("JEEVACATION@gmail.com", aliases)),
        ("邮箱合并（别名）", "JEEyacation@gmail.com", canonicalize_entity_label("JEEyacation@gmail.com", aliases)),
        ("人物别名", "Hillary", canonicalize_entity_label("Hillary", aliases)),
        ("组织别名", "U.N.", canonicalize_entity_label("U.N.", aliases)),
        ("时间格式", "2016-10-13T22:03:22", try_normalize_timestamp("2016-10-13T22:03:22") or ""),
    ]
    for title, before, after in demos:
        print(f"{title}\n  Before: {before!r}\n  After:  {after!r}\n")

    print("说明:")
    print("  - Remove null entities and incomplete relations：已丢弃空主键/空关系三元组；OCCURS_AT 且时间无法解析的边已丢弃。")
    print("  - duplicate edges may bias graph topology：已对 (Head, Relation, Tail) 去重。")
    print("  - 实体歧义（如 Clinton 单独是否合并）需业务别名；可用 --aliases 提供 JSON，勿在全局盲目合并。")
    print(f"\n已写入: {outdir}")


if __name__ == "__main__":
    main()
