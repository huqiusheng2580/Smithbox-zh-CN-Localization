# 工作流程与工具说明

本文说明当前使用的本地化工具、四类资源的对齐规则、版本升级流程与打包清洗逻辑。

## 1. 工作区角色

| 路径 | 用途 | 是否用于分发 |
|---|---|---|
| `Assets/` | 中文资源工作副本（只改这里） | **是** |
| `tools/smithbox_l10n/` | 本地化工具核心模块 | 否 |
| `tools/l10n_app.py` | pywebview 桌面工具入口 | 否 |
| `tools/l10n_cli.py` | 等价命令行入口 | 否 |
| `tools/lmstudio_translate.py` | 旧版翻译脚本（仍可用） | 否 |
| `work/state/` | 英文基线 `baseline.json`、翻译记忆 `tm.json` | 否 |
| `work/translate/` | 每次翻译运行的 JSONL 与日志 | 否 |
| `work/package/` | 打包临时目录与剔除报告 | 否 |
| `reports/exports/` | 导出的中英对照 XLSX / JSON | 否 |
| `migration-backups/` | 每次写入前的文件备份 | 否 |
| `dist/` | 语言包 zip 与 SHA256 | 否（走 Release） |

英文原文始终从 **Smithbox 安装目录**读取，中文只写 **本仓库的 `Assets/`**，两者不会互相污染。

## 2. 环境要求

- Python 3.8 及以上；
- `openpyxl`（导出与回填）、`pywebview`（桌面界面）；
- LM Studio 本地服务，默认 `http://127.0.0.1:1234`，已加载所需模型；
- API Key 通过项目根目录的 `.env` 文件配置（已 gitignore，不会入库）：

```powershell
# 首次使用：复制示例文件并填入真实 key
Copy-Item .env.example .env
# 然后编辑 .env，把 sk-lm-your-key-here 换成真实 key
```

工具启动时会自动读取 `.env`，无需每次手动设置环境变量。也兼容传统的环境变量方式：

```powershell
$env:LM_STUDIO_API_KEY = '<你的本地 API Key>'
```

环境变量优先级高于 `.env` 文件。

## 3. 桌面工具（推荐）

```powershell
python tools/l10n_app.py
```

六个页面：

| 页面 | 作用 |
|---|---|
| 概览 | 四类资源的可译/已翻译/待译/不译统计，按文件明细 |
| 版本校验 | 记录英文基线、对比新版本、列出新增/改动/删除 |
| 导出对照 | 按分类导出 XLSX + JSON（可只导待译），也可把改好的 XLSX 回填 |
| 模型翻译 | 调用本地模型，按分类去重翻译并自动回填，可随时停止 |
| 打包发布 | 清洗 mod 多余词条，自动生成三类语言注册，生成 zip 与 SHA256，可一键部署 |
| 设置 | 安装目录、翻译目标语言、服务地址、模型、超时、分片长度、工具界面语言 |

界面支持 **中文 / English** 双语，在「设置」→「工具界面语言」中切换，偏好保存在 `.l10n.json`。

「翻译目标语言」独立于工具界面语言，支持 Smithbox 已定义的非英文 Param 语言。它决定目标资源目录、枚举 `Language` 节点、模型提示词、翻译记忆和发布文件名；不同语言的翻译记忆分别保存，不会互相复用。

长任务在后台线程执行，进度与日志实时推送到界面底部控制台，界面不会卡死。

## 4. 命令行（等价能力）

```powershell
python tools/l10n_cli.py status                 # 覆盖率统计
python tools/l10n_cli.py --target-language Japanese status  # 临时切换到日文
python tools/l10n_cli.py baseline               # 记录当前英文基线
python tools/l10n_cli.py check                  # 对比基线，输出变化明细
python tools/l10n_cli.py check --save-baseline  # 确认后把基线更新到当前版本
python tools/l10n_cli.py export --category all  # 导出全量对照表
python tools/l10n_cli.py export --category ui --todo
python tools/l10n_cli.py translate --category enum --limit 200
python tools/l10n_cli.py apply --category ui --xlsx reports\exports\xxx.xlsx
python tools/l10n_cli.py package --version 3.0.0
python tools/l10n_cli.py deploy                 # 覆盖到安装目录
```

`--install` 可临时指定其他安装目录，用于对比多个 Smithbox 版本；`--target-language` 可临时覆盖设置中的翻译目标语言，需放在子命令之前。

## 5. 新版本 Smithbox 发布后的流程

1. 安装新版 Smithbox（保留旧版备份），确认 `Assets/Localization/English` 与新 `PARAM/ER` 已更新；
2. 打开工具 → 「版本校验」→「记录当前版本」建立基线（首次）；
3. 之后每次升级，点「校验变化」：工具重新扫描安装目录的英文原文，与基线比对，列出新增、改动、删除；
4. 「导出对照」勾选「只导出待翻译条目」，得到待译清单；
5. 「模型翻译」按分类翻译并自动回填，或导出 XLSX 人工改完再回填；
6. 「打包发布」生成语言包，必要时「部署到安装目录」直接覆盖测试。两者都会保留已有注册，并自动生成/更新当前目标语言的以下项目：
   - `Assets/Localization/Languages.json`：程序界面语言；
   - `Assets/PARAM/Annotation Languages.json`：PARAM 注释语言；
   - `Assets/PARAM/ER/Row Import Languages.json`：行导入语言；
   - 英文及目标语言的 `System-Languages.json`：程序语言下拉框显示名称。

基线只记录英文原文的指纹，改中文不会误报为源文变化；差异明细写入 `work/changes/<时间戳>/changes.json`。

## 6. 四类资源与对齐规则

| 分类 | 文件 | 槽位键 | 说明 |
|---|---|---|---|
| 界面 UI | `Assets/Localization/<目标语言>/*.json` | `Key` | 与英文 `Localization/English` 按 Key 配对 |
| PARAM 注解 | `.../Param Annotations/<目标语言>/*.json` | `Field + Name/Description`，另有参数级 `Description` | 顶层 `Name` 是参数标识符，不翻译 |
| PARAM 枚举 | `.../Param Enums/*.json` | `Options[].Key` + `Names/Descriptions` | 多语言同文件，按目标 `Language` 写入译文块 |
| PARAM 行名称 | `.../Param Row Names/<目标语言>/*.json` | `Entries[].ID` + 槽位序号 | 同一行可有多个槽位，按序号对齐 |

对齐一律使用语义键（Key / Field / Option Key / ID+槽位），不使用数组下标，因此版本升级导致顺序变化时仍能配对。

条目状态含义：

| 状态 | 含义 | 是否计入覆盖率 |
|---|---|---|
| 已翻译 | 译文非空且与英文原文不同 | 是（分子） |
| 待翻译 | 译文缺失或仍为英文 | 是（分母） |
| 不译项 | 纯符号、纯数字、`Item_20_plus` 一类内部标识符 | 否 |
| mod 多余 | 中文侧有、英文侧没有的条目 | 否，打包时剔除 |
| 无英文参照 | 英文侧完全没有对应文件（19 个仅中文界面文件） | 否，整份保留 |

## 7. 翻译记忆与断点续跑

- 译文按「英文原文 → 中文」写入 `work/state/tm.json`，按分类隔离；
- 每次翻译先查翻译记忆，命中的句子不再请求模型；
- `work/main/official_tm.json`（官方简中对照）作为第二优先级来源，命中后同样写入记忆；
- 因此中断后重开会话可以直接续跑，重复句子的模型消耗为 0；
- 已验证占位符、printf、换行、枚举数字前缀的译文才会被复用，不合格的会重新翻译。

每次运行的 `plan.json`、`translations.jsonl`、`skipped.jsonl` 保存在 `work/translate/<时间戳>-<分类>/`。

## 8. 打包清洗规则

`tools/smithbox_l10n/package.py` + `model.filter_extra` 的规则写死在代码里，任何版本都可复用：

1. 中文侧存在、英文侧不存在的 **条目 / 字段 / 选项 / 行 ID** 一律剔除（mod 新增词条）；
2. 行名称中 **英文槽位为空、中文有值** 的位置视为 mod 追加，清空该槽位；
3. 英文侧完全没有对应文件时（`Developer-ImGui.json` 等 19 个仅中文界面文件）整份保留，不做条目级清洗；
4. 清理只在 `work/package/<时间戳>/Assets` 副本上进行，**不修改工作副本**；
5. 剔除数量与涉及文件写入同目录 `excluded.json`，界面会显示汇总。

zips 顶层为 `Assets/`，解压覆盖到 Smithbox 安装目录即可。

## 9. 回填与备份

- 回填前自动把被覆盖文件复制到 `migration-backups/<时间戳>/<分类>/`；
- 写回采用「读原文 → 改内存 → 原子替换」，保留原文件的换行风格（现有资源为 CRLF）与结尾换行；
- 结构缺失时（新版本新增文件或字段）自动按英文侧补齐，再写入中文，避免出现空白或残缺 JSON；
- 回填后建议再跑一次 `status`，确认待译数量下降且结构校验无异常。

## 10. XLSX 格式

导出列固定为：`分类 | 文件 | 键 | 英文 | 中文 | 状态`。

回填读取同一格式，按「文件 + 键」精确定位，只写入「中文」列非空的行；表头缺少这三列会直接报错，不会猜测位置。

## 11. Git 边界

纳入版本控制：

- `Assets/` 之外的脚本、文档、术语对照表；
- `tools/` 下全部代码（含界面文件）。

默认排除（见 `.gitignore`）：

- `Assets/`、`dist/`、`legacy/`、`reports/`、`migration-backups/`；
- `work/*`（仅保留 `work/main/official_tm.json`）；
- `.l10n.json`、日志、缓存与密钥。

## 12. 旧脚本

`tools/lmstudio_translate.py` 仍可独立运行，用于按自定义映射文件翻译；提示词与格式校验已改为从 `smithbox_l10n.llm` 导入，与新工具保持一致。

```powershell
python tools/lmstudio_translate.py --mapping <去重任务.json> --run-dir work/<任务名> --no-xlsx
```

参数含义见脚本 `--help`；新任务优先使用桌面工具或 `l10n_cli.py`。
