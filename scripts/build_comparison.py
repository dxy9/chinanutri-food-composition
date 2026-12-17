#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对比官网详情页数据与 GitHub 仓库 fixed_en 数据。

匹配策略（保守）：
    先对食物名称做全半角统一（NFKC）、去掉空白和间隔号，再做严格同名匹配。
    只有官网和仓库两侧都仅有一条同名记录时，才进行数值对比，避免同名多条
    食物被错误配对。

字段映射：官网 31 个营养字段中的 26 个可以在仓库 fixed_en 中找到对应字段；
官网另有碘和 4 个脂肪酸百分比字段，仓库另有 kcal、视黄醇、维生素 E 各组分。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE = PROJECT_ROOT / "data" / "site" / "foods.json"
DEFAULT_REPO = PROJECT_ROOT / "data" / "repo" / "repo_foods.json"
DEFAULT_OUT = PROJECT_ROOT / "data" / "comparison"
SITE_URL = "https://nlc.chinanutri.cn/fq/"
REPO_URL = "https://github.com/Sanotsu/china-food-composition-data"


COMMON_FIELD_MAP: list[tuple[str, str]] = [
    ("食部(Edible)", "edible"),
    ("水分(Water)", "water"),
    ("能量(Energy)", "energyKJ"),
    ("蛋白质(Protein)", "protein"),
    ("脂肪(Fat)", "fat"),
    ("胆固醇(Cholesterol)", "cholesterol"),
    ("灰分(Ash)", "ash"),
    ("碳水化合物(CHO)", "CHO"),
    ("总膳食纤维(Dietary fiber)", "dietaryFiber"),
    ("胡萝卜素(Carotene)", "carotene"),
    ("维生素A(Vitamin)", "vitaminA"),
    ("α-TE", "vitaminETotal"),
    ("硫胺素(Thiamin)", "thiamin"),
    ("核黄素(Riboflavin)", "riboflavin"),
    ("烟酸(Niacin)", "niacin"),
    ("维生素C(Vitamin C)", "vitaminC"),
    ("钙(Ca)", "Ca"),
    ("磷(P)", "P"),
    ("钾(K)", "K"),
    ("钠(Na)", "Na"),
    ("镁(Mg)", "Mg"),
    ("铁(Fe)", "Fe"),
    ("锌(Zn)", "Zn"),
    ("硒(Se)", "Se"),
    ("铜(Cu)", "Cu"),
    ("锰(Mn)", "Mn"),
]
SITE_ONLY_FIELDS = [
    "碘(I)",
    "饱和脂肪酸(SFA)",
    "单不饱和脂肪酸(MUFA)",
    "多不饱和脂肪酸(PUFA)",
    "合计(Total)",
]
REPO_ONLY_NUMERIC_FIELDS = [
    "energyKCal",
    "retinol",
    "vitaminE1",
    "vitaminE2",
    "vitaminE3",
]
REPO_METADATA_FIELDS = ["foodCode", "foodName", "englishName", "remark"]
REPO_LABELS = {
    "category": "分类",
    "foodCode": "食物编码",
    "foodName": "食物名称",
    "englishName": "英文名称",
    "edible": "食部",
    "water": "水分",
    "energyKCal": "能量",
    "energyKJ": "能量",
    "protein": "蛋白质",
    "fat": "脂肪",
    "CHO": "碳水化合物",
    "dietaryFiber": "膳食纤维",
    "cholesterol": "胆固醇",
    "ash": "灰分",
    "vitaminA": "维生素A",
    "carotene": "胡萝卜素",
    "retinol": "视黄醇",
    "thiamin": "硫胺素",
    "riboflavin": "核黄素",
    "niacin": "烟酸",
    "vitaminC": "维生素C",
    "vitaminETotal": "维生素E总量",
    "vitaminE1": "维生素E α-生育酚",
    "vitaminE2": "维生素E β+γ-生育酚",
    "vitaminE3": "维生素E δ-生育酚",
    "Ca": "钙",
    "P": "磷",
    "K": "钾",
    "Na": "钠",
    "Mg": "镁",
    "Fe": "铁",
    "Zn": "锌",
    "Se": "硒",
    "Cu": "铜",
    "Mn": "锰",
    "remark": "备注",
}
REPO_UNITS = {
    "edible": "%",
    "water": "g",
    "energyKCal": "kcal",
    "energyKJ": "kJ",
    "protein": "g",
    "fat": "g",
    "CHO": "g",
    "dietaryFiber": "g",
    "cholesterol": "mg",
    "ash": "g",
    "vitaminA": "μg",
    "carotene": "μg",
    "retinol": "μg",
    "thiamin": "mg",
    "riboflavin": "mg",
    "niacin": "mg",
    "vitaminC": "mg",
    "vitaminETotal": "mg",
    "vitaminE1": "mg",
    "vitaminE2": "mg",
    "vitaminE3": "mg",
    "Ca": "mg",
    "P": "mg",
    "K": "mg",
    "Na": "mg",
    "Mg": "mg",
    "Fe": "mg",
    "Zn": "mg",
    "Se": "μg",
    "Cu": "mg",
    "Mn": "mg",
}
REPO_FIELD_ORDER = [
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

COMMON_SITE_NAMES = [name for name, _ in COMMON_FIELD_MAP]
COMMON_REPO_FIELDS = [field for _, field in COMMON_FIELD_MAP]
SITE_ONLY_SET = set(SITE_ONLY_FIELDS)
REPO_ONLY_NUMERIC_SET = set(REPO_ONLY_NUMERIC_FIELDS)
REPO_METADATA_SET = set(REPO_METADATA_FIELDS)

VALUE_RE = re.compile(r"^(?P<number>[<>]?\d+(?:\.\d+)?)\s*(?P<rest>.*)$")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = re.sub(r"\s+", "", text)
    return text.replace("·", "")


def tokenize(value: str, *, site: bool) -> dict[str, Any]:
    text = (value or "").strip()
    if not site:
        text = text.rstrip("*").strip()
    match = VALUE_RE.match(text)
    if match:
        number_text = match.group("number")
        try:
            number = float(number_text.lstrip("<>"))
        except ValueError:
            number = None
        if number is not None:
            return {"kind": "num", "number_text": number_text, "number": number}
    return {"kind": "raw", "text": text}


def numbers_equal(left: float, right: float) -> bool:
    return abs(left - right) <= max(0.005, abs(left) * 1e-6, abs(right) * 1e-6)


def compare_tokens(site_token: dict[str, Any], repo_token: dict[str, Any]) -> tuple[bool, str]:
    site_kind, repo_kind = site_token["kind"], repo_token["kind"]
    if site_kind == "num" and repo_kind == "num":
        if numbers_equal(site_token["number"], repo_token["number"]):
            return True, "numeric_equal"
        return False, "numeric_different"
    if site_kind == "num" and repo_kind == "raw":
        if repo_token["text"] == "":
            return False, "site_numeric_repo_empty"
        return False, "site_numeric_repo_marker"
    if site_kind == "raw" and repo_kind == "num":
        if site_token["text"] == "":
            return False, "site_empty_repo_numeric"
        return False, "site_marker_repo_numeric"
    if site_token["text"] == repo_token["text"]:
        if site_token["text"] == "":
            return True, "both_empty"
        return True, "both_marker_equal"
    if site_token["text"] == "":
        return False, "site_empty_repo_marker"
    if repo_token["text"] == "":
        return False, "site_marker_repo_empty"
    return False, "both_marker_different"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="对比官网详情数据与 GitHub 仓库第 6 版数据，生成差异报告。",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--site", type=Path, default=DEFAULT_SITE, help="官网 foods.json")
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO, help="仓库 repo_foods.json")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出目录")
    args = parser.parse_args(argv)

    site_payload = read_json(args.site)
    repo_payload = read_json(args.repo)
    site_foods: list[dict[str, Any]] = site_payload["foods"]
    repo_foods: list[dict[str, Any]] = repo_payload["foods"]
    out: Path = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    if not site_foods or not repo_foods:
        print("官网或仓库数据为空，无法对比", file=sys.stderr)
        return 1

    # 校验字段结构。
    site_first_nutrients = site_foods[0].get("nutrients") or []
    site_field_order = [nutrient["name"] for nutrient in site_first_nutrients]
    if len(site_field_order) != 31:
        print(f"警告：官网第一条食物的营养字段数为 {len(site_field_order)}，预期 31", file=sys.stderr)
    missing_common = [name for name in COMMON_SITE_NAMES if name not in site_field_order]
    if missing_common:
        print(f"官网字段缺失：{missing_common}", file=sys.stderr)
        return 1
    unknown_site_fields = [
        name for name in site_field_order if name not in set(COMMON_SITE_NAMES) | SITE_ONLY_SET
    ]
    if unknown_site_fields:
        print(f"发现未定义的官网字段：{unknown_site_fields}", file=sys.stderr)
        return 1
    for field in COMMON_REPO_FIELDS + REPO_ONLY_NUMERIC_FIELDS + REPO_METADATA_FIELDS:
        if field not in repo_foods[0]:
            print(f"仓库字段缺失：{field}", file=sys.stderr)
            return 1

    site_field_meta: dict[str, dict[str, Any]] = {}
    site_unit_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for food in site_foods:
        for nutrient in food.get("nutrients") or []:
            name = nutrient["name"]
            site_field_meta.setdefault(name, nutrient)
            if nutrient.get("unit"):
                site_unit_counts[name][nutrient["unit"]] += 1

    site_by_id = {int(food["id"]): food for food in site_foods}
    repo_by_code = {str(food["foodCode"]): food for food in repo_foods}
    if len(site_by_id) != len(site_foods):
        print("官网数据存在重复 id", file=sys.stderr)
        return 1
    if len(repo_by_code) != len(repo_foods):
        print("仓库数据存在重复 foodCode", file=sys.stderr)
        return 1

    site_names = Counter(normalize_name(food["name"]) for food in site_foods)
    repo_names = Counter(normalize_name(food["foodName"]) for food in repo_foods)
    site_name_set = set(site_names)
    repo_name_set = set(repo_names)
    repo_name_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for repo_food in repo_foods:
        repo_name_index[normalize_name(repo_food["foodName"])].append(repo_food)
    site_name_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for site_food in site_foods:
        site_name_index[normalize_name(site_food["name"])].append(site_food)

    unique_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    ambiguous_rows: list[dict[str, Any]] = []
    for site_food in site_foods:
        normalized = normalize_name(site_food["name"])
        if normalized not in repo_name_set:
            continue
        if site_names[normalized] == 1 and repo_names[normalized] == 1:
            unique_pairs.append((site_food, repo_name_index[normalized][0]))
        else:
            candidates = repo_name_index[normalized]
            reasons = []
            if site_names[normalized] > 1:
                reasons.append("官网同名多条")
            if repo_names[normalized] > 1:
                reasons.append("仓库同名多条")
            ambiguous_rows.append(
                {
                    "site_id": site_food["id"],
                    "site_name": site_food["name"],
                    "site_category": site_food.get("category", ""),
                    "site_subcategory": site_food.get("subcategory", ""),
                    "reason": "；".join(reasons),
                    "repo_candidate_count": len(candidates),
                    "repo_candidates": "；".join(
                        f"{candidate['foodCode']} {candidate['foodName']}"
                        for candidate in candidates
                    ),
                }
            )

    unique_pairs.sort(key=lambda pair: int(pair[0]["id"]))

    unmatched_site = [
        {
            "site_id": food["id"],
            "site_name": food["name"],
            "aliases": food.get("aliases", ""),
            "category": food.get("category", ""),
            "subcategory": food.get("subcategory", ""),
        }
        for food in site_foods
        if normalize_name(food["name"]) not in repo_name_set
    ]
    unmatched_repo = [
        {
            "foodCode": food["foodCode"],
            "foodName": food["foodName"],
            "englishName": food.get("englishName", ""),
            "category": food.get("category", ""),
        }
        for food in repo_foods
        if normalize_name(food["foodName"]) not in site_name_set
    ]
    # 字段映射与说明。
    field_mapping_rows: list[dict[str, Any]] = []
    for index, site_name in enumerate(site_field_order, start=1):
        meta = site_field_meta.get(site_name, {})
        units = site_unit_counts.get(site_name, Counter())
        site_unit = next(iter(units)) if len(units) == 1 else "|".join(sorted(units))
        if site_name in COMMON_SITE_NAMES:
            repo_field = COMMON_FIELD_MAP[COMMON_SITE_NAMES.index(site_name)][1]
            relation = "common"
            note = ""
            if site_name == "α-TE":
                note = "官网 α-TE 对应仓库 vitaminETotal"
            elif site_name == "总膳食纤维(Dietary fiber)":
                note = "官网为总膳食纤维，仓库字段名为 dietaryFiber"
            field_mapping_rows.append(
                {
                    "relation": relation,
                    "site_field": site_name,
                    "site_field_cn": meta.get("name_cn", ""),
                    "site_field_en": meta.get("name_en", ""),
                    "site_unit": site_unit,
                    "repo_field": repo_field,
                    "repo_label": REPO_LABELS.get(repo_field, ""),
                    "repo_unit": REPO_UNITS.get(repo_field, ""),
                    "note": note,
                }
            )
        else:
            field_mapping_rows.append(
                {
                    "relation": "site_only",
                    "site_field": site_name,
                    "site_field_cn": meta.get("name_cn", ""),
                    "site_field_en": meta.get("name_en", ""),
                    "site_unit": site_unit,
                    "repo_field": "",
                    "repo_label": "",
                    "repo_unit": "",
                    "note": "仓库 fixed_en 没有该字段",
                }
            )
    for repo_field in REPO_ONLY_NUMERIC_FIELDS:
        field_mapping_rows.append(
            {
                "relation": "repo_only",
                "site_field": "",
                "site_field_cn": "",
                "site_field_en": "",
                "site_unit": "",
                "repo_field": repo_field,
                "repo_label": REPO_LABELS.get(repo_field, ""),
                "repo_unit": REPO_UNITS.get(repo_field, ""),
                "note": "官网没有该字段",
            }
        )
    for repo_field in ["category"] + REPO_METADATA_FIELDS:
        field_mapping_rows.append(
            {
                "relation": "metadata",
                "site_field": "",
                "site_field_cn": "",
                "site_field_en": "",
                "site_unit": "",
                "repo_field": repo_field,
                "repo_label": REPO_LABELS.get(repo_field, ""),
                "repo_unit": "",
                "note": "标识/分类字段，不参与数值对比",
            }
        )
    write_csv(
        out / "field_mapping.csv",
        [
            "relation",
            "site_field",
            "site_field_cn",
            "site_field_en",
            "site_unit",
            "repo_field",
            "repo_label",
            "repo_unit",
            "note",
        ],
        field_mapping_rows,
    )

    common_field_notes = {row["site_field"]: row["note"] for row in field_mapping_rows if row["relation"] == "common"}

    reason_counter: Counter[str] = Counter()
    per_field: list[dict[str, Any]] = []
    field_stats: dict[str, dict[str, Any]] = {}
    for site_name, repo_field in COMMON_FIELD_MAP:
        meta = site_field_meta.get(site_name, {})
        units = site_unit_counts.get(site_name, Counter())
        site_unit = next(iter(units)) if len(units) == 1 else "|".join(sorted(units))
        field_stats[site_name] = {
            "site_field": site_name,
            "site_field_cn": meta.get("name_cn", ""),
            "site_unit": site_unit,
            "repo_field": repo_field,
            "repo_label": REPO_LABELS.get(repo_field, ""),
            "repo_unit": REPO_UNITS.get(repo_field, ""),
            "cells": 0,
            "equal": 0,
            "different": 0,
            "numeric_cells": 0,
            "numeric_equal": 0,
            "numeric_different": 0,
            "reasons": Counter(),
        }

    field_comparison_rows: list[dict[str, Any]] = []
    match_rows: list[dict[str, Any]] = []
    difference_rows: list[dict[str, Any]] = []
    examples: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: {"numeric": [], "other": []})
    fully_equal_foods: list[dict[str, Any]] = []
    difference_distribution: Counter[int] = Counter()
    numeric_energy_diffs: list[float] = []

    for site_food, repo_food in unique_pairs:
        site_nutrients = {nutrient["name"]: nutrient for nutrient in site_food.get("nutrients") or []}
        per_food_equal = 0
        per_food_different = 0
        per_food_numeric_cells = 0
        per_food_numeric_different = 0
        for site_name, repo_field in COMMON_FIELD_MAP:
            site_value = site_nutrients.get(site_name, {}).get("value_raw", "") or ""
            repo_value = repo_food.get(repo_field, "") or ""
            site_token = tokenize(str(site_value), site=True)
            repo_token = tokenize(str(repo_value), site=False)
            equal, reason = compare_tokens(site_token, repo_token)
            stats = field_stats[site_name]
            stats["cells"] += 1
            stats["reasons"][reason] += 1
            if reason in ("numeric_equal", "numeric_different"):
                stats["numeric_cells"] += 1
                if reason == "numeric_equal":
                    stats["numeric_equal"] += 1
                else:
                    stats["numeric_different"] += 1
            if equal:
                stats["equal"] += 1
                per_food_equal += 1
            else:
                stats["different"] += 1
                per_food_different += 1
                difference_rows.append(
                    {
                        "site_id": site_food["id"],
                        "site_name": site_food["name"],
                        "site_category": site_food.get("category", ""),
                        "site_subcategory": site_food.get("subcategory", ""),
                        "repo_foodCode": repo_food["foodCode"],
                        "repo_name": repo_food["foodName"],
                        "repo_category": repo_food.get("category", ""),
                        "site_field": site_name,
                        "site_field_cn": stats["site_field_cn"],
                        "site_unit": stats["site_unit"],
                        "repo_field": repo_field,
                        "repo_field_label": stats["repo_label"],
                        "repo_unit": stats["repo_unit"],
                        "site_value": site_value,
                        "repo_value": repo_value,
                        "site_number": site_token.get("number_text", ""),
                        "repo_number": repo_token.get("number_text", ""),
                        "reason": reason,
                    }
                )
                bucket = "numeric" if reason == "numeric_different" else "other"
                if len(examples[site_name][bucket]) < 3:
                    examples[site_name][bucket].append(
                        {
                            "site_name": site_food["name"],
                            "repo_foodCode": repo_food["foodCode"],
                            "site_value": site_value,
                            "repo_value": repo_value,
                        }
                    )
            if site_token["kind"] == "num" and repo_token["kind"] == "num":
                per_food_numeric_cells += 1
            if reason == "numeric_different":
                per_food_numeric_different += 1
                if site_name == "能量(Energy)":
                    left = site_token["number"]
                    right = repo_token["number"]
                    numeric_energy_diffs.append(abs(left - right) / abs(right) if right else 0.0)
            reason_counter[reason] += 1
            field_comparison_rows.append(
                {
                    "site_id": site_food["id"],
                    "site_name": site_food["name"],
                    "site_category": site_food.get("category", ""),
                    "site_subcategory": site_food.get("subcategory", ""),
                    "repo_foodCode": repo_food["foodCode"],
                    "repo_name": repo_food["foodName"],
                    "repo_category": repo_food.get("category", ""),
                    "site_field": site_name,
                    "site_field_cn": stats["site_field_cn"],
                    "site_unit": stats["site_unit"],
                    "repo_field": repo_field,
                    "repo_field_label": stats["repo_label"],
                    "repo_unit": stats["repo_unit"],
                    "site_value": site_value,
                    "repo_value": repo_value,
                    "equal": "true" if equal else "false",
                    "reason": reason,
                }
            )
        difference_distribution[per_food_different] += 1
        match_rows.append(
            {
                "site_id": site_food["id"],
                "site_name": site_food["name"],
                "site_category": site_food.get("category", ""),
                "site_subcategory": site_food.get("subcategory", ""),
                "repo_foodCode": repo_food["foodCode"],
                "repo_name": repo_food["foodName"],
                "repo_category": repo_food.get("category", ""),
                "common_fields": len(COMMON_FIELD_MAP),
                "equal_fields": per_food_equal,
                "different_fields": per_food_different,
                "numeric_cells": per_food_numeric_cells,
                "numeric_different": per_food_numeric_different,
                "fully_equal": "true" if per_food_different == 0 else "false",
            }
        )
        if per_food_different == 0:
            fully_equal_foods.append(
                {
                    "site_id": site_food["id"],
                    "site_name": site_food["name"],
                    "repo_foodCode": repo_food["foodCode"],
                    "repo_name": repo_food["foodName"],
                }
            )

    cells_total = sum(stats["cells"] for stats in field_stats.values())
    cells_equal = sum(stats["equal"] for stats in field_stats.values())
    cells_different = sum(stats["different"] for stats in field_stats.values())
    numeric_cells = sum(stats["numeric_cells"] for stats in field_stats.values())
    numeric_equal = sum(stats["numeric_equal"] for stats in field_stats.values())
    numeric_different = sum(stats["numeric_different"] for stats in field_stats.values())
    for stats in field_stats.values():
        per_field.append(
            {
                **{key: value for key, value in stats.items() if key != "reasons"},
                "reasons": dict(stats["reasons"]),
                "equal_rate": round(stats["equal"] / stats["cells"], 6) if stats["cells"] else None,
                "numeric_difference_rate": (
                    round(stats["numeric_different"] / stats["numeric_cells"], 6)
                    if stats["numeric_cells"]
                    else None
                ),
            }
        )

    write_csv(
        out / "food_matches.csv",
        [
            "site_id",
            "site_name",
            "site_category",
            "site_subcategory",
            "repo_foodCode",
            "repo_name",
            "repo_category",
            "common_fields",
            "equal_fields",
            "different_fields",
            "numeric_cells",
            "numeric_different",
            "fully_equal",
        ],
        match_rows,
    )
    write_csv(
        out / "field_comparisons.csv",
        [
            "site_id",
            "site_name",
            "site_category",
            "site_subcategory",
            "repo_foodCode",
            "repo_name",
            "repo_category",
            "site_field",
            "site_field_cn",
            "site_unit",
            "repo_field",
            "repo_field_label",
            "repo_unit",
            "site_value",
            "repo_value",
            "equal",
            "reason",
        ],
        field_comparison_rows,
    )
    write_csv(
        out / "differences.csv",
        [
            "site_id",
            "site_name",
            "site_category",
            "site_subcategory",
            "repo_foodCode",
            "repo_name",
            "repo_category",
            "site_field",
            "site_field_cn",
            "site_unit",
            "repo_field",
            "repo_field_label",
            "repo_unit",
            "site_value",
            "repo_value",
            "site_number",
            "repo_number",
            "reason",
        ],
        difference_rows,
    )
    write_csv(
        out / "ambiguous_matches.csv",
        [
            "site_id",
            "site_name",
            "site_category",
            "site_subcategory",
            "reason",
            "repo_candidate_count",
            "repo_candidates",
        ],
        ambiguous_rows,
    )
    write_csv(
        out / "unmatched_site_foods.csv",
        ["site_id", "site_name", "aliases", "category", "subcategory"],
        unmatched_site,
    )
    write_csv(
        out / "unmatched_repo_foods.csv",
        ["foodCode", "foodName", "englishName", "category"],
        unmatched_repo,
    )

    site_payload_count = int(site_payload.get("count", len(site_foods)))
    repo_payload_count = int(repo_payload.get("count", len(repo_foods)))
    summary = {
        "generated_at": now_iso(),
        "sources": {
            "site": {
                "url": SITE_URL,
                "file": display_path(args.site),
                "generated_at": site_payload.get("generated_at"),
                "count": site_payload_count,
            },
            "repo": {
                "url": REPO_URL,
                "file": display_path(args.repo),
                "generated_at": repo_payload.get("generated_at"),
                "count": repo_payload_count,
                "snapshot": repo_payload.get("source", {}),
            },
        },
        "matching": {
            "normalization": "NFKC 全半角统一，去除空白和间隔号；严格同名匹配，不强行匹配名称变体",
            "site_records": len(site_foods),
            "repo_records": len(repo_foods),
            "site_items_with_same_name_repo": sum(
                1 for site_food in site_foods if normalize_name(site_food["name"]) in repo_name_set
            ),
            "repo_items_with_same_name_site": sum(
                1 for repo_food in repo_foods if normalize_name(repo_food["foodName"]) in site_name_set
            ),
            "unique_pairs": len(unique_pairs),
            "ambiguous_site_items": len(ambiguous_rows),
            "unmatched_site_items": len(unmatched_site),
            "unmatched_repo_items": len(unmatched_repo),
        },
        "fields": {
            "site_numeric_fields": len(site_field_order),
            "common_fields": len(COMMON_FIELD_MAP),
            "site_only_fields": SITE_ONLY_FIELDS,
            "repo_only_numeric_fields": REPO_ONLY_NUMERIC_FIELDS,
            "repo_metadata_fields": REPO_METADATA_FIELDS,
        },
        "cells": {
            "total": cells_total,
            "equal": cells_equal,
            "different": cells_different,
            "equal_rate": round(cells_equal / cells_total, 6) if cells_total else None,
            "different_rate": round(cells_different / cells_total, 6) if cells_total else None,
            "numeric_total": numeric_cells,
            "numeric_equal": numeric_equal,
            "numeric_different": numeric_different,
            "numeric_difference_rate": (
                round(numeric_different / numeric_cells, 6) if numeric_cells else None
            ),
            "reasons": dict(reason_counter),
        },
        "foods": {
            "fully_equal": len(fully_equal_foods),
            "fully_equal_foods": fully_equal_foods,
            "difference_field_count_distribution": {
                str(key): value for key, value in sorted(difference_distribution.items())
            },
        },
        "energy": {
            "numeric_different_count": len(numeric_energy_diffs),
            "median_relative_difference": (
                round(sorted(numeric_energy_diffs)[len(numeric_energy_diffs) // 2], 6)
                if numeric_energy_diffs
                else None
            ),
        },
        "per_field": per_field,
        "examples": {
            field: {
                "numeric": values["numeric"],
                "other": values["other"],
            }
            for field, values in examples.items()
        },
    }
    write_json(out / "summary.json", summary)

    # 生成 Markdown 报告。
    def pct(value: float | None) -> str:
        return "—" if value is None else f"{value:.2%}"

    def find_example_pair(site_name: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        for site_food, repo_food in unique_pairs:
            if site_food["name"] == site_name:
                return site_food, repo_food
        return None

    wheat_pair = find_example_pair("小麦粉(标准粉)")
    liver_pair = find_example_pair("猪肝")
    report_lines: list[str] = []
    report_lines.append("# 官网详情页 vs GitHub 第 6 版数据差异报告")
    report_lines.append("")
    report_lines.append(f"- 生成时间：{summary['generated_at']}")
    report_lines.append(f"- 官网数据：{SITE_URL}（{len(site_foods)} 条，抓取时间 {site_payload.get('generated_at', '未知')}）")
    report_lines.append(f"- 仓库数据：{REPO_URL}（{len(repo_foods)} 条，commit `{repo_payload.get('source', {}).get('commit', '未知')}`）")
    report_lines.append("- 官网数据来源：官网详情页，包含 31 项营养指标、同类排名、同类均值、含量水平等。")
    report_lines.append("- 仓库数据来源：`json_data_v3_20260825_qwen38max_kimi_k3_fixed_en`。")
    report_lines.append("")
    report_lines.append("## 结论")
    report_lines.append("")
    report_lines.append(
        f"两者不是同一份数据。即使只取两侧都只有唯一同名记录的 {len(unique_pairs)} 对食物，"
        f"26 个共有字段的 {cells_total} 个单元格中仍有 {cells_different} 个不一致"
        f"（{pct(summary['cells']['different_rate'])}）；"
        f"其中两侧都是数值的 {numeric_cells} 个单元格中，{numeric_different} 个数值不同"
        f"（{pct(summary['cells']['numeric_difference_rate'])}）。"
        f"26 个共有字段全部一致的只有 {len(fully_equal_foods)} 对。"
    )
    report_lines.append("")
    report_lines.append("## 一、匹配情况")
    report_lines.append("")
    report_lines.append("| 项目 | 数量 |")
    report_lines.append("|---|---:|")
    report_lines.append(f"| 官网食物总数 | {len(site_foods)} |")
    report_lines.append(f"| 仓库食物总数 | {len(repo_foods)} |")
    report_lines.append(f"| 官网能在仓库找到同名 | {summary['matching']['site_items_with_same_name_repo']} |")
    report_lines.append(f"| 仓库能在官网找到同名 | {summary['matching']['repo_items_with_same_name_site']} |")
    report_lines.append(f"| 两侧唯一同名的无歧义配对 | {len(unique_pairs)} |")
    report_lines.append(f"| 有同名但存在多条、未强行比较的官网记录 | {len(ambiguous_rows)} |")
    report_lines.append(f"| 官网未找到同名记录 | {len(unmatched_site)} |")
    report_lines.append(f"| 仓库未找到同名记录 | {len(unmatched_repo)} |")
    report_lines.append("")
    report_lines.append(
        "名称匹配只做全半角统一、去空白和间隔号，再严格比较名称；"
        "没有把“均值/代表值”、括号中别名不同等名称变体强行配对，避免把不同食物错配。"
        "未匹配不代表一定是不同食物，只代表名称不能严格对应。"
    )
    report_lines.append("")
    report_lines.append("## 二、单元格对比")
    report_lines.append("")
    report_lines.append("| 指标 | 数量 | 占比 |")
    report_lines.append("|---|---:|---:|")
    report_lines.append(f"| 共有字段总单元格数 | {cells_total} | 100% |")
    report_lines.append(f"| 完全一致 | {cells_equal} | {pct(summary['cells']['equal_rate'])} |")
    report_lines.append(f"| 不一致 | {cells_different} | {pct(summary['cells']['different_rate'])} |")
    report_lines.append(f"| 两侧均为数值 | {numeric_cells} | — |")
    report_lines.append(
        f"| 两侧均为数值但数值不同 | {numeric_different} | {pct(summary['cells']['numeric_difference_rate'])} |"
    )
    report_lines.append("")
    report_lines.append(
        "“完全一致”包括：数值在容差内相等，以及两侧都是相同的空值或相同的 Tr/— 等标记。"
    )
    report_lines.append("")
    report_lines.append("### 对比结果分类（reason）")
    report_lines.append("")
    report_lines.append("| 原因 | 一致性 | 数量 |")
    report_lines.append("|---|---|---:|")
    equal_reasons = {"numeric_equal", "both_empty", "both_marker_equal"}
    for reason, count in reason_counter.most_common():
        report_lines.append(
            f"| `{reason}` | {'一致' if reason in equal_reasons else '不一致'} | {count} |"
        )
    report_lines.append("")
    report_lines.append("## 三、逐字段对比")
    report_lines.append("")
    report_lines.append("| 官网字段 | 官网单位 | 仓库字段 | 一致 | 不一致 | 两边都是数值时不同 |")
    report_lines.append("|---|---|---|---:|---:|---:|")
    for stats in per_field:
        report_lines.append(
            f"| {stats['site_field']} | {stats['site_unit']} | `{stats['repo_field']}` | "
            f"{stats['equal']} | {stats['different']} | {stats['numeric_different']}/{stats['numeric_cells']} |"
        )
    report_lines.append("")
    report_lines.append(
        "完整逐字段结果见 `per_field.csv`（也在 `summary.json` 的 `per_field` 中）。"
    )
    report_lines.append("")
    report_lines.append("## 四、典型例子")
    report_lines.append("")
    def site_label(site_name: str) -> str:
        return site_field_meta.get(site_name, {}).get("name_cn") or site_name

    if wheat_pair:
        site_food, repo_food = wheat_pair
        site_map = {nutrient["name"]: nutrient for nutrient in site_food["nutrients"]}
        report_lines.append(f"### {site_food['name']}（官网 id={site_food['id']}，仓库 foodCode={repo_food['foodCode']}）")
        report_lines.append("")
        report_lines.append("| 字段 | 官网 | 仓库 | 差异 |")
        report_lines.append("|---|---:|---:|---|")
        for site_name in ["水分(Water)", "能量(Energy)", "蛋白质(Protein)", "脂肪(Fat)", "铁(Fe)", "锌(Zn)", "硒(Se)"]:
            repo_field = COMMON_FIELD_MAP[COMMON_SITE_NAMES.index(site_name)][1]
            site_value = site_map.get(site_name, {}).get("value_raw", "")
            repo_value = repo_food.get(repo_field, "")
            report_lines.append(f"| {site_label(site_name)} | {site_value} | {repo_value} | 见 `differences.csv` |")
    else:
        report_lines.append("未找到“小麦粉(标准粉)”的无歧义同名配对。")
    report_lines.append("")
    if liver_pair:
        site_food, repo_food = liver_pair
        site_map = {nutrient["name"]: nutrient for nutrient in site_food["nutrients"]}
        report_lines.append(
            f"另外，猪肝的胆固醇：官网 {site_map.get('胆固醇(Cholesterol)', {}).get('value_raw', '')}，"
            f"仓库 {repo_food.get('cholesterol', '')}（仓库文件不带单位）。"
        )
        report_lines.append("")
    report_lines.append("## 五、字段结构差异")
    report_lines.append("")
    report_lines.append(f"- 官网有而仓库没有的数值字段：{'、'.join(SITE_ONLY_FIELDS)}")
    report_lines.append(f"- 仓库有而官网没有的数值字段：{'、'.join(REPO_ONLY_NUMERIC_FIELDS)}")
    report_lines.append(f"- 仓库额外的标识字段：foodCode、englishName、remark、category")
    report_lines.append("- 完整字段对照见 `field_mapping.csv`。")
    report_lines.append("")
    report_lines.append("## 六、说明与限制")
    report_lines.append("")
    report_lines.append("- 官网数据抓取完成后，已逐条核对详情页营养值与列表接口返回的 31 项数值一致（见官网 `scrape_report.json`）。")
    report_lines.append("- 仓库数据由图片经视觉模型识别、双模型交叉校验和人工校正得到，README 提示仍不保证绝对无误。")
    report_lines.append("- 仓库 README 说明原书中 68 条野生蔬菜的能量 kcal/kJ 标反，fixed 版做了修正；本次对比使用仓库推荐的 fixed_en 增强版。")
    report_lines.append("- 仓库 README 明确排除了婴幼儿食品分类；官网包含 59 条婴幼儿食品。")
    report_lines.append("- 官网声明数据未经允许不得用于商业目的；仓库 README 也说明版权归原作者所有，仅用于个人学习研究。")
    report_lines.append("")
    report_lines.append("## 输出文件")
    report_lines.append("")
    report_lines.append("- `summary.json`：完整统计结果")
    report_lines.append(f"- `food_matches.csv`：{len(unique_pairs)} 对无歧义同名食物的配对及逐条差异统计")
    report_lines.append("- `differences.csv`：全部不一致单元格（可直接筛选）")
    report_lines.append(f"- `field_comparisons.csv`：全部 26×{len(unique_pairs)} 个单元格的对比")
    report_lines.append("- `per_field.csv`：逐字段统计")
    report_lines.append("- `field_mapping.csv`：官网字段与仓库字段对照")
    report_lines.append("- `ambiguous_matches.csv`：同名多条、未强行比较的记录")
    report_lines.append("- `unmatched_site_foods.csv`：官网未匹配食物")
    report_lines.append("- `unmatched_repo_foods.csv`：仓库未匹配食物")
    report_lines.append("- `difference_examples.csv`：每个字段的示例差异")
    report_lines.append("")
    (out / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    write_csv(
        out / "per_field.csv",
        [
            "site_field",
            "site_field_cn",
            "site_unit",
            "repo_field",
            "repo_label",
            "repo_unit",
            "cells",
            "equal",
            "different",
            "numeric_cells",
            "numeric_equal",
            "numeric_different",
            "equal_rate",
            "numeric_difference_rate",
        ],
        per_field,
    )
    write_csv(
        out / "difference_examples.csv",
        ["site_field", "kind", "site_name", "repo_foodCode", "site_value", "repo_value"],
        [
            {
                "site_field": field,
                "kind": kind,
                **example,
            }
            for field, buckets in examples.items()
            for kind, rows in buckets.items()
            for example in rows
        ],
    )

    print(
        f"对比完成：{len(unique_pairs)} 对无歧义同名；"
        f"{cells_total} 个单元格中 {cells_different} 个不同；"
        f"报告已写入 {out / 'report.md'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
