# 工作流程与脚本说明

本文说明如何继续翻译、恢复中断任务、更新分发包和回滚错误。

## 1. 工作区角色

| 路径 | 用途 | 是否用于分发 |
|---|---|---|
| `Assets/` | 当前 Smithbox 3.0.0 中文资源镜像 | **是** |
| `legacy/` | 2.2.6 旧版参考文本 | 否 |
| `reports/` | XLSX 索引与翻译结果 | 否 |
| `tools/` | 可执行维护脚本 | 否 |
| `work/` | JSONL 译文、任务状态和报告 | 否 |
| `migration-backups/` | 各次写入前备份 | 否 |

所有对 Smithbox 安装目录的写入都应先有备份，再更新 `Assets/` 分发包，避免只修改一边。

## 2. 本地模型要求

- LM Studio 本地服务，默认 `http://127.0.0.1:1234`；
- 已加载 `hy-mt2-1.8b`；
- Python 3，安装 `openpyxl`；
- 通过环境变量提供 API Key。

PowerShell 示例：

```powershell
$env:LM_STUDIO_API_KEY = '<你的本地 API Key>'
python tools/lmstudio_translate.py --check
```

不要把真实 Key 写入 README、脚本、JSONL 或 Git。

## 3. 翻译命令

```powershell
python tools/lmstudio_translate.py `
  --mapping <去重任务.json> `
  --run-dir work/<任务名> `
  --no-xlsx
```

主要参数：

| 参数 | 默认值 | 用途 |
|---|---:|---|
| `--model` | `hy-mt2-1.8b` | 本地翻译模型 |
| `--timeout` | 90 秒 | 单片超时后跳过该条，继续下一条 |
| `--chunk-chars` | 900 | 长文本分片长度 |
| `--max-output-tokens` | 1024 | 单片最大输出，实际还会按源文长度收紧 |
| `--shard-size` | 100 | 每处理多少条保存状态/更新工作簿 |
| `--max-consecutive-failures` | 10 | 连续失败达到阈值后暂停 |
| `--retry-skipped` | 关闭 | 重试此前跳过的 ID |
| `--ids` | 无 | 只处理逗号分隔的指定 ID |
| `--limit` | 无 | 限制本轮处理条数 |
| `--check` | 关闭 | 仅检查连通性和模型是否存在 |
| `--no-xlsx` | 关闭 | 不更新工作簿，适用于补充任务 |

脚本逐条追加 `translations.jsonl`，失败写入 `skipped.jsonl`，状态写入 `state.json`。中断后使用相同 `--mapping` 和 `--run-dir` 再运行即可续跑。

## 4. 输入映射格式

最小格式：

```json
{
  "masters": [
    {
      "id": 1,
      "category": "ROW_NAME",
      "source": "Retrieve lost runes",
      "indexes": []
    }
  ],
  "reusable": []
}
```

实际回填任务还应在每条 master 中保留位置元数据：

- UI / 注解 / 枚举：文件和键；
- 行名称：文件、行 ID、`Entries` 数组槽位；
- 同一原文的全部出现位置。

`id` 必须在任务内唯一；续跑时脚本会核对已有译文的 `source` 与当前映射是否一致。

## 5. 去重原则

只合并同一分类内英文原文完全相同且格式兼容的文本。不要仅凭相似度合并：

- 同名不同语境可能需要不同译法；
- 占位符不同不能直接复用；
- 技术注解与游戏物品名即使字面相同，也应先确认语义；
- 改写过的英文不能直接套用旧中文。

去重减少的是模型调用量，回填时仍必须覆盖全部原始位置。

## 6. 回填与校验

回填前应：

1. 确认翻译任务已完成或明确接受部分完成状态；
2. 检查 `state.json` 的 completed / skipped / unattempted；
3. 逐条验证占位符、printf、换行和枚举数字前缀；
4. 按位置元数据对位，不能仅做全局字符串替换；
5. 备份即将覆盖的文件。

回填后应：

- 重新解析全部受影响 JSON；
- 检查中文覆盖率和仍为英文的高频文本；
- 随机抽样并重点复核游戏专名；
- 同步 `Assets/` 分发包；
- 比较分发包与安装目录的文件哈希。

## 7. XLSX 工作簿

工作簿位于 `reports/Smithbox_3.0.0_待翻译索引.xlsx`，主要工作表：

- `待翻译`：尚未处理的去重文本；
- `翻译结果`：译文及 token、重复位置、需复核标记；
- `出现位置`：翻译 ID 对应的文件和键；
- `可复用重复项`：可直接复用已有译文的位置；
- `统计`：去重和字符量统计。

工作簿用于审阅，不是唯一数据源。恢复和回填应以 JSONL 与映射文件为准。

## 8. 备份与恢复

`migration-backups/` 不入 Git。每次写入使用独立时间戳目录，部分早期备份保留完整相对路径，部分注解/行名称备份只保存对应类别的文件名。

恢复前先确认备份所属资源类别和写入批次，不要把整个备份根目录直接覆盖到 Smithbox。若不确定，先复制到临时目录核对文件结构。

## 9. Git 使用边界

建议纳入版本控制：

- `Assets/` 当前分发资源；
- `docs/`、`README.md`、`tools/`；
- `work/` 中的 JSONL 译文和状态；
- `reports/` 工作簿。

默认排除：

- `migration-backups/`；
- 运行日志、Python 缓存和临时文件；
- 测试运行目录；
- API Key、`.env` 和密钥文件。

Git 用于跟踪当前有效状态，完整历史备份仍由 `migration-backups/` 承担。
