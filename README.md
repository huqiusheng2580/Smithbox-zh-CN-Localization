# Smithbox 3.0.0 简体中文本地化

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

面向 **Smithbox 3.0.0 / 艾尔登法环（Elden Ring）** 的非官方简体中文资源项目。整合旧版翻译、游戏官方简中文本与本地模型翻译，并保留可复核、可恢复、可持续维护的工作记录。

**[English README](README_EN.md)** | [工作流程](docs/workflow.md) | [术语规范](docs/localization-guide.md)

> 本项目不是 Smithbox 或游戏官方发布的语言包。语言包文件不进 Git，统一通过 **Releases** 分发；仓库只保留可复用的脚本、文档和术语对照。

## 快速使用

1. 在 **Releases** 下载最新的 `Smithbox-3.0.0-zh-CN-Assets.zip`。
2. 关闭 Smithbox，备份安装目录原有的 `Assets/`。
3. 把压缩包里的 `Assets/` 覆盖到 Smithbox 3.0.0 安装目录，选择覆盖同名文件。
4. 重新启动 Smithbox，检查界面、参数注解、枚举和行名称。

语言包只包含 `Assets/Localization/Chinese`、`Assets/PARAM/ER` 以及 `Assets/PARAM` 根目录配置，不包含其他游戏数据、模型、纹理或 regulation 缓存。

## 当前进度

快照日期：**2026-12-25**，由本地工具 `python tools/l10n_cli.py status` 实测。

| 资源 | 可译位置 | 已汉化 | 覆盖率 | 备注 |
|---|---:|---:|---:|---|
| 界面 UI | 21,556 | 21,275 | 98.70% | 剩余 281 条多为单词条、缩写与技术名词 |
| PARAM 注解 | 13,843 | 13,757 | 99.38% | 剩余 86 条为长技术描述 |
| PARAM 枚举 | 3,572 | 2,591 | 72.54% | 新增 962 条英文 `Descriptions` 待译 |
| PARAM 行名称 | 113,186 | 113,174 | 99.99% | 剩余 12 条为符号占位 |
| **合计** | **152,157** | **150,797** | **99.11%** | |

口径说明：统计只计入英文侧存在、需要翻译的槽位。另有 371 处行名称属于不译项（`...`、空白、`Item_20_plus` 一类内部标识符），不计入分母；19 个仅中文存在的界面文件没有英文参照，整份保留但不计入统计。

与早期 README 的差异来自两点：一是把 Smithbox 3.0.0 新增的枚举 `Descriptions`（962 条纯英文）纳入统计，枚举覆盖率因此从 99.0% 降到 72.5%；二是把纯符号与内部标识符单独归为「不译项」，不再算作缺失。

- 行名称官方文本直接匹配 **2,874 个位置**，模型翻译去重后 **24,896 条**，方括号专名定向补译 **548 条**，后续专名词典与去重规则再修正约 **4,900 处**。
- 2026-12-25 一轮按原文重建：把官方对照中 **9,619 条**可用名称和 **900 余条**补充术语组成翻译表，对 **3,700 个**残留缺陷位置重新按英文原文生成，消除英文残留、重复前缀与模型扩写。
- 全部 **929 个 JSON** 已重新解析通过。
- 详细统计、token 消耗和准确率说明见 [翻译状态与质量评估](docs/translation-status.md)。

## 本地工具

```powershell
python tools/l10n_app.py     # pywebview 桌面工具（推荐）
python tools/l10n_cli.py status   # 等价的命令行入口
```

界面包含概览、版本校验、导出对照、模型翻译、打包发布、设置六个页面，覆盖「新版本比对 → 提取待译 → 翻译回填 → 清洗打包 → 部署验证」全流程。核心能力：

- **多语言界面**：工具本身支持中文 / English，在「设置」中切换；
- **翻译目标语言**：可选择 22 种 Smithbox Param 语言，独立管理资源目录、提示词和翻译记忆；
- **版本校验**：只记录英文原文指纹，Smithbox 升级后重新扫描安装目录即可列出新增、改动、删除；
- **对照导出**：按大分类导出中英对照的 XLSX 与 JSON，也可把改好的表格回填；
- **翻译记忆**：中文存入 `work/state/tm.json`，其他语言按语言分目录保存，重开会话可续跑且不会串用译文；
- **打包清洗**：目标语言侧多出、英文侧不存在的 mod 词条在打包时自动剔除，规则固定在代码里可复用；
- **自动语言注册**：发布与部署自动生成程序界面、PARAM 注解、行导入注册及程序语言显示名称。

详见 [工作流程与工具说明](docs/workflow.md)。

## 开发者：接入自己的翻译 API

本工具默认使用 LM Studio 本地服务，翻译后端是标准的 OpenAI 兼容接口，很容易替换：

**方案一：换 OpenAI 兼容服务**

修改 `.env` 填入你的 API Key，然后在「设置」中修改服务地址和模型名即可。支持 OpenAI、DeepSeek、Qwen、本地 vLLM 等任何实现 `/v1/chat/completions` 的服务。

**方案二：完全自定义翻译器**

编辑 `tools/smithbox_l10n/llm.py`，替换 `Client` 类，保持 `translate(source, category)` 方法签名不变即可接入 Google Translate、DeepL 或任意自定义流程。占位符校验、术语规范、翻译记忆等基础设施会自动保留。

**方案三：纯人工翻译**

导出待译 XLSX → 人工填写「译文」列 → 回填，全程不依赖模型。

详细说明见 [英文 README](README_EN.md#for-developers-custom-translation-apis)。

## 目录结构

```text
翻译项目/                  # Git 只跟踪脚本、文档与术语对照
├─ docs/                  # 状态、工作流程、术语与复核规范
├─ tools/                 # 本地化工具
│  ├─ l10n_app.py         # pywebview 桌面工具入口
│  ├─ l10n_cli.py         # 命令行入口
│  ├─ web/                # 界面（index.html / app.js / style.css）
│  ├─ smithbox_l10n/      # 核心模块：扫描、基线、导出、翻译、回填、打包
│  └─ lmstudio_translate.py  # 旧版映射翻译脚本（仍可用）
├─ work/
│  └─ main/
│     └─ official_tm.json # 官方简中对照表（术语基准）
├─ .gitignore
├─ .gitattributes
└─ README.md

本地保留、不入 Git：
├─ Assets/                # 语言包，打包后经 Release 分发
├─ dist/                  # 打包产物（zip + SHA256）
├─ legacy/                # 2.2.6 旧版参考资源
├─ reports/               # 待翻译索引、导出对照表
├─ work/state/            # 英文基线 baseline.json、翻译记忆 tm.json
├─ work/translate/        # 每次翻译的 JSONL 与日志
├─ work/package/          # 打包临时目录与剔除报告
├─ migration-backups/     # 写入前备份
└─ .l10n.json             # 本地路径与模型参数
```

## 打包与发布

```powershell
# 1. 生成语言包（自动清洗 mod 多余词条）
python tools/l10n_cli.py package --version 3.0.0

# 2. 发布到 GitHub Releases（需先 gh auth login）
gh release create v1.0.0 dist\Smithbox-3.0.0-zh-CN-Assets.zip `
  --title "v1.0.0 简体中文语言包" --notes "覆盖 Smithbox 3.0.0 的 Assets 目录"
```

产物为 `dist/Smithbox-3.0.0-zh-CN-Assets.zip` 与 `dist/SHA256SUMS.txt`，zip 顶层是 `Assets/`。清洗报告保存在 `work/package/<时间戳>/excluded.json`。

## 翻译策略

1. **结构对齐**：按文件、键、行 ID 和槽位对齐，不仅按显示文本替换。
2. **旧译复用**：仅复用英文原文未变化且通过占位符检查的译文。
3. **官方优先**：物品名、状态名和游戏专名以官方简中文本为准。
4. **去重翻译**：同一分类、同一英文原文只翻译一次，再展开到所有位置。
5. **本地模型**：使用 LM Studio 本地模型，逐条保存，可断点续跑。
6. **自动校验**：检查 JSON、占位符、printf 标记、换行和枚举数字前缀。
7. **重点复核**：优先处理高频词、游戏专名、不可直译提示和长技术描述。

## 质量结论

已完成主体资源（界面、注解、枚举）的语义质量**估算约 95%–98% 可直接使用**；行名称经 2026-12-25 一轮按原文重建后，估算**约 92%–96%**，整体约 **93%–97%**。这些区间来自随机抽样、重点术语扫描和缺陷统计，不是完整人工验收结果。结构校验通过不代表语义必然正确。

行名称残留的不翻译项（`...`、空白、单字母、`Item_*_plus` 内部标识符、调试标签）不计入缺陷；重建后的主要风险是复合名称的语序（如 `X of Y` 按原顺序拼接）和少数专名音译取舍。

详见 [质量评估](docs/translation-status.md#准确率估算) 和 [术语与复核规范](docs/localization-guide.md)。

## 维护入口

- [English README](README_EN.md)
- [工作流程与工具说明](docs/workflow.md)
- [术语与本土化规范](docs/localization-guide.md)
- [翻译状态与质量评估](docs/translation-status.md)
- [2026-12-25 会话总结与后续待办](docs/session-2026-12-25.md)
- [官方简中对照表](work/main/official_tm.json)
- [桌面工具入口](tools/l10n_app.py)
- [命令行入口](tools/l10n_cli.py)
- [旧版翻译脚本](tools/lmstudio_translate.py)

## 开源协议

本项目采用 **MIT License**，详见 [LICENSE](LICENSE)。

**游戏内容版权说明**：Smithbox / 艾尔登法环的英文与中文文本版权归 FromSoftware、Bandai Namco 及 Smithbox 贡献者所有。MIT 协议仅适用于本仓库提供的工具、脚本、文档和翻译工作流程，不适用于游戏资源本身。

## 数据与安全

- API Key 通过项目根目录 `.env` 配置，已加入 `.gitignore`，不会提交到仓库；`.env.example` 为入库的示例模板。
- 工具启动时自动读取 `.env`，也兼容 `$env:LM_STUDIO_API_KEY` 环境变量（优先级更高）。
- `Assets/`、`legacy/`、`reports/`、`work/*/`、`migration-backups/`、`dist/`、`.l10n.json` 均已加入 `.gitignore`，只在本地保留。
- `migration-backups/` 保存各阶段写入前文件；恢复时应按对应备份的路径关系复制，不要整目录混用。
- `work/translate/*/translations.jsonl` 与 `work/state/tm.json` 是断点续跑和重新回填的重要依据，请勿只保留最终 JSON 而删除这些记录。
- 游戏原文及相关素材权利归原权利人；本项目仅作为个人本地化和研究记录。
