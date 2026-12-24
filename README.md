# Smithbox 3.0.0 简体中文本地化

面向 **Smithbox 3.0.0 / 艾尔登法环（Elden Ring）** 的非官方简体中文资源项目。整合旧版翻译、游戏官方简中文本与本地模型翻译，并保留可复核、可恢复、可持续维护的工作记录。

> 本项目不是 Smithbox 或游戏官方发布的语言包。语言包文件不进 Git，统一通过 **Releases** 分发；仓库只保留可复用的脚本、文档和术语对照。

## 快速使用

1. 在 **Releases** 下载最新的 `Smithbox-3.0.0-zh-CN-Assets.zip`。
2. 关闭 Smithbox，备份安装目录原有的 `Assets/`。
3. 把压缩包里的 `Assets/` 覆盖到 Smithbox 3.0.0 安装目录，选择覆盖同名文件。
4. 重新启动 Smithbox，检查界面、参数注解、枚举和行名称。

语言包只包含 `Assets/Localization/Chinese`、`Assets/PARAM/ER` 以及 `Assets/PARAM` 根目录配置，不包含其他游戏数据、模型、纹理或 regulation 缓存。

## 当前进度

快照日期：**2026-12-25**。行名称翻译与专名校正已完成，以下为已写入资源的覆盖率。

| 资源 | 已中文 / 总位置 | 覆盖率 | 状态 |
|---|---:|---:|---|
| 界面 UI | 21,275 / 21,615 | 98.4% | 已完成主体翻译和术语复核 |
| PARAM 注解 | 13,582 / 13,668 | 99.4% | 已回填并校验 |
| PARAM 枚举 | 2,591 / 2,618 | 99.0% | 已回填并校验 |
| PARAM 行名称 | 113,174 / 113,621 | 99.6% | 已按官方术语重建残缺点 |
| **合计** | **150,622 / 151,522** | **99.4%** |  |

- 行名称官方文本直接匹配 **2,874 个位置**，模型翻译去重后 **24,896 条**，方括号专名定向补译 **548 条**，后续专名词典与去重规则再修正约 **4,900 处**。
- 2026-12-25 一轮按原文重建：把官方对照中 **9,619 条**可用名称和 **900 余条**补充术语组成翻译表，对 **3,700 个**残留缺陷位置重新按英文原文生成，消除英文残留、重复前缀与模型扩写。
- 行名称剩余 **446 个位置**全部属于不翻译项：`...`、空白、`? -`、单字母序号、`Item_20_plus`/`LowerLeft_3` 这类内部标识符，以及 `DebugMenu：10倍` 之类保留英文前缀的调试标签。
- 全部 **929 个 JSON** 已重新解析通过。
- 详细统计、token 消耗和准确率说明见 [翻译状态与质量评估](docs/translation-status.md)。

## 目录结构

```text
翻译项目/                  # Git 只跟踪脚本、文档与术语对照
├─ docs/                  # 状态、工作流程、术语与复核规范
├─ tools/                 # 可重复执行的本地翻译脚本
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
├─ reports/               # 待翻译索引及翻译结果工作簿
├─ work/*/                # 翻译 JSONL、日志等中间数据
└─ migration-backups/     # 写入前备份
```

## 打包与发布

```powershell
# 1. 生成语言包（在项目根目录执行）
Compress-Archive -Path Assets -DestinationPath dist\Smithbox-3.0.0-zh-CN-Assets.zip -Force

# 2. 生成校验值
Get-FileHash dist\Smithbox-3.0.0-zh-CN-Assets.zip -Algorithm SHA256

# 3. 发布到 GitHub Releases（需先 gh auth login）
gh release create v1.0.0 dist\Smithbox-3.0.0-zh-CN-Assets.zip `
  --title "v1.0.0 简体中文语言包" --notes "覆盖 Smithbox 3.0.0 的 Assets 目录"
```

## 翻译策略

1. **结构对齐**：按文件、键、行 ID 和槽位对齐，不仅按显示文本替换。
2. **旧译复用**：仅复用英文原文未变化且通过占位符检查的译文。
3. **官方优先**：物品名、状态名和游戏专名以官方简中文本为准。
4. **去重翻译**：同一分类、同一英文原文只翻译一次，再展开到所有位置。
5. **本地模型**：使用 LM Studio 的 `hy-mt2-1.8b`，逐条保存，可断点续跑。
6. **自动校验**：检查 JSON、占位符、printf 标记、换行和枚举数字前缀。
7. **重点复核**：优先处理高频词、游戏专名、不可直译提示和长技术描述。

## 质量结论

已完成主体资源（界面、注解、枚举）的语义质量**估算约 95%–98% 可直接使用**；行名称经 2026-12-25 一轮按原文重建后，估算**约 92%–96%**，整体约 **93%–97%**。这些区间来自随机抽样、重点术语扫描和缺陷统计，不是完整人工验收结果。结构校验通过不代表语义必然正确。

行名称残留的不翻译项（`...`、空白、单字母、`Item_*_plus` 内部标识符、调试标签）不计入缺陷；重建后的主要风险是复合名称的语序（如 `X of Y` 按原顺序拼接）和少数专名音译取舍。

详见 [质量评估](docs/translation-status.md#准确率估算) 和 [术语与复核规范](docs/localization-guide.md)。

## 维护入口

- [工作流程与脚本命令](docs/workflow.md)
- [术语与本土化规范](docs/localization-guide.md)
- [翻译状态与质量评估](docs/translation-status.md)
- [官方简中对照表](work/main/official_tm.json)
- [本地翻译脚本](tools/lmstudio_translate.py)

## 数据与安全

- 本地 API Key 只从 `LM_STUDIO_API_KEY` 环境变量读取，不写入脚本、日志或 Git。
- `Assets/`、`legacy/`、`reports/`、`work/*/`、`migration-backups/`、`dist/` 均已加入 `.gitignore`，只在本地保留。
- `migration-backups/` 保存各阶段写入前文件；恢复时应按对应备份的路径关系复制，不要整目录混用。
- `work/*/translations.jsonl` 是断点续跑和重新回填的重要依据，请勿只保留最终 JSON 而删除这些记录。
- 游戏原文及相关素材权利归原权利人；本项目仅作为个人本地化和研究记录。
