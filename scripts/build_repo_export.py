#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 GitHub 仓库 Sanotsu/china-food-composition-data 的 fixed_en 数据
整理为项目统一格式的 JSON/CSV。

本脚本读取的数据目录是仓库中的：
    json_data_v3_20260825_qwen38max_kimi_k3_fixed_en

不会修改原始快照，只在其基础上增加 category 字段并做校验。
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = PROJECT_ROOT / "data" / "repo" / "source"
DEFAULT_OUT = PROJECT_ROOT / "data" / "repo"
REPO_URL = "https://github.com/Sanotsu/china-food-composition-data"
REPO_FOLDER = "json_data_v3_20260825_qwen38max_kimi_k3_fixed_en"
REPO_COMMIT = "d15675c27582748307023b7ee7aca2a63fc52756"

FIELD_ORDER = [
    "category",
    "foodCode",
    "foodName",
    "englishName",
    "edible",
    "water",
    "energyKCal",
    "energyKJ",
    "protein",
    "fat",
    "CHO",
    "dietaryFiber",
    "cholesterol",
    "ash",
    "vitaminA",
    "carotene",
    "retinol",
    "thiamin",
    "riboflavin",
    "niacin",
    "vitaminC",
    "vitaminETotal",
    "vitaminE1",
    "vitaminE2",
    "vitaminE3",
    "Ca",
    "P",
    "K",
    "Na",
    "Mg",
    "Fe",
    "Zn",
    "Se",
    "Cu",
    "Mn",
    "remark",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="整理 GitHub 仓库 fixed_en 数据，生成项目统一的 JSON/CSV。",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="fixed_en 原始 JSON 所在目录")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出目录")
    parser.add_argument("--repo-url", default=REPO_URL, help="来源仓库 URL")
    parser.add_argument("--commit", default=REPO_COMMIT, help="来源仓库 commit")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source: Path = args.source.expanduser().resolve()
    out: Path = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    files = sorted(source.glob("merged_*.json"))
    if not files:
        print(f"没有找到 merged_*.json：{source}", file=sys.stderr)
        return 1

    records: list[dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    file_counts: dict[str, int] = {}
    for path in files:
        category = path.stem[len("merged_") :]
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            print(f"文件结构异常（不是列表）：{path}", file=sys.stderr)
            return 1
        for item in payload:
            record = {"category": category}
            for field in FIELD_ORDER:
                if field == "category":
                    continue
                record[field] = item.get(field, "")
            records.append(record)
        category_counts[category] += len(payload)
        file_counts[category] = len(payload)

    codes = [str(record.get("foodCode", "")) for record in records]
    duplicate_codes = sorted({code for code, count in Counter(codes).items() if count > 1 and code})
    name_counter = Counter(str(record.get("foodName", "")) for record in records)
    duplicate_names = [
        {"foodName": name, "count": count}
        for name, count in name_counter.most_common()
        if count > 1
    ]
    english_count = sum(1 for record in records if record.get("englishName"))

    write_json(
        out / "repo_foods.json",
        {
            "source": {
                "repository": args.repo_url,
                "folder": REPO_FOLDER,
                "commit": args.commit,
                "note": (
                    "数据为《中国食物成分表标准版（第6版）》相关表格的截图，"
                    "由仓库作者用视觉模型识别、交叉校验并人工校正。"
                    "仓库 README 提示识别结果不保证绝对一致。"
                ),
            },
            "generated_at": now_iso(),
            "count": len(records),
            "fields": FIELD_ORDER,
            "foods": records,
        },
    )
    write_csv(out / "repo_foods.csv", FIELD_ORDER, records)
    write_csv(
        out / "repo_categories.csv",
        ["category", "count"],
        [
            {"category": category, "count": count}
            for category, count in sorted(category_counts.items())
        ],
    )
    write_json(
        out / "repo_export_report.json",
        {
            "generated_at": now_iso(),
            "source": {
                "repository": args.repo_url,
                "folder": REPO_FOLDER,
                "commit": args.commit,
                "path": display_path(source),
            },
            "counts": {
                "files": len(files),
                "records": len(records),
                "categories": len(category_counts),
                "records_with_english_name": english_count,
                "records_without_english_name": len(records) - english_count,
                "duplicate_foodCodes": len(duplicate_codes),
            },
            "duplicate_foodCodes": duplicate_codes,
            "duplicate_names": duplicate_names,
            "category_counts": dict(sorted(category_counts.items())),
        },
    )
    print(
        f"仓库数据整理完成：{len(files)} 个分类文件，{len(records)} 条记录，"
        f"{len(category_counts)} 个分类，{english_count} 条有英文名。"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
