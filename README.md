# 中国食物成分查询平台：详情页全量抓取与第 6 版数据对比

本项目做三件事：

1. 抓取 <https://nlc.chinanutri.cn/fq/> 官网 **1,356 条食物详情页**的全部字段；
2. 整理 GitHub 仓库 [Sanotsu/china-food-composition-data](https://github.com/Sanotsu/china-food-composition-data)
   的《中国食物成分表标准版（第 6 版）》`fixed_en` 数据；
3. 对两份数据做严格同名匹配和逐字段差异对比，并输出可复核的报告。

项目使用 Git 管理，抓取和整理脚本只依赖 Python 标准库。

> 重要：官网声明其数据未经中国疾病预防控制中心营养与健康所允许，
> 任何单位和个人不得用于商业目的。GitHub 仓库 README 也说明版权归原作者所有，
> 仅用于个人学习研究。**请勿将本项目中的数据用于商业用途，也不要在未确认授权的情况下公开再分发。**

## 数据快照

| 项目 | 官网 | GitHub 仓库 |
|---|---|---|
| 来源 | <https://nlc.chinanutri.cn/fq/> | [Sanotsu/china-food-composition-data](https://github.com/Sanotsu/china-food-composition-data) |
| 本快照生成/抓取时间 | 2026-12-17 | 仓库 commit `d15675c27582748307023b7ee7aca2a63fc52756` |
| 食物数 | 1,356 | 1,677 |
| 分类 | 21 个大类、91 个“大类+亚类”组合 | 61 个细分类 |
| 每食物营养字段 | 31 项 | 31 项数值（字段组成不同） |
| 额外数据 | 同类排名、同类均值、含量水平、别名（76 条）、原始详情页 HTML | 食物编码、英文名（1,242 条）、kcal、视黄醇、维生素 E 各组分 |
| 婴幼儿食品 | 包含 59 条 | README 明确排除该分类 |
| 图片 | 全部为占位图，无实际食物图片 | 不涉及 |

官网详情页的 31 项营养指标：

`食部、水分、能量(kJ)、蛋白质、脂肪、胆固醇、灰分、碳水化合物、总膳食纤维、
胡萝卜素、维生素A、α-TE、硫胺素、核黄素、烟酸、维生素C、钙、磷、钾、钠、镁、铁、
锌、硒、铜、锰、碘、饱和脂肪酸、单不饱和脂肪酸、多不饱和脂肪酸、合计`

仓库 `fixed_en` 的数值字段：

`edible、water、energyKCal、energyKJ、protein、fat、CHO、dietaryFiber、cholesterol、
ash、vitaminA、carotene、retinol、thiamin、riboflavin、niacin、vitaminC、
vitaminETotal、vitaminE1、vitaminE2、vitaminE3、Ca、P、K、Na、Mg、Fe、Zn、Se、Cu、Mn`

两边共同可对比的字段有 26 个（见 `data/comparison/field_mapping.csv`）。
官网有而仓库没有的字段为碘、4 个脂肪酸百分比字段；仓库有而官网没有的数值字段为
kcal、视黄醇、维生素 E 的 E1/E2/E3。

## 结论摘要

两边**不是同一份数据**，不能直接互相替代：

- 官网 1,356 条与仓库 1,677 条在数量、分类、字段组成上不同；
- 对名称做全半角统一、去空白和间隔号后，官网有 602 条能在仓库找到同名记录，
  其中官网和仓库两侧名称都唯一的 **590 对**可用于无歧义数值比较；
- 这 590 对食物的 26 个共有字段共 15,340 个单元格，完全一致 10,943 个，
  不一致 4,397 个（28.66%）；
- 两侧都是数值的单元格中，1,336 / 11,900（11.23%）数值不同；
- 26 个共有字段全部一致的只有 **1 对**；
- 例如“小麦粉(标准粉)”：官网水分 12.7g、蛋白质 11.2g、能量 1478kJ、
  铁 3.5mg、锌 1.64mg、硒 5.40μg；仓库为水分 9.9g、蛋白质 15.7g、能量 1531kJ、
  铁 0.6mg、锌 0.20mg、硒 7.42μg。差异来自不同版次/不同数据批次。

完整结论、逐字段表、例子和限制见 [`data/comparison/report.md`](data/comparison/report.md)。

## 目录结构

```text
chinanutri-food-composition/
├── README.md
├── docs/
│   └── data_dictionary.md
├── scripts/
│   ├── scrape_chinanutri.py        # 官网列表接口 + 全部详情页抓取
│   ├── build_repo_export.py        # 整理仓库 fixed_en 快照
│   └── build_comparison.py         # 同名匹配 + 逐字段对比 + 报告
└── data/
    ├── site/                       # 官网抓取结果
    │   ├── food_ids.json           # 列表接口返回的食物 ID、别名、31 项数值
    │   ├── foods.jsonl             # 一行一条的详情记录（去重、按 id 排序）
    │   ├── foods.json              # 带元信息的完整 JSON
    │   ├── foods.csv               # 食物基本信息
    │   ├── nutrients_long.csv      # 长表：食物 × 营养字段
    │   ├── nutrients_wide.csv      # 宽表：每种食物一行
    │   ├── nutrient_definitions.csv
    │   ├── categories.csv
    │   ├── scrape_report.json
    │   ├── failures.json
    │   └── raw_html/               # 1,356 个详情页原始 HTML（.html.gz）
    ├── repo/                       # 仓库数据
    │   ├── source/                 # 仓库 fixed_en 原始快照
    │   ├── repo_foods.json
    │   ├── repo_foods.csv
    │   ├── repo_categories.csv
    │   ├── repo_export_report.json
    │   └── SOURCE_README.md
    └── comparison/                 # 对比结果
        ├── report.md
        ├── summary.json
        ├── field_mapping.csv
        ├── food_matches.csv
        ├── field_comparisons.csv
        ├── differences.csv
        ├── per_field.csv
        ├── difference_examples.csv
        ├── ambiguous_matches.csv
        ├── unmatched_site_foods.csv
        └── unmatched_repo_foods.csv
```

## 官网抓取

### 运行环境

- Python 3.10+
- 不需要安装第三方库（仅使用标准库）

### 全量抓取

```bash
python3 scripts/scrape_chinanutri.py --workers 3 --delay 0.35 --save-html
```

输出目录默认为 `data/site/`。程序流程：

1. 调用官网列表接口 `FoodInfoQueryAction!queryFoodInfoList.do`，取得全部 1,356 个食物 ID；
2. 逐个抓取 `foodinfo/<id>.html`，解析分类、别名、营养表、排名、均值、含量水平、备注等；
3. 每成功一条立即追加写入 `foods.jsonl`，支持断点续跑；
4. 抓取结束后去重、排序，生成 `foods.json`、`foods.csv`、`nutrients_long.csv`、
   `nutrients_wide.csv` 等文件。

常用参数：

| 参数 | 说明 |
|---|---|
| `--workers 3` | 详情页并发线程数 |
| `--list-workers 3` | 列表接口并发线程数 |
| `--delay 0.35` | 每个线程两次请求之间的最小间隔（秒） |
| `--retries 4` | 网络请求失败重试次数 |
| `--limit 10` | 只抓前 N 条，用于测试 |
| `--save-html` | 保存详情页原始 HTML 的 gzip 压缩文件 |
| `--list-only` | 只抓列表接口，不抓详情页 |
| `--refresh-ids` | 忽略 `food_ids.json` 缓存，重新取列表 |
| `--force` | 备份旧 `foods.jsonl` 后全部重抓 |
| `--no-export` | 不导出 JSON/CSV |

断点续跑：重复执行同一命令即可；已经写入 `foods.jsonl` 的食物会自动跳过。

### 为什么同时抓列表接口和详情页

列表接口一次返回 8 条食物，每条包含食物 ID、名称、别名、英文名和 31 项营养数值，
但**没有**同类排名、同类均值、含量水平等详情字段。项目用列表接口快速拿到全量 ID，
并作为详情页数值的校验基准；最终的“全部内容”来自详情页解析。

本次抓取完成的校验结果：

- 1,356 条全部成功，缺失 0 条；
- 每条恰好 31 个营养字段；
- 详情页 31 项数值与列表接口逐项比对，0 条不一致；
- 详情页名称与列表名称 0 条不一致；
- 详情页隐藏字段 `foodID` 与请求 ID 0 条不一致；
- 1,356 个原始 HTML 全部保存且可解压；
- 2 条食物的“亚类”在官网上本身为空：`1571 枸杞子`、`1613 菊花[怀菊花]`（大类均为“其它”）。

### 抓取频率

程序默认每个线程请求间隔 0.35 秒，3 个详情线程。全量抓取在本次网络条件下约
3 分钟完成。请勿把并发和延迟调得过激，以免对站点造成压力。

## 仓库数据整理

仓库快照位于 `data/repo/source/`，来源是：

```text
json_data_v3_20260825_qwen38max_kimi_k3_fixed_en
```

该目录同时保留了仓库的 `food_composition_full.csv`、`food_composition_full.xlsx`、
`enrich_log.json` 和 61 个 `merged_*.json`。仓库 README 保存在
`data/repo/SOURCE_README.md`。

整理命令：

```bash
python3 scripts/build_repo_export.py
```

输出：

- `repo_foods.json`：1,677 条记录，增加 `category` 字段（由原始分类文件名得到）；
- `repo_foods.csv`：同一份数据的 CSV；
- `repo_categories.csv`：61 个分类及数量；
- `repo_export_report.json`：校验结果、英文名覆盖率、重复名称等。

本快照中 `foodCode` 无重复，英文名 1,242 条（1242/1677）。

## 差异报告

```bash
python3 scripts/build_comparison.py
```

匹配方法：

- 名称只做 NFKC 全半角统一、去空白、去间隔号；
- 不做“均值/代表值”等名称变体推断；
- 只有两侧名称都唯一的 590 对进入无歧义数值比较；
- 同名但一侧有多条记录的 12 条官网记录单独写入 `ambiguous_matches.csv`，不强行比较；
- 26 个共有字段按名称一一映射；数值比较时容差为绝对 0.005 或相对 1e-6，
  并忽略官网数值里的单位后缀。

主要输出：

| 文件 | 用途 |
|---|---|
| `report.md` | 完整中文差异报告 |
| `summary.json` | 机器可读的汇总统计 |
| `food_matches.csv` | 590 对配对及每对差异计数 |
| `differences.csv` | 所有不一致单元格 |
| `field_comparisons.csv` | 所有 26×590 个单元格的对比 |
| `field_mapping.csv` | 官网字段 ↔ 仓库字段映射 |
| `per_field.csv` | 逐字段统计 |
| `unmatched_site_foods.csv` | 未匹配的官网食物 |
| `unmatched_repo_foods.csv` | 未匹配的仓库食物 |

名称匹配是保守的：官网许多名称带“均值/鲜/别名”等写法，仓库第 6 版名称也有变化，
所以未匹配的记录不代表一定不是同一种食物；它们只是没有进入本次严格数值对比。

## 数据字典

字段、标记含义、CSV 列说明和仓库字段对照见
[`docs/data_dictionary.md`](docs/data_dictionary.md)。

## 复现与更新

重新抓取官网（可能得到更新后的数据）：

```bash
python3 scripts/scrape_chinanutri.py --refresh-ids --workers 3 --delay 0.35 --save-html
```

强制重抓全部详情：

```bash
python3 scripts/scrape_chinanutri.py --force --workers 3 --delay 0.35 --save-html
```

更新仓库快照（需要 git）：

```bash
git clone --depth 1 --filter=blob:none --sparse \
  https://github.com/Sanotsu/china-food-composition-data /tmp/cfcd
cd /tmp/cfcd
git sparse-checkout set --no-cone \
  json_data_v3_20260825_qwen38max_kimi_k3_fixed_en
# 把该目录内容覆盖到本项目的 data/repo/source/，再执行：
python3 scripts/build_repo_export.py
python3 scripts/build_comparison.py
```

## Git 管理

项目根目录即为 Git 仓库。提交历史可用以下命令查看：

```bash
git log --oneline --stat
```

数据抓取、仓库整理、对比报告和文档分为独立提交，便于回退和复核。

## 已知限制

- 官网没有标注营养数据的版次；它与仓库明确标注的《中国食物成分表标准版（第 6 版）》
  数值不一致。项目只记录事实，不推断官网数据的确切版次。
- 仓库数据经过视觉模型识别、交叉校验和人工修正，仍可能存在识别错误；
  使用时请以原书/官网为准，并结合自身用途谨慎判断。
- 仓库 README 明确排除了婴幼儿食品；官网含有 59 条婴幼儿食品。
- 仓库原始文件不带单位；项目在字段对照表中补充了常用单位，仅用于阅读和对照。
- 官网有 2 条记录的“亚类”为空（官网本身为空）。
- 官网列表接口中英文名全部为空、图片全部为占位图；这反映的是站点现状，不是抓取遗漏。

## 版权与使用限制

- 官网数据：中国疾病预防控制中心营养与健康所、中国营养学会所有；
  网站声明未经允许不得用于商业目的。
- 仓库数据：README 说明版权归原作者所有，项目仅作个人学习研究之用；
  仓库未提供明确的 LICENSE 文件。
- 本项目代码部分是为完成上述个人研究任务而编写的抓取、整理、对比脚本。
  数据文件的使用、复制和再分发请自行确认版权许可。
