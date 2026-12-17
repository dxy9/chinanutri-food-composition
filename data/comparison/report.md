# 官网详情页 vs GitHub 第 6 版数据差异报告

- 生成时间：2026-12-17T17:00:27+08:00
- 官网数据：https://nlc.chinanutri.cn/fq/（1356 条，抓取时间 2026-12-17T16:59:07+08:00）
- 仓库数据：https://github.com/Sanotsu/china-food-composition-data（1677 条，commit `d15675c27582748307023b7ee7aca2a63fc52756`）
- 官网数据来源：官网详情页，包含 31 项营养指标、同类排名、同类均值、含量水平等。
- 仓库数据来源：`json_data_v3_20260825_qwen38max_kimi_k3_fixed_en`。

## 结论

两者不是同一份数据。即使只取两侧都只有唯一同名记录的 590 对食物，26 个共有字段的 15340 个单元格中仍有 4397 个不一致（28.66%）；其中两侧都是数值的 11900 个单元格中，1336 个数值不同（11.23%）。26 个共有字段全部一致的只有 1 对。

## 一、匹配情况

| 项目 | 数量 |
|---|---:|
| 官网食物总数 | 1356 |
| 仓库食物总数 | 1677 |
| 官网能在仓库找到同名 | 602 |
| 仓库能在官网找到同名 | 608 |
| 两侧唯一同名的无歧义配对 | 590 |
| 有同名但存在多条、未强行比较的官网记录 | 12 |
| 官网未找到同名记录 | 754 |
| 仓库未找到同名记录 | 1069 |

名称匹配只做全半角统一、去空白和间隔号，再严格比较名称；没有把“均值/代表值”、括号中别名不同等名称变体强行配对，避免把不同食物错配。未匹配不代表一定是不同食物，只代表名称不能严格对应。

## 二、单元格对比

| 指标 | 数量 | 占比 |
|---|---:|---:|
| 共有字段总单元格数 | 15340 | 100% |
| 完全一致 | 10943 | 71.34% |
| 不一致 | 4397 | 28.66% |
| 两侧均为数值 | 11900 | — |
| 两侧均为数值但数值不同 | 1336 | 11.23% |

“完全一致”包括：数值在容差内相等，以及两侧都是相同的空值或相同的 Tr/— 等标记。

### 对比结果分类（reason）

| 原因 | 一致性 | 数量 |
|---|---|---:|
| `numeric_equal` | 一致 | 10564 |
| `numeric_different` | 不一致 | 1336 |
| `site_empty_repo_marker` | 不一致 | 1226 |
| `site_empty_repo_numeric` | 不一致 | 1179 |
| `site_marker_repo_numeric` | 不一致 | 498 |
| `both_marker_equal` | 一致 | 373 |
| `site_numeric_repo_marker` | 不一致 | 132 |
| `both_marker_different` | 不一致 | 25 |
| `both_empty` | 一致 | 6 |
| `site_numeric_repo_empty` | 不一致 | 1 |

## 三、逐字段对比

| 官网字段 | 官网单位 | 仓库字段 | 一致 | 不一致 | 两边都是数值时不同 |
|---|---|---|---:|---:|---:|
| 食部(Edible) | % | `edible` | 573 | 17 | 13/586 |
| 水分(Water) | g | `water` | 554 | 36 | 36/588 |
| 能量(Energy) | kJ | `energyKJ` | 284 | 306 | 299/583 |
| 蛋白质(Protein) | g | `protein` | 542 | 48 | 36/577 |
| 脂肪(Fat) | g | `fat` | 544 | 46 | 23/566 |
| 胆固醇(Cholesterol) | mg | `cholesterol` | 213 | 377 | 9/202 |
| 灰分(Ash) | g | `ash` | 547 | 43 | 31/570 |
| 碳水化合物(CHO) | g | `CHO` | 490 | 100 | 61/551 |
| 总膳食纤维(Dietary fiber) | g | `dietaryFiber` | 16 | 574 | 12/28 |
| 胡萝卜素(Carotene) | μg | `carotene` | 254 | 336 | 11/218 |
| 维生素A(Vitamin) | μg | `vitaminA` | 138 | 452 | 41/168 |
| α-TE | mg | `vitaminETotal` | 149 | 441 | 25/29 |
| 硫胺素(Thiamin) | mg | `thiamin` | 486 | 104 | 33/514 |
| 核黄素(Riboflavin) | mg | `riboflavin` | 522 | 68 | 32/549 |
| 烟酸(Niacin) | mg | `niacin` | 488 | 102 | 32/503 |
| 维生素C(Vitamin C) | mg | `vitaminC` | 240 | 350 | 12/212 |
| 钙(Ca) | mg | `Ca` | 544 | 46 | 26/569 |
| 磷(P) | mg | `P` | 541 | 49 | 31/570 |
| 钾(K) | mg | `K` | 535 | 55 | 26/559 |
| 钠(Na) | mg | `Na` | 531 | 59 | 27/555 |
| 镁(Mg) | mg | `Mg` | 526 | 64 | 24/543 |
| 铁(Fe) | mg | `Fe` | 529 | 61 | 37/564 |
| 锌(Zn) | mg | `Zn` | 519 | 71 | 38/551 |
| 硒(Se) | μg | `Se` | 161 | 429 | 357/499 |
| 铜(Cu) | mg | `Cu` | 519 | 71 | 31/535 |
| 锰(Mn) | mg | `Mn` | 498 | 92 | 33/511 |

完整逐字段结果见 `per_field.csv`（也在 `summary.json` 的 `per_field` 中）。

## 四、典型例子

### 小麦粉(标准粉)（官网 id=259，仓库 foodCode=011206）

| 字段 | 官网 | 仓库 | 差异 |
|---|---:|---:|---|
| 水分 | 12.7g | 9.9 | 见 `differences.csv` |
| 能量 | 1478kJ | 1531 | 见 `differences.csv` |
| 蛋白质 | 11.2g | 15.7 | 见 `differences.csv` |
| 脂肪 | 1.5g | 2.5 | 见 `differences.csv` |
| 铁 | 3.5mg | 0.6 | 见 `differences.csv` |
| 锌 | 1.64mg | 0.20 | 见 `differences.csv` |
| 硒 | 5.40μg | 7.42 | 见 `differences.csv` |

另外，猪肝的胆固醇：官网 288mg，仓库 180（仓库文件不带单位）。

## 五、字段结构差异

- 官网有而仓库没有的数值字段：碘(I)、饱和脂肪酸(SFA)、单不饱和脂肪酸(MUFA)、多不饱和脂肪酸(PUFA)、合计(Total)
- 仓库有而官网没有的数值字段：energyKCal、retinol、vitaminE1、vitaminE2、vitaminE3
- 仓库额外的标识字段：foodCode、englishName、remark、category
- 完整字段对照见 `field_mapping.csv`。

## 六、说明与限制

- 官网数据抓取完成后，已逐条核对详情页营养值与列表接口返回的 31 项数值一致（见官网 `scrape_report.json`）。
- 仓库数据由图片经视觉模型识别、双模型交叉校验和人工校正得到，README 提示仍不保证绝对无误。
- 仓库 README 说明原书中 68 条野生蔬菜的能量 kcal/kJ 标反，fixed 版做了修正；本次对比使用仓库推荐的 fixed_en 增强版。
- 仓库 README 明确排除了婴幼儿食品分类；官网包含 59 条婴幼儿食品。
- 官网声明数据未经允许不得用于商业目的；仓库 README 也说明版权归原作者所有，仅用于个人学习研究。

## 输出文件

- `summary.json`：完整统计结果
- `food_matches.csv`：590 对无歧义同名食物的配对及逐条差异统计
- `differences.csv`：全部不一致单元格（可直接筛选）
- `field_comparisons.csv`：全部 26×590 个单元格的对比
- `per_field.csv`：逐字段统计
- `field_mapping.csv`：官网字段与仓库字段对照
- `ambiguous_matches.csv`：同名多条、未强行比较的记录
- `unmatched_site_foods.csv`：官网未匹配食物
- `unmatched_repo_foods.csv`：仓库未匹配食物
- `difference_examples.csv`：每个字段的示例差异

