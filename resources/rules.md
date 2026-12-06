# 术语库规则

## 1. 证据等级

| support_type | 含义 | 能否单独支撑 collected |
|---|---|---|
| `definition` | 来源直接给出定义、分类或计算规则 | 能（配合另一语言表达的证据） |
| `bilingual_mapping` | 同一来源同时出现中英文表达（最好带定义） | 能 |
| `term_usage` | 来源只出现术语，未给出定义 | 不能；只能作为用法旁证 |

`collected` 至少要有 1 条 `definition` 或 `bilingual_mapping`。只有 `term_usage` 的条目必须进入 `pending.json`，理由写“仅有术语出现，未核实定义”。

## 2. 中英文支持

- 每个 `collected` 术语的中文和英文表达都要有可定位证据。
- 只有一侧有证据时，不要用翻译补另一侧；转 `pending`，理由写明缺哪一侧。
- 如果两个语言版本来自不同来源，`concept_note` 要说明对应关系，避免把不同概念强行配对。

## 3. 引文与位置

- `quote` 必须是来源摘录中的短句，逐字一致；不得把编者转述、概括或翻译放进 `quote`。
- `locator` 必须能定位：章节号、页码、条款、段落标题或来源卡中的摘录 ID。
- 只读摘要、关键词、转载节选或二手词条时，在 `read_scope` 和 `concept_note` 中写明，不得声称读过全文。
- `source-cards/` 与 `sources.json` 是同一份材料的阅读版与结构化版，不能重复计数。

## 4. 来源同一性

- 同一论文的转载页、预印本、出版社页面是同一 `work` 的不同入口；只选一个作为证据来源，其余只登记元数据。
- 用 `relation: same_work_as Sxx` 标记；被标记的来源不产生证据。
- 二手来源（百科、转载、教程）可以用于中文用法核对，但概念定义优先采用标准、综述或原始论文。

## 5. 状态与待补证

- `collected`：整理者已收录；这不是第三方评审通过，评审状态另行记录。
- `pending`：证据不足、来源冲突、概念对应不清或缺少语言侧证据；`status_reason` 必须具体到缺什么。
- 目标条数只是范围控制；允许少于目标并说明原因，不得编造条目凑数。
- 没有待补证或变更时，也要保留空的 `pending.json` / `changes.json` 数组文件。

## 6. 合并、修订与维护

- 审计与维护保留原有 `term_id`。
- 合并保留目标 ID，旧 ID 写入 `merged_from`；证据重新指向目标 ID。
- 修订保存 `before` 与 `after`；只改边界或定义时也要记录理由。
- 新增条目必须有证据；证据不足时直接进 `pending`。
- 同一概念的单复数、缩写、同义写法可以合并；不同概念不得合并。
- 变更记录包含 `change_id`、`type`、`target_term_id`、`before`、`after`、`reason`、`evidence_ids`。

## 7. 技术边界

- 只使用提供的离线材料；不联网、不调用外部数据库、不读未提供的全文。
- 生成物只收文本类文件；不写账号、密码、令牌或 API Key；不使用符号链接。
- 建议上限：50 个文件、单文件 500 KB、总计 2 MB。
- 运行记录要写实际模型、harness、工具、时间、人工修订和已知限制。

## 8. 校验清单

- `term_id`、`evidence_id`、`source_id`、`excerpt_id` 唯一。
- 每条证据的 `term_id` 存在；`source_id`/`excerpt_id` 存在；`quote` 与来源摘录一致；`locator` 非空。
- `pending.json` 是 `terms.json` 中 `status=pending` 的子集。
- `changes.json` 的变更类型在允许集合内；合并记录旧 ID；修订有前后值。
- `collected` 条目没有重复的中英文表达；重复项要么合并，要么转 `pending`。
