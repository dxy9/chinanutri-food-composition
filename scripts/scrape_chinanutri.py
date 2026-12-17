#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取 https://nlc.chinanutri.cn/fq/ 的全部食物详情页数据。

程序只使用 Python 标准库，不需要安装第三方包。

抓取流程：
1. 调用网站的食物列表接口，拿到全部食物 ID 和列表页数据；
2. 逐个抓取 foodinfo/<id>.html 详情页，解析分类、别名、营养表、
   同类排名、同类均值、含量水平、备注等全部字段；
3. 断点续跑：已成功写入 foods.jsonl 的食物不会重复抓取；
4. 导出 JSON / CSV，并输出校验报告。

注意：网站声明数据未经中国疾病预防控制中心营养与健康所允许，
不得用于商业目的。本程序仅用于个人学习研究，请控制抓取频率。
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any, Iterable, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import HTTPCookieProcessor, Request, build_opener


BASE_URL = "https://nlc.chinanutri.cn/fq/"
LIST_API_URL = urljoin(BASE_URL, "FoodInfoQueryAction!queryFoodInfoList.do")
LIST_REFERER = urljoin(BASE_URL, "foodlist_0_0_0_0_0_1.htm")
DETAIL_URL_TEMPLATE = BASE_URL + "foodinfo/{food_id}.html"
USER_AGENT = "ChinanutriFQScraper/1.0 (personal research; Python stdlib)"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = PROJECT_ROOT / "data" / "site"

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

WS_RE = re.compile(r"\s+")
NUMBER_UNIT_RE = re.compile(r"^(?P<number>[<>]?\d+(?:\.\d+)?)\s*(?P<unit>[^\d\s]+)?$")
NAME_RE = re.compile(r"^(.*?)[（(]\s*([^()（）]*?)\s*[)）]\s*$")

PRINT_LOCK = threading.Lock()
WRITE_LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(message: str) -> None:
    with PRINT_LOCK:
        print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def clean_text(value: str | None) -> str:
    return WS_RE.sub(" ", (value or "").replace("\xa0", " ")).strip()


# ---------------------------------------------------------------------------
# 极简 HTML DOM（只用标准库，避免安装 bs4/lxml）
# ---------------------------------------------------------------------------


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict[str, str] | None = None, parent: "Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list["Node | str"] = []
        self.parent = parent

    def attr(self, name: str, default: str = "") -> str:
        value = self.attrs.get(name)
        return default if value is None else value

    def classes(self) -> list[str]:
        return self.attr("class").split()

    def has_class(self, class_name: str) -> bool:
        return class_name in self.classes()

    def element_children(self) -> list["Node"]:
        return [child for child in self.children if isinstance(child, Node)]

    def iter_descendants(self) -> Iterator["Node"]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.iter_descendants()

    def find_all(self, tag: str | None = None, class_: str | None = None, id_: str | None = None) -> list["Node"]:
        matches: list[Node] = []
        for node in self.iter_descendants():
            if tag is not None and node.tag != tag:
                continue
            if class_ is not None and not node.has_class(class_):
                continue
            if id_ is not None and node.attr("id") != id_:
                continue
            matches.append(node)
        return matches

    def find(self, tag: str | None = None, class_: str | None = None, id_: str | None = None) -> "Node | None":
        for node in self.iter_descendants():
            if tag is not None and node.tag != tag:
                continue
            if class_ is not None and not node.has_class(class_):
                continue
            if id_ is not None and node.attr("id") != id_:
                continue
            return node
        return None

    def text(self) -> str:
        parts: list[str] = []

        def walk(node: "Node") -> None:
            for child in node.children:
                if isinstance(child, str):
                    parts.append(child)
                else:
                    walk(child)

        walk(self)
        return "".join(parts)


class DOMBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack: list[Node] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        parent = self.stack[-1]
        node = Node(tag, {key: value or "" for key, value in attrs}, parent)
        parent.children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        parent = self.stack[-1]
        node = Node(tag, {key: value or "" for key, value in attrs}, parent)
        parent.children.append(node)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if data:
            self.stack[-1].children.append(data)


def parse_html(html: str) -> Node:
    builder = DOMBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


# ---------------------------------------------------------------------------
# 网络请求
# ---------------------------------------------------------------------------


class ScrapeError(RuntimeError):
    pass


class DetailParseError(ScrapeError):
    pass


class HttpClient:
    """线程安全的抓取客户端：每线程独立 cookie/连接，可配置限速和重试。"""

    def __init__(self, *, delay: float, timeout: float, retries: int):
        self.delay = max(0.0, delay)
        self.timeout = timeout
        self.retries = max(0, retries)
        self._tls = threading.local()

    def _get_opener(self):
        opener = getattr(self._tls, "opener", None)
        if opener is None:
            opener = build_opener(HTTPCookieProcessor(CookieJar()))
            self._tls.opener = opener
            self._tls.last_started = 0.0
        return opener

    def _throttle(self) -> None:
        tls = self._tls
        elapsed = time.monotonic() - getattr(tls, "last_started", 0.0)
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        tls.last_started = time.monotonic()

    def fetch(
        self,
        url: str,
        *,
        data: bytes | dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        retries: int | None = None,
        timeout: float | None = None,
    ) -> bytes:
        max_retries = self.retries if retries is None else max(0, retries)
        request_timeout = self.timeout if timeout is None else timeout
        payload: bytes | None
        if isinstance(data, dict):
            payload = urlencode(data).encode("utf-8")
        else:
            payload = data

        base_headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        }
        if payload is not None:
            base_headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        if headers:
            base_headers.update(headers)

        last_error = "unknown error"
        for attempt in range(max_retries + 1):
            self._throttle()
            request = Request(
                url,
                data=payload,
                headers=base_headers,
                method="POST" if payload is not None else "GET",
            )
            try:
                with self._get_opener().open(request, timeout=request_timeout) as response:
                    body = response.read()
                    if response.status != 200:
                        raise ScrapeError(f"HTTP {response.status} for {url}")
                    return body
            except HTTPError as exc:
                last_error = f"HTTP {exc.code} for {url}"
                if exc.code in (400, 401, 403, 404, 410):
                    raise ScrapeError(last_error) from exc
                if exc.code not in (408, 425, 429, 500, 502, 503, 504):
                    raise ScrapeError(last_error) from exc
            except (URLError, TimeoutError, ConnectionError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc} for {url}"

            if attempt < max_retries:
                backoff = random.uniform(1.2, 2.5) * (2**attempt)
                time.sleep(backoff)

        raise ScrapeError(f"请求失败（已重试 {max_retries} 次）：{last_error}")


# ---------------------------------------------------------------------------
# 列表接口
# ---------------------------------------------------------------------------


def _list_page(client: HttpClient, page: int) -> dict[str, Any]:
    body = client.fetch(
        LIST_API_URL,
        data={
            "categoryOne": 0,
            "categoryTwo": 0,
            "foodName": 0,
            "pageNum": page,
            "field": 0,
            "flag": 0,
        },
        headers={
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Referer": LIST_REFERER,
        },
    )
    text = body.decode("utf-8-sig", errors="replace").strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        preview = clean_text(text[:200])
        raise ScrapeError(f"列表接口返回的不是 JSON（page={page}）：{preview!r}") from exc
    if not isinstance(payload, dict) or "list" not in payload:
        raise ScrapeError(f"列表接口返回结构异常（page={page}）")
    return payload


def fetch_food_ids(client: HttpClient, list_workers: int) -> dict[str, Any]:
    log("调用食物列表接口获取全部食物 ID……")
    first = _list_page(client, 1)
    total_pages = int(first.get("totalPages") or 0)
    if total_pages < 1:
        raise ScrapeError("列表接口没有返回 totalPages")
    rows_by_page: dict[int, list[list[Any]]] = {1: list(first.get("list") or [])}
    if total_pages > 1:
        with ThreadPoolExecutor(max_workers=max(1, list_workers)) as executor:
            futures = {
                executor.submit(_list_page, client, page): page
                for page in range(2, total_pages + 1)
            }
            completed = 0
            for future in as_completed(futures):
                page = futures[future]
                payload = future.result()
                rows_by_page[page] = list(payload.get("list") or [])
                completed += 1
                if completed % 25 == 0 or completed == len(futures):
                    log(f"  列表页 {completed}/{len(futures)} 已完成")

    rows: list[list[Any]] = []
    for page in range(1, total_pages + 1):
        page_rows = rows_by_page.get(page) or []
        if not page_rows:
            raise ScrapeError(f"列表第 {page} 页为空页（totalPages={total_pages}）")
        rows.extend(page_rows)

    items: list[dict[str, Any]] = []
    seen: dict[int, int] = {}
    duplicates: list[int] = []
    field_count_distribution: Counter[int] = Counter()
    value_count_distribution: Counter[int] = Counter()
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            continue
        try:
            food_id = int(row[0])
        except (TypeError, ValueError):
            continue
        field_count_distribution[len(row)] += 1
        if food_id in seen:
            duplicates.append(food_id)
            continue
        seen[food_id] = 1
        values = [str(value or "").strip() for value in row[5:]]
        value_count_distribution[len(values)] += 1
        items.append(
            {
                "id": food_id,
                "list_name": clean_text(str(row[2] or "")),
                "aliases": clean_text(str(row[3] or "")),
                "english_name": clean_text(str(row[4] or "")),
                "image": clean_text(str(row[1] or "")),
                "list_values": values,
                "raw_field_count": len(row),
            }
        )
    items.sort(key=lambda item: item["id"])
    return {
        "fetched_at": now_iso(),
        "source": LIST_API_URL,
        "query": {
            "categoryOne": 0,
            "categoryTwo": 0,
            "foodName": 0,
            "field": 0,
            "flag": 0,
        },
        "total_pages": total_pages,
        "rows_per_page": len(first.get("list") or []),
        "row_count": len(rows),
        "total_items": len(items),
        "duplicate_ids": duplicates,
        "field_count_distribution": {str(key): value for key, value in field_count_distribution.items()},
        "value_count_distribution": {str(key): value for key, value in value_count_distribution.items()},
        "items": items,
    }


def load_ids_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log(f"无法读取缓存 {path}，将重新获取列表：{exc}")
        return None
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        log(f"缓存 {path} 为空或结构异常，将重新获取列表")
        return None
    return payload


# ---------------------------------------------------------------------------
# 详情页解析
# ---------------------------------------------------------------------------


def parse_number(value: str) -> tuple[str, float | None, str]:
    raw = clean_text(value)
    if not raw:
        return "", None, ""
    match = NUMBER_UNIT_RE.match(raw)
    if not match:
        return "", None, ""
    number = match.group("number")
    unit = (match.group("unit") or "").strip()
    try:
        numeric = float(number.lstrip("<>"))
    except ValueError:
        numeric = None
    return number, numeric, unit


def parse_level(td: Node | None) -> tuple[str, float | None]:
    if td is None:
        return "", None
    image = td.find("img")
    raw = clean_text(image.attr("alt")) if image is not None and image.attr("alt") else clean_text(td.text())
    percent = None
    if raw.endswith("%"):
        try:
            percent = float(raw[:-1])
        except ValueError:
            percent = None
    return raw, percent


def split_nutrient_name(raw_name: str) -> tuple[str, str]:
    match = NAME_RE.match(raw_name)
    if match:
        return clean_text(match.group(1)), clean_text(match.group(2))
    return raw_name, ""


def category_from_label(text: str) -> str:
    match = re.match(r"^食物类\s*[:：]\s*(.*)$", text)
    return clean_text(match.group(1)) if match else ""


def subcategory_from_label(text: str) -> str:
    match = re.match(r"^亚\s*类\s*[:：]\s*(.*)$", text)
    return clean_text(match.group(1)) if match else ""


def parse_detail(html: str, food_id: int, source_url: str, list_info: dict[str, Any] | None) -> dict[str, Any]:
    doc = parse_html(html)
    intro = doc.find("div", class_="food_introduce_top")
    if intro is None:
        title = clean_text(doc.find("title").text()) if doc.find("title") is not None else ""
        raise DetailParseError(f"未找到食物介绍区域（可能被风控或页面结构变化），title={title!r}")

    name = ""
    for heading in intro.find_all("h1"):
        candidate = clean_text(heading.text())
        if candidate:
            name = candidate
            break
    if not name:
        raise DetailParseError("未找到食物名称 h1")

    category = ""
    subcategory = ""
    for span in intro.find_all("span", class_="bieming"):
        text = clean_text(span.text())
        category = category or category_from_label(text)
        subcategory = subcategory or subcategory_from_label(text)

    breadcrumb = doc.find("ol", class_="breadcrumb")
    if breadcrumb is not None:
        crumbs = [clean_text(li.text()) for li in breadcrumb.find_all("li")]
        if not category and len(crumbs) >= 4:
            category = crumbs[2]
        if not subcategory and len(crumbs) >= 5:
            subcategory = crumbs[3]

    statement_node = intro.find("div", class_="statement")
    statement = clean_text(statement_node.text()) if statement_node is not None else ""
    intro_texts: list[str] = []
    for paragraph in intro.find_all("p"):
        text = clean_text(paragraph.text())
        if text and text != statement and not text.startswith("声明："):
            intro_texts.append(text)

    table_box = doc.find("div", class_="nutrition_table_box")
    table = table_box.find("table") if table_box is not None else None
    if table is None:
        raise DetailParseError("未找到营养成分表")
    serving = ""
    if table_box is not None:
        serving_node = table_box.find("p")
        serving = clean_text(serving_node.text()) if serving_node is not None else ""
    note = ""
    if table_box is not None:
        note_node = table_box.find("h3")
        note = clean_text(note_node.text()) if note_node is not None else ""

    nutrients: list[dict[str, Any]] = []
    group = ""
    for row in table.find_all("tr"):
        cells = [cell for cell in row.element_children() if cell.tag == "td"]
        if not cells:
            continue
        cell_texts = [clean_text(cell.text()) for cell in cells]
        if any(text in ("类型", "项目") for text in cell_texts):
            continue

        group_here: str | None = None
        remaining: list[Node] = []
        for cell in cells:
            group_node = cell.find("div", class_="susu")
            if group_node is not None:
                group_here = clean_text(group_node.text())
            else:
                remaining.append(cell)
        if group_here:
            group = group_here
        if not remaining:
            continue

        name_cell = next((cell for cell in remaining if cell.has_class("td_left")), None)
        if name_cell is None:
            continue
        raw_name = clean_text(name_cell.text())
        if not raw_name:
            continue
        value_cells = [cell for cell in remaining if cell is not name_cell]
        value_raw = clean_text(value_cells[0].text()) if len(value_cells) > 0 else ""
        rank_raw = clean_text(value_cells[1].text()) if len(value_cells) > 1 else ""
        class_mean_raw = clean_text(value_cells[2].text()) if len(value_cells) > 2 else ""
        level_raw, level_pct = parse_level(value_cells[3] if len(value_cells) > 3 else None)

        value_number, value_num, unit = parse_number(value_raw)
        mean_number, mean_num, _mean_unit = parse_number(class_mean_raw)
        name_cn, name_en = split_nutrient_name(raw_name)
        rank_num = int(rank_raw) if re.fullmatch(r"\d+", rank_raw) else None
        nutrients.append(
            {
                "group": group,
                "name": raw_name,
                "name_cn": name_cn,
                "name_en": name_en,
                "value_raw": value_raw,
                "value_number": value_number,
                "value_num": value_num,
                "unit": unit,
                "rank": rank_raw,
                "rank_num": rank_num,
                "class_mean": class_mean_raw,
                "class_mean_number": mean_number,
                "class_mean_num": mean_num,
                "level": level_raw,
                "level_pct": level_pct,
            }
        )
    if not nutrients:
        raise DetailParseError("营养成分表解析结果为空")

    image_url: str | None = None
    big_image = doc.find("img", id_="bigImg")
    if big_image is not None:
        source = big_image.attr("src")
        if source and "imgNone" not in source:
            image_url = urljoin(source_url, source)

    gallery: list[str] = []
    preview = doc.find("div", id_="preview")
    if preview is not None:
        for image in preview.find_all("img"):
            for attribute in ("jqimg", "src"):
                source = image.attr(attribute)
                if source and "imgNone" not in source:
                    absolute = urljoin(source_url, source)
                    if absolute not in gallery:
                        gallery.append(absolute)

    page_id_node = doc.find("input", id_="foodID")
    page_food_id = clean_text(page_id_node.attr("value")) if page_id_node is not None else ""

    thumbnail_url: str | None = None
    if list_info:
        image_name = clean_text(str(list_info.get("image") or "")).split(",")[0].strip()
        if image_name:
            thumbnail_url = urljoin(BASE_URL, "upload/images/small/" + image_name)

    return {
        "id": food_id,
        "name": name,
        "english_name": clean_text(str(list_info.get("english_name") or "")) if list_info else "",
        "aliases": clean_text(str(list_info.get("aliases") or "")) if list_info else "",
        "category": category,
        "subcategory": subcategory,
        "serving": serving,
        "statement": statement,
        "note": note,
        "intro_texts": intro_texts,
        "image_url": image_url,
        "thumbnail_url": thumbnail_url,
        "gallery": gallery,
        "page_food_id": page_food_id,
        "source_url": source_url,
        "scraped_at": now_iso(),
        "nutrients": nutrients,
    }


# ---------------------------------------------------------------------------
# 抓取详情
# ---------------------------------------------------------------------------


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    with WRITE_LOCK:
        with path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
            file.flush()


def read_jsonl_records(path: Path) -> tuple[list[dict[str, Any]], int]:
    records: dict[int, dict[str, Any]] = {}
    bad_lines = 0
    if not path.exists():
        return [], 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                food_id = int(record["id"])
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                bad_lines += 1
                continue
            records[food_id] = record
    return [records[food_id] for food_id in sorted(records)], bad_lines


def write_jsonl_records(path: Path, records: list[dict[str, Any]]) -> None:
    """把记录按 id 去重排序后原子写回，保证断点续跑文件也是干净的一行一条。"""
    unique: dict[int, dict[str, Any]] = {}
    for record in records:
        unique[int(record["id"])] = record
    temp_path = path.with_name(path.name + ".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        for food_id in sorted(unique):
            file.write(json.dumps(unique[food_id], ensure_ascii=False, separators=(",", ":")) + "\n")
    temp_path.replace(path)


def save_raw_html(raw_dir: Path, food_id: int, html: str) -> str:
    raw_dir.mkdir(parents=True, exist_ok=True)
    relative_path = Path("raw_html") / f"{food_id}.html.gz"
    output_path = raw_dir / f"{food_id}.html.gz"
    output_path.write_bytes(gzip.compress(html.encode("utf-8"), compresslevel=6, mtime=0))
    return relative_path.as_posix()


def fetch_and_parse(
    info: dict[str, Any],
    client: HttpClient,
    *,
    save_html: bool,
    html_dir: Path,
) -> dict[str, Any]:
    food_id = int(info["id"])
    url = DETAIL_URL_TEMPLATE.format(food_id=food_id)
    last_parse_error: Exception | None = None
    for attempt in range(2):
        html = client.fetch(url, headers={"Referer": BASE_URL}).decode("utf-8", errors="replace")
        raw_html_path: str | None = None
        if save_html:
            raw_html_path = save_raw_html(html_dir, food_id, html)
        try:
            record = parse_detail(html, food_id, url, info)
        except DetailParseError as exc:
            last_parse_error = exc
            if attempt == 0:
                time.sleep(1.0)
                continue
            raise
        record["raw_html_path"] = raw_html_path
        return record
    raise last_parse_error or DetailParseError(f"详情页解析失败：{food_id}")


def scrape_details(
    items: list[dict[str, Any]],
    client: HttpClient,
    args: argparse.Namespace,
    out_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    jsonl_path = out_dir / "foods.jsonl"
    html_dir = out_dir / "raw_html"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.force and jsonl_path.exists():
        backup_name = f"foods.{datetime.now():%Y%m%d-%H%M%S}.jsonl.bak"
        backup_path = out_dir / backup_name
        jsonl_path.rename(backup_path)
        log(f"--force：已把旧记录备份为 {backup_path.name}")

    existing_records, bad_lines = read_jsonl_records(jsonl_path)
    done_ids = {int(record["id"]) for record in existing_records}
    if bad_lines:
        log(f"注意：foods.jsonl 中有 {bad_lines} 行不完整记录，将在导出时忽略")

    selected = items[: args.limit] if args.limit else items
    todo = [item for item in selected if int(item["id"]) not in done_ids]
    total = len(selected)
    log(f"详情任务：共 {total} 条，已完成 {total - len(todo)} 条，待抓取 {len(todo)} 条")

    failures: list[dict[str, Any]] = []
    started = time.monotonic()
    completed = 0
    lock = threading.Lock()

    def worker(info: dict[str, Any]) -> tuple[int, str | None]:
        try:
            record = fetch_and_parse(
                info,
                client,
                save_html=args.save_html,
                html_dir=html_dir,
            )
            append_jsonl(jsonl_path, record)
            return int(info["id"]), None
        except Exception as exc:  # noqa: BLE001 - 需要把失败 ID 记录下来后继续
            return int(info["id"]), f"{type(exc).__name__}: {exc}"

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = {executor.submit(worker, info): info for info in todo}
        for future in as_completed(futures):
            info = futures[future]
            food_id, error = future.result()
            with lock:
                completed += 1
                if error:
                    failures.append(
                        {
                            "id": food_id,
                            "name": info.get("list_name", ""),
                            "error": error,
                        }
                    )
                    log(f"  失败 {food_id} {info.get('list_name', '')}: {error}")
                if completed % max(1, args.progress_every) == 0 or completed == len(todo):
                    elapsed = time.monotonic() - started
                    rate = completed / elapsed if elapsed > 0 else 0
                    remaining = len(todo) - completed
                    eta = remaining / rate if rate > 0 else 0
                    log(
                        f"  进度 {completed}/{len(todo)}"
                        f"（成功 {completed - len(failures)}，失败 {len(failures)}）"
                        f"，速度 {rate:.2f} 条/秒，预计剩余 {eta / 60:.1f} 分钟"
                    )

    all_records, bad_lines = read_jsonl_records(jsonl_path)
    scraped_ids = {int(record["id"]) for record in all_records}
    missing = [
        {
            "id": int(item["id"]),
            "name": item.get("list_name", ""),
        }
        for item in selected
        if int(item["id"]) not in scraped_ids
    ]
    report = {
        "generated_at": now_iso(),
        "selection": {
            "limit": args.limit,
            "site_total_items": len(items),
            "planned": total,
        },
        "timing": {
            "this_run_seconds": round(time.monotonic() - started, 2),
        },
        "results": {
            "records_in_file": len(all_records),
            "scraped_in_selection": total - len(missing),
            "missing_in_selection": len(missing),
            "failed_this_run": len(failures),
            "bad_jsonl_lines": bad_lines,
        },
        "missing": missing,
        "failures_this_run": failures,
    }
    return all_records, failures, report


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_records(
    records: list[dict[str, Any]],
    items_by_id: dict[int, dict[str, Any]],
    out_dir: Path,
) -> dict[str, Any]:
    records = sorted(records, key=lambda record: int(record["id"]))
    generated_at = now_iso()

    write_json(
        out_dir / "foods.json",
        {
            "source": BASE_URL,
            "source_note": (
                "数据来自中国疾病预防控制中心营养与健康所、中国营养学会的食物营养成分查询平台。"
                "网站声明：未经允许，任何单位和个人不得用于商业目的。"
            ),
            "generated_at": generated_at,
            "count": len(records),
            "foods": records,
        },
    )

    food_fields = [
        "id",
        "name",
        "english_name",
        "aliases",
        "category",
        "subcategory",
        "serving",
        "nutrient_count",
        "image_url",
        "thumbnail_url",
        "raw_html_path",
        "source_url",
        "scraped_at",
    ]
    food_rows = []
    for record in records:
        row = {key: record.get(key) for key in food_fields}
        row["nutrient_count"] = len(record.get("nutrients") or [])
        food_rows.append(row)
    write_csv(out_dir / "foods.csv", food_fields, food_rows)

    long_fields = [
        "food_id",
        "food_name",
        "category",
        "subcategory",
        "nutrient_group",
        "nutrient_name",
        "nutrient_name_cn",
        "nutrient_name_en",
        "value_raw",
        "value_number",
        "value_num",
        "unit",
        "rank",
        "rank_num",
        "class_mean",
        "class_mean_number",
        "class_mean_num",
        "level",
        "level_pct",
    ]
    long_rows = []
    for record in records:
        for nutrient in record.get("nutrients") or []:
            long_rows.append(
                {
                    "food_id": record["id"],
                    "food_name": record["name"],
                    "category": record.get("category", ""),
                    "subcategory": record.get("subcategory", ""),
                    "nutrient_group": nutrient.get("group", ""),
                    "nutrient_name": nutrient.get("name", ""),
                    "nutrient_name_cn": nutrient.get("name_cn", ""),
                    "nutrient_name_en": nutrient.get("name_en", ""),
                    "value_raw": nutrient.get("value_raw", ""),
                    "value_number": nutrient.get("value_number", ""),
                    "value_num": nutrient.get("value_num"),
                    "unit": nutrient.get("unit", ""),
                    "rank": nutrient.get("rank", ""),
                    "rank_num": nutrient.get("rank_num"),
                    "class_mean": nutrient.get("class_mean", ""),
                    "class_mean_number": nutrient.get("class_mean_number", ""),
                    "class_mean_num": nutrient.get("class_mean_num"),
                    "level": nutrient.get("level", ""),
                    "level_pct": nutrient.get("level_pct"),
                }
            )
    write_csv(out_dir / "nutrients_long.csv", long_fields, long_rows)

    nutrient_order: list[str] = []
    first_nutrient: dict[str, dict[str, Any]] = {}
    unit_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        for nutrient in record.get("nutrients") or []:
            name = nutrient.get("name", "")
            if not name:
                continue
            if name not in first_nutrient:
                first_nutrient[name] = nutrient
                nutrient_order.append(name)
            if nutrient.get("unit"):
                unit_counts[name][nutrient["unit"]] += 1

    wide_base_fields = ["食物ID", "食物名称", "食物类", "亚类"]
    wide_nutrient_headers: dict[str, str] = {}
    used_headers = set(wide_base_fields)
    single_unit: dict[str, str] = {}
    for name in nutrient_order:
        units = unit_counts[name]
        unit = next(iter(units)) if len(units) == 1 else ""
        if unit:
            single_unit[name] = unit
        label = f"{name}[{unit}]" if unit else name
        if label in used_headers:
            label = name
        if label in used_headers:
            index = 2
            while f"{label}#{index}" in used_headers:
                index += 1
            label = f"{label}#{index}"
        used_headers.add(label)
        wide_nutrient_headers[name] = label
    wide_fields = wide_base_fields + [wide_nutrient_headers[name] for name in nutrient_order]

    wide_rows = []
    for record in records:
        row: dict[str, Any] = {
            "食物ID": record["id"],
            "食物名称": record["name"],
            "食物类": record.get("category", ""),
            "亚类": record.get("subcategory", ""),
        }
        by_name = {nutrient.get("name", ""): nutrient for nutrient in record.get("nutrients") or []}
        for name in nutrient_order:
            nutrient = by_name.get(name)
            header = wide_nutrient_headers[name]
            if nutrient is None:
                row[header] = ""
            else:
                unit = single_unit.get(name, "")
                if unit and nutrient.get("value_number") and nutrient.get("unit") == unit:
                    row[header] = nutrient.get("value_number", "")
                else:
                    row[header] = nutrient.get("value_raw", "")
        wide_rows.append(row)
    write_csv(out_dir / "nutrients_wide.csv", wide_fields, wide_rows)

    definition_rows = []
    for name in nutrient_order:
        nutrient = first_nutrient[name]
        rows_for_name = [
            item
            for record in records
            for item in (record.get("nutrients") or [])
            if item.get("name") == name
        ]
        units_seen = sorted({item.get("unit", "") for item in rows_for_name if item.get("unit")})
        definition_rows.append(
            {
                "group": nutrient.get("group", ""),
                "nutrient_name": name,
                "nutrient_name_cn": nutrient.get("name_cn", ""),
                "nutrient_name_en": nutrient.get("name_en", ""),
                "unit": next(iter(unit_counts[name])) if len(unit_counts[name]) == 1 else "",
                "units_seen": "|".join(units_seen),
                "value_rows": sum(1 for item in rows_for_name if item.get("value_raw")),
                "empty_rows": sum(1 for item in rows_for_name if not item.get("value_raw")),
            }
        )
    write_csv(
        out_dir / "nutrient_definitions.csv",
        [
            "group",
            "nutrient_name",
            "nutrient_name_cn",
            "nutrient_name_en",
            "unit",
            "units_seen",
            "value_rows",
            "empty_rows",
        ],
        definition_rows,
    )

    category_rows: list[dict[str, Any]] = []
    category_counter: Counter[tuple[str, str]] = Counter(
        (record.get("category", ""), record.get("subcategory", "")) for record in records
    )
    for (category, subcategory), count in sorted(category_counter.items()):
        category_rows.append(
            {
                "category": category,
                "subcategory": subcategory,
                "count": count,
            }
        )
    write_csv(out_dir / "categories.csv", ["category", "subcategory", "count"], category_rows)

    return {
        "generated_at": generated_at,
        "count": len(records),
        "nutrient_names": nutrient_order,
        "nutrient_definitions": definition_rows,
        "records_without_category": [
            record["id"] for record in records if not record.get("category")
        ],
        "records_without_subcategory": [
            record["id"] for record in records if not record.get("subcategory")
        ],
    }


def validate_records(
    records: list[dict[str, Any]],
    items_by_id: dict[int, dict[str, Any]],
    out_dir: Path,
    *,
    save_html: bool,
) -> dict[str, Any]:
    count_distribution = Counter(len(record.get("nutrients") or []) for record in records)
    list_value_mismatch_ids: list[int] = []
    list_value_length_mismatch_ids: list[int] = []
    name_mismatch_ids: list[int] = []
    page_id_mismatch_ids: list[int] = []
    missing_category_ids: list[int] = []
    missing_subcategory_ids: list[int] = []
    missing_name_ids: list[int] = []
    missing_statement_ids: list[int] = []
    missing_note_ids: list[int] = []
    raw_html_missing_ids: list[int] = []
    examples: list[dict[str, Any]] = []

    for record in records:
        food_id = int(record["id"])
        info = items_by_id.get(food_id, {})
        nutrients = record.get("nutrients") or []
        values = [str(item.get("value_raw", "") or "").strip() for item in nutrients]
        list_values = [str(value).strip() for value in info.get("list_values", [])]
        if list_values:
            if len(values) != len(list_values):
                list_value_length_mismatch_ids.append(food_id)
            elif values != list_values:
                list_value_mismatch_ids.append(food_id)
                if len(examples) < 10:
                    differences = [
                        {"position": index + 1, "site_value": list_values[index], "detail_value": values[index]}
                        for index, (left, right) in enumerate(zip(list_values, values))
                        if left != right
                    ]
                    examples.append(
                        {
                            "id": food_id,
                            "name": record.get("name", ""),
                            "differences": differences[:5],
                        }
                    )
        if record.get("name") != info.get("list_name"):
            name_mismatch_ids.append(food_id)
        if record.get("page_food_id") and str(record.get("page_food_id")) != str(food_id):
            page_id_mismatch_ids.append(food_id)
        if not record.get("category"):
            missing_category_ids.append(food_id)
        if not record.get("subcategory"):
            missing_subcategory_ids.append(food_id)
        if not record.get("name"):
            missing_name_ids.append(food_id)
        if not record.get("statement"):
            missing_statement_ids.append(food_id)
        if not record.get("note"):
            missing_note_ids.append(food_id)
        if save_html:
            raw_path = record.get("raw_html_path")
            if not raw_path or not (out_dir / raw_path).exists():
                raw_html_missing_ids.append(food_id)

    return {
        "nutrient_count_distribution": {str(key): value for key, value in count_distribution.items()},
        "list_value_mismatches": {
            "count": len(list_value_mismatch_ids),
            "ids": list_value_mismatch_ids,
            "examples": examples,
        },
        "list_value_length_mismatches": {
            "count": len(list_value_length_mismatch_ids),
            "ids": list_value_length_mismatch_ids,
        },
        "name_mismatches": {
            "count": len(name_mismatch_ids),
            "ids": name_mismatch_ids,
        },
        "page_id_mismatches": {
            "count": len(page_id_mismatch_ids),
            "ids": page_id_mismatch_ids,
        },
        "missing_category_ids": missing_category_ids,
        "missing_subcategory_ids": missing_subcategory_ids,
        "missing_name_ids": missing_name_ids,
        "missing_statement_ids": missing_statement_ids,
        "missing_note_ids": missing_note_ids,
        "raw_html_missing_ids": raw_html_missing_ids,
    }


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "抓取食物营养成分查询平台（nlc.chinanutri.cn/fq/）全部详情页数据。"
            "默认输出到项目的 data/site 目录，支持断点续跑。"
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出目录")
    parser.add_argument("--workers", type=int, default=3, help="详情页并发线程数")
    parser.add_argument("--list-workers", type=int, default=3, help="列表接口并发线程数")
    parser.add_argument("--delay", type=float, default=0.35, help="每个线程两次请求之间的最小间隔（秒）")
    parser.add_argument("--timeout", type=float, default=30.0, help="单次请求超时（秒）")
    parser.add_argument("--retries", type=int, default=4, help="网络请求失败重试次数")
    parser.add_argument("--limit", type=int, default=None, help="只抓取前 N 条（用于测试或抽样）")
    parser.add_argument("--refresh-ids", action="store_true", help="忽略 food_ids.json 缓存，重新获取列表")
    parser.add_argument("--force", action="store_true", help="备份并忽略已有 foods.jsonl，全部重新抓取")
    parser.add_argument("--save-html", action="store_true", help="把详情页原始 HTML 压缩保存到 raw_html/")
    parser.add_argument("--list-only", action="store_true", help="只获取并保存食物列表，不抓详情页")
    parser.add_argument("--no-export", action="store_true", help="不导出 JSON/CSV（仍会保存 foods.jsonl）")
    parser.add_argument("--progress-every", type=int, default=25, help="每完成多少条输出一次进度")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out_dir: Path = args.out.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ids_path = out_dir / "food_ids.json"
    client = HttpClient(delay=args.delay, timeout=args.timeout, retries=args.retries)

    cached = None if args.refresh_ids else load_ids_cache(ids_path)
    if cached is None:
        list_payload = fetch_food_ids(client, args.list_workers)
        write_json(ids_path, list_payload)
        log(
            f"列表完成：{list_payload['total_items']} 条，{list_payload['total_pages']} 页，"
            f"重复 ID {len(list_payload['duplicate_ids'])} 个"
        )
    else:
        list_payload = cached
        log(
            f"使用已缓存的列表：{list_payload.get('total_items', len(list_payload.get('items', [])))} 条"
            f"（获取时间 {list_payload.get('fetched_at', '未知')}）"
        )

    items = list_payload.get("items") or []
    if not items:
        log("没有可抓取的食物 ID，退出")
        return 1
    log(
        f"列表统计：别名非空 {sum(1 for item in items if item.get('aliases'))} 条，"
        f"英文名非空 {sum(1 for item in items if item.get('english_name'))} 条，"
        f"图片非空 {sum(1 for item in items if item.get('image'))} 条"
    )

    if args.list_only:
        return 0

    items_by_id = {int(item["id"]): item for item in items}
    records, failures, scrape_report = scrape_details(items, client, args, out_dir)
    if records:
        write_jsonl_records(out_dir / "foods.jsonl", records)
    log(
        f"详情抓取结束：文件内 {len(records)} 条，"
        f"本次成功 {len(records) - scrape_report['results']['missing_in_selection']} 条，"
        f"失败 {scrape_report['results']['failed_this_run']} 条"
    )

    export_report: dict[str, Any] = {}
    if not args.no_export:
        export_report = export_records(records, items_by_id, out_dir)
        log(
            f"导出完成：{export_report['count']} 条食物，"
            f"{len(export_report['nutrient_names'])} 个营养字段"
        )

    validation = validate_records(
        records,
        items_by_id,
        out_dir,
        save_html=args.save_html,
    )
    final_report = {
        "generated_at": now_iso(),
        "source": {
            "index": BASE_URL,
            "list_api": LIST_API_URL,
            "detail_template": DETAIL_URL_TEMPLATE,
        },
        "tool": {
            "workers": args.workers,
            "delay_seconds": args.delay,
            "save_html": args.save_html,
            "limit": args.limit,
        },
        "selection": scrape_report["selection"],
        "timing": scrape_report["timing"],
        "results": scrape_report["results"],
        "export": {
            "count": export_report.get("count"),
            "nutrient_names": export_report.get("nutrient_names", []),
        },
        "validation": validation,
        "missing": scrape_report["missing"],
        "failures_this_run": scrape_report["failures_this_run"],
    }
    write_json(out_dir / "scrape_report.json", final_report)
    write_json(
        out_dir / "failures.json",
        {
            "generated_at": final_report["generated_at"],
            "failures_this_run": failures,
            "missing": scrape_report["missing"],
        },
    )

    planned = scrape_report["selection"]["planned"]
    missing_count = scrape_report["results"]["missing_in_selection"]
    if missing_count:
        log(f"有 {missing_count} 条未完成，可再次运行同一命令断点续抓。")
        return 1
    log(f"全部 {planned} 条已完成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
