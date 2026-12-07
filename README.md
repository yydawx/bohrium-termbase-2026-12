# 玻尔 AI 产品挑战赛 · 12 月赛 · 专业领域中英术语库建设

这是一个可复用的术语库建设 Skill，以及它在三个公开案例上的实际运行产物。

- 赛题：`challenge-4ca18f1d` / ARMI:2612.000035v8
- 领域：材料科学 · 多孔材料的气体吸附与孔结构表征
- 运行方式：离线来源卡 + `sources.json`；不联网、不读取未提供的全文

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 入口：触发条件、输入输出契约、三种模式、硬规则 |
| `SUBMISSION.md` | 参赛提交说明（好任务 / 好作品 / 好效果） |
| `scripts/termbase.py` | 只用标准库的实现：build / audit / maintain + 交叉引用校验 |
| `resources/rules.md` | 证据等级、状态、合并、来源同一性、技术边界 |
| `resources/schema.json` | 输出字段与校验规则的可读 schema |
| `templates/` | 七类输出的空模板 |
| `examples/C02-mini/` | 两术语的最小示例（示意，不是官方答案） |
| `submission/src/reproduce.py` | Harbor replay 真实入口：归一化 `/input/case.json` 并调用 Skill |
| `actual/C01/` | 审计案例：旧表 + 证据 + 来源 + 输出 |
| `actual/C02/` | 建表案例：6 个概念 + 来源 + 输出 |
| `actual/C03/` | 维护案例：合并/修订/新增 + 输出（当前 7 术语库） |
| `actual/shared/` | 所有案例共用的 `sources.json` 与来源卡 |

## 实际运行结果

| 案例 | 模式 | 结果 |
|---|---|---|
| C02 | build | 6 条术语全部 collected；13 条证据；6 个来源；校验通过 |
| C01 | audit | 7 条旧表条目：6 collected + 1 pending（“中孔/介孔”重复且只有术语出现证据）；2 项变更；校验通过 |
| C03 | maintain | 7 条术语全部 collected；6 项变更（合并、孔容边界、50 nm 边界、新增回滞环、来源同一性、未取得全文说明）；14 条证据；校验通过 |

当前术语库以 `actual/C03/outputs/C03/terms.json` 为准；每条术语都带 `evidence_ids`，可在 `actual/C03/outputs/C03/evidence.json` 与 `sources.json` 中逐条回查。

## 复现

```bash
python3 scripts/termbase.py run --input actual/C02/input.json --out /tmp/termbase-C02 \
  --model "<实际模型>" --harness "<实际 harness>"
python3 scripts/termbase.py validate --dir /tmp/termbase-C02

python3 scripts/termbase.py run --input actual/C01/input.json --out /tmp/termbase-C01
python3 scripts/termbase.py validate --dir /tmp/termbase-C01

python3 scripts/termbase.py run --input actual/C03/input.json --out /tmp/termbase-C03
python3 scripts/termbase.py validate --dir /tmp/termbase-C03
```

## 来源与边界

- 英文定义优先使用 IUPAC 2015 Technical Report；中文术语与用法参考 GB/T 19587-2017、GB/T 21650.2-2008、百科词条和转载教程。
- 百科词条与转载页是二级来源，只用于中文用法核对；概念定义以 IUPAC / 国标为准。
- S05 是网易号转载页，S06 只登记其标注的原始发布入口；两者是同一材料，不重复计数。
- 中文回滞环用法来自转载节选，未取得原始全文；run-log 与 summary 如实记录。
- 不包含账号、令牌或未公开材料。

## GitHub 链接

公开仓库：https://github.com/yydawx/bohrium-termbase-2026-12  
`GITHUB_URL.txt` 的第一行即该链接，第二行指向 `SKILL.md`。
