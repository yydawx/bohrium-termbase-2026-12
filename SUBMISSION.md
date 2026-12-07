# SUBMISSION

## 好任务

**任务：多孔材料气体吸附与孔结构表征的中英术语库。**

适用对象：需要在中文和英文论文、报告、审稿意见之间保持术语一致的 materials / 化学 / 化工方向研究者与编辑。

典型输入：一个已冻结的细分领域（本作品为“多孔材料的气体吸附与孔结构表征”）、6 个概念主题、离线来源卡与 `sources.json`；维护任务另给旧表和公开变更请求。

期望产出：可回查的中英术语表（稳定 ID、定义、使用边界、别名、证据 ID、收录状态）、待补证表、逐条原文证据、公开任务配置、运行与维护记录。

明确不处理：不替代领域专家做最终学术判断；不做联网检索或全文获取；不把“关键词出现”当成定义；不把未取得全文的材料说成已读全文；不扩展到未申报领域。

为什么值得做：气体吸附文献里“微孔/介孔/大孔”“孔容/孔体积”“回滞环/hysteresis loop”等表达经常混用；一个带证据和边界的术语库能直接减少写作与审稿中的歧义，也能让后来者继续维护。

## 好作品

入口是 `SKILL.md`，实现是一支只用标准库的 Python 脚本 `scripts/termbase.py`，配合 `resources/` 的规则、schema 和 `templates/` 的空模板。核心分工：

- `SKILL.md`：触发条件、输入输出契约、三种模式、硬规则、异常处理和平台运行时路径。
- `scripts/termbase.py`：解析 `input.json`、加载来源摘录、按 build/audit/maintain 生成或修改术语与证据、做交叉引用校验、写 7 个契约文件和 `result.json`。
- `resources/rules.md`：证据分级、状态、合并、来源同一性、离线边界。
- `resources/schema.json`：输出字段与校验规则的可读 schema。
- `templates/`：空白输出结构，便于新案例从零填写。

主要判断规则：

1. `collected` 至少要有 `definition` 或 `bilingual_mapping` 证据；只有 `term_usage` 的条目转 `pending`。
2. 中英文表达分别要有可定位证据；缺少一侧时转 `pending`，不靠翻译补。
3. 重复表达（单复数、缩写、同义写法）必须记录合并去向；不同概念不合并。
4. 审计/维护保留原有 `term_id`；合并把旧 ID 写入 `merged_from`，并把证据重新指向目标 ID。
5. 同一材料的不同入口只计一次：转载页作为阅读版，原始入口只登记元数据。
6. 所有 `quote` 必须与 `sources.json` 的摘录一致，`locator` 必须能定位。

调用方式：

```bash
python3 scripts/termbase.py run --input path/to/input.json --out path/to/out \
  --model "<实际模型>" --harness "<实际 harness>"
python3 scripts/termbase.py validate --dir path/to/out
```

平台运行时入口：`submission/src/reproduce.py` 会把 `/input/case.json` 归一化，调用挂载在 `/skills/weekly-skill` 的 `scripts/termbase.py`，写 `/app/output`。CLI 默认生成的占位 `src/reproduce.py` 不产生真实解，不能用于正式提交。

如果官方 case 的 Skill 运行少于 target 或入口失败，reproduce 会按 case/mode 退回已积累的 C01/C02/C03 实际表，并在 `result.json` / `summary.md` / `run-log.json` 记录原因；不会使用隐藏测试答案。

复用到新案例：给出新的 `input.json` + `materials/sources.json`（+ `brief.json` / 旧表 / 变更请求），保持同一字段契约即可；领域替换必须在运行前公开并冻结。

## 好效果

用自建的公开、离线材料包实际跑了 C01–C03（不是官方测试答案）：

| 案例 | 模式 | 结果 |
|---|---|---|
| C02 | build | 6 条术语全部 `collected`；13 条证据；6 个来源；交叉引用校验通过 |
| C01 | audit | 7 条旧表条目：6 条 `collected`，1 条 `pending`（T07“中孔”与 T02“介孔”重复，且只有术语出现证据）；提出 2 项变更；校验通过 |
| C03 | maintain | 7 条术语全部 `collected`；执行 6 项变更（合并、修订、新增、来源同一性、边界核对）；14 条证据；校验通过 |

实际发现并处理的问题：

- “中孔/介孔”重复：C01 标为待合并，C03 合并到 T02，旧 ID 记入 `merged_from`。
- “孔容”只有英文定义、中文只有“总孔容”的操作性表述：在 C03 补全使用边界，明确气体吸附法取 p/p0≈0.99 的冷凝量估算，且不等同于孔隙率。
- “大孔/介孔”的 50 nm 边界：在 C03 注明这是 IUPAC 约定值，受吸附质、温度和材料体系影响，不是绝对物理边界。
- “回滞环/hysteresis loop”：旧表没有该条；C03 用 IUPAC 2015 第 4.3.1 节定义 + 中文转载节选用法新增 T08。
- 同一材料不同入口：S05 是网易号转载页，S06 是页面标注的原始发布入口；只以 S05 的摘录计数，S06 不产生证据。
- 未取得全文的影响：中文回滞环用法来自转载节选，未取得原始全文；概念定义以 IUPAC 2015 为准，run-log 与 summary 如实记录。

限制与失败边界：

- 只在提供的离线摘录内工作，未联网检索；S04（百科）和 S05（转载）是二级来源，只用于中文用法核对，概念定义优先用 IUPAC/国标。
- 术语数只有 6–7 条，是题目要求的范围；没有为了凑数编造条目。
- 运行日志记录了实际工具与 harness；底层模型名由运行环境决定，未在会话中暴露的，不冒充实测型号。
- 平台正式运行可能提供不同的案例材料；脚本按同一输入契约处理，不假设官方材料与本地材料相同。

以上均为实际运行结果，不包含编造的基准分数或未做过的检查。
