# 数据字典

本文件说明项目输出的 JSON / CSV 字段含义。字段名在 JSON 中使用英文；
CSV 为了便于在 Excel 中查看，部分文件使用中文表头（见各节说明）。

## 1. 官网详情数据

### 1.1 `data/site/foods.json`

根对象：

| 字段 | 说明 |
|---|---|
| `source` | 官网首页 URL |
| `source_note` | 官网版权声明 |
| `generated_at` | 本次导出时间，ISO 8601 带时区 |
| `count` | 食物条数（1,356） |
| `foods` | 食物记录数组 |

食物记录：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | int | 官网内部食物 ID（`foodinfo/<id>.html`），本次范围 259–1614，连续 1,356 个 |
| `name` | string | 食物名称，取详情页 `h1` |
| `english_name` | string | 英文名。官网列表接口全部为空，因此当前全部是空字符串 |
| `aliases` | string | 别名/商品名，来自列表接口；1,356 条中有 76 条非空 |
| `category` | string | 食物大类，例如“谷类及制品” |
| `subcategory` | string | 亚类，例如“小麦”。有 2 条在官网上本身为空 |
| `serving` | string | 详情页表头，例如“营养成分（每100克）” |
| `statement` | string | 官网版权/免责声明，逐条保存 |
| `note` | string | 营养表下方的标记说明，例如“—”表示未检测、`Tr` 表示未检出 |
| `intro_texts` | string[] | 食物介绍区域中非声明的段落；当前通常为空数组 |
| `image_url` | string \| null | 详情页大图 URL；官网全部为占位图，当前全部为 null |
| `thumbnail_url` | string \| null | 列表接口的小图 URL；当前全部为 null |
| `gallery` | string[] | 详情页图片列表中除占位图外的 URL |
| `page_food_id` | string | 详情页隐藏字段 `foodID` 的值，用于校验页面与请求 ID 一致 |
| `source_url` | string | 该食物详情页 URL |
| `scraped_at` | string | 抓取时间，ISO 8601 |
| `raw_html_path` | string \| null | 原始 HTML 的相对路径，例如 `raw_html/259.html.gz` |
| `nutrients` | object[] | 营养表，每条记录 31 项 |

营养素对象（`nutrients` 中的一项）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `group` | string | 表格分组：能量与相关成分 / 维生素 / 矿物质 / 脂肪酸 |
| `name` | string | 官网原始项目名，如 `蛋白质(Protein)` |
| `name_cn` | string | 中文名，如 `蛋白质` |
| `name_en` | string | 英文名，如 `Protein`；`α-TE` 没有英文括号，故为空字符串 |
| `value_raw` | string | 官网含量原文，含单位或标记，如 `11.2g`、`—`、`Tr` |
| `value_number` | string | 去掉单位后的数值文本；非数值时为空字符串。例如 `11.2` |
| `value_num` | number \| null | 数值型结果；非数值时为空 |
| `unit` | string | 单位，如 `g`、`mg`、`μg`、`kJ`、`%`；非数值时通常为空 |
| `rank` | string | 同类排名原文；非数值项可能为空 |
| `rank_num` | int \| null | 同类排名的整数形式 |
| `class_mean` | string | 同类均值原文，含单位 |
| `class_mean_number` | string | 同类均值去掉单位后的数值文本 |
| `class_mean_num` | number \| null | 同类均值数值 |
| `level` | string | 含量水平原文，如 `108.0%`；来自“含量水平”单元格图片的 alt |
| `level_pct` | number \| null | 含量水平百分数，可能大于 100 |

说明：

- 只要 `value_raw` 是数值，官网都给出同类排名、同类均值和含量水平；本次抓取中
  所有数值项均有这三项，所有 `—` / `Tr` 标记项均为空。
- `class_mean` 与 `level` 的单位和 `value_raw` 相同；`class_mean` 文本中保留了单位。
- 数值比较时，`value_num` 是直接 `float()` 的结果；原始精度和单位请使用
  `value_raw` / `value_number`。
- 官网备注原文：
  `“—”：表示未检测；“Tr”：表示未检出；“un”：仅对维生素E和能量在计算时，表示不能得出结果；“0”：表示测定后修约的0值，计算后的0值，理论上估计的0值。`

### 1.2 `data/site/foods.jsonl`

每行一个完整食物记录，字段与 `foods.json` 中的 `foods[]` 元素相同。
抓取完成后按 `id` 去重、排序写回，一行一条，适合流式处理。

### 1.3 `data/site/foods.csv`

英文表头，每行一种食物：

```text
id,name,english_name,aliases,category,subcategory,serving,nutrient_count,
image_url,thumbnail_url,raw_html_path,source_url,scraped_at
```

`nutrient_count` 为该食物营养项数量，本次全部为 31。

### 1.4 `data/site/nutrients_long.csv`

长表，一行 = 一种食物 × 一个营养项，共 1,356 × 31 = 42,036 行。英文表头：

```text
food_id,food_name,category,subcategory,
nutrient_group,nutrient_name,nutrient_name_cn,nutrient_name_en,
value_raw,value_number,value_num,unit,
rank,rank_num,class_mean,class_mean_number,class_mean_num,
level,level_pct
```

字段含义与上面的营养素对象相同。

### 1.5 `data/site/nutrients_wide.csv`

宽表，一行一种食物。前四列是中文表头：

`食物ID,食物名称,食物类,亚类`

后 31 列是营养项，表头形式为：

```text
食部(Edible)[%], 水分(Water)[g], 能量(Energy)[kJ], ..., 合计(Total)[%]
```

规则：

- 若某个营养项在全部数据中只有一个单位，则表头带 `[单位]`，数值单元格去掉单位
  （例如 `12.7g` 写成 `12.7`）；
- 标记 `—`、`Tr` 原样保留；空值留空；
- 如果某个字段出现多个单位（本次数据中没有），表头不带单位，单元格保留原文。

### 1.6 其他官网输出

| 文件 | 说明 |
|---|---|
| `food_ids.json` | 列表接口的完整返回：1,356 个 ID、别名、英文名、图片字段、31 项列表数值，以及分页和重复 ID 统计 |
| `nutrient_definitions.csv` | 31 个营养项的 group、名称、单位、值非空/为空行数。`value_rows` 包括 `—`/`Tr` 等非空标记 |
| `categories.csv` | 大类 + 亚类 + 数量；`其它` 类下有 2 条亚类为空的记录 |
| `scrape_report.json` | 抓取校验报告：任务量、成功/失败、字段数分布、列表值/名称/页面 ID 不一致清单、缺分类/缺备注/缺原始 HTML 清单 |
| `failures.json` | 本次运行失败和缺失记录；本次为空 |
| `raw_html/<id>.html.gz` | 1,356 个详情页的原始 HTML，gzip 压缩 |

## 2. 仓库数据

### 2.1 原始快照

`data/repo/source/` 保留仓库 `json_data_v3_20260825_qwen38max_kimi_k3_fixed_en`
目录内容：

- 61 个 `merged_<分类>.json`；
- `food_composition_full.csv`；
- `food_composition_full.xlsx`；
- `enrich_log.json`。

### 2.2 `data/repo/repo_foods.json` / `repo_foods.csv`

在原始 JSON 每条记录上增加 `category` 字段（由 `merged_<分类>.json` 的文件名得到）。
字段顺序：

```text
category,foodCode,foodName,englishName,edible,water,energyKCal,energyKJ,
protein,fat,CHO,dietaryFiber,cholesterol,ash,vitaminA,carotene,retinol,
thiamin,riboflavin,niacin,vitaminC,vitaminETotal,vitaminE1,vitaminE2,vitaminE3,
Ca,P,K,Na,Mg,Fe,Zn,Se,Cu,Mn,remark
```

注意：

- 原始仓库文件中的数值不带单位；本项目的 `field_mapping.csv` 给出常用单位，
  仅用于阅读/对照，不改变原始值。
- 原始值保留为字符串，包含 `Tr`、`—` 等标记。
- `foodCode` 是仓库/原书食物编码，不是官网内部 ID。
- `food_composition_full.csv` 与 `repo_foods.csv` 内容基本相同，前者是仓库原文件，
  后者是本项目从 61 个 JSON 汇总生成的标准表。

### 2.3 `data/repo/repo_categories.csv`

61 个分类及各自条数。

### 2.4 字段对照

官网字段与仓库字段的完整对照在 `data/comparison/field_mapping.csv`，其中：

- `relation=common`：26 个可直接数值对比的字段；
- `relation=site_only`：官网独有；
- `relation=repo_only`：仓库独有；
- `relation=metadata`：食物编码、名称、英文名、备注等标识字段。

## 3. 对比结果

主要文件：

| 文件 | 内容 |
|---|---|
| `report.md` | 中文差异报告，含匹配数量、单元格统计、逐字段表、例子、限制 |
| `summary.json` | 汇总统计、匹配方法、字段统计、每食物差异计数分布、能量相对差异中位数等 |
| `field_mapping.csv` | 官网与仓库字段映射 |
| `food_matches.csv` | 590 对无歧义同名配对及每对一致/不一致字段数 |
| `field_comparisons.csv` | 590 × 26 个单元格的完整对比 |
| `differences.csv` | 仅不一致单元格，含 `reason` 与官网/仓库原文 |
| `per_field.csv` | 逐字段统计 |
| `difference_examples.csv` | 每个字段的示例差异 |
| `ambiguous_matches.csv` | 同名多条、不强行比较的 12 条官网记录及候选项 |
| `unmatched_site_foods.csv` | 名称未匹配到仓库的 754 条官网记录 |
| `unmatched_repo_foods.csv` | 名称未匹配到官网的 1,069 条仓库记录 |

匹配归一化规则：

```text
1. Unicode NFKC（全半角统一）
2. 删除所有空白字符
3. 删除间隔号“·”
4. 按名称严格比较，不做同义词/变体推断
```

数值比较规则：

- 官网 `value_number` 与仓库值都按字符串解析为数值；
- 仓库数值结尾的 `*` 去掉；
- 数值相等容差：`max(0.005, |a|×1e-6, |b|×1e-6)`；
- 官网为空、仓库为空、`—`、`Tr` 等标记按不同/相同分类，对应 `reason` 字段。

本次主要统计（590 对）：

| 指标 | 数值 |
|---|---:|
| 共有字段 | 26 |
| 总单元格 | 15,340 |
| 完全一致 | 10,943（71.34%） |
| 不一致 | 4,397（28.66%） |
| 两侧都是数值的单元格 | 11,900 |
| 两侧都是数值且数值不同 | 1,336（11.23%） |
| 26 个字段全部一致的配对 | 1 |
