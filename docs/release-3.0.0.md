# v3.0.0 发布说明

发布日期：2026-12-25
对应程序：Smithbox 3.0.0 / 艾尔登法环（Elden Ring）
语言包文件：`Smithbox-3.0.0-zh-CN-Assets.zip`（SHA256 `3cf39f8c2040f06468aeefe56ee33914d10bbab2955d172498d6420b17e7fbed`）
项目级翻译包：`Smithbox-3.0.0-zh-CN-Project.zip`（SHA256 `0936d0b7a24c458563596ef791cbcac16925361b84cb9347c0c23ca16b169ecf`）

## 新增

- 新增 PARAM 分类名称翻译（通用 / 图形 / 音效）。
- 新增 GPARAM 注解、GPARAM 枚举、TAE 注解、TAE 枚举四类资源，1,209 个可译位置全部完成汉化（另有 26 个十六进制/RefId 选项列为不译）。
- 新增项目级源别名工作流：Characters、MapNames、EventFlags、Parts 四类，3,434 个位置完成翻译，官方文本直接复用 1,395 条。
- 语言包自动生成 `GPARAM/Annotation Languages.json` 注册项；TAE 复用 PARAM 注释语言，不生成额外注册文件。
- 打包流程按 `OFFICIAL_MULTILANG` 白名单复制资源，`PROJECT_ONLY` 与 `BASE_REPLACEMENT_ONLY` 资源一律不进入通用语言包，并增加 ZIP 内容断言。
- 新增项目级翻译包 `Smithbox-3.0.0-zh-CN-Project.zip`：包内为 `.smithbox/Assets/Aliases/*.json`，对应 Smithbox 从项目文件夹读取别名的真实路径（安装目录才是 `Assets/Aliases/ER`），解压到项目根即可生效，独立校验与哈希。

## 翻译补齐

- 界面 UI：21,401 / 21,401（100%）。
- PARAM 注解：13,818 / 13,818（100%）。
- PARAM 枚举：3,566 / 3,566（100%），含 962 条新增英文描述。
- PARAM 行名称：113,118 / 113,118（100%）。
- GPARAM / TAE：1,209 个可译位置全部完成。
- 九类资源合计：153,115 / 153,115（100%），另有 719 处技术标识、符号和快捷键列为不译项。

## 术语与质量

- 统一修正约 1,490 处已知术语：Rune→卢恩、Stamina→精力、AI 保留英文、Spirit Summon→骨灰召唤、Unseen Blade→无形之刃、Blaidd→布莱泽、Rennala→蕾娜菈、Morgott→蒙葛特、Radagon→拉达冈等。
- 地图别名统一主要地名译法，并规范化 `: Overworld` 等复合名称。
- 2,061 个 JSON 全部解析通过；语言包 1,011 个文件，ZIP 断言确认不含 Aliases、Help、FMG、EMEVD、ESD、HAVOK、MSB 等排除目录。

## 随机抽查与修正

- 十轮随机抽查共覆盖约 522 条样本（九类资源 + 四类别名），并额外扫描高频官方术语、官方精确匹配与结构异常。
- 最近五轮共有 232 条互不重复样本，写入 4,953 处修正；十轮累计约 11,450 处。修正包括：梅斯默→梅瑟莫、雷亚卡德→拉卡德、死亡骑士→死骑士、鳞片混种→片鳞混种、拉达恩→拉塔恩、战争灰烬→战灰、护身符→护符、玛丽卡→玛莉卡、黄金秩序→黄金律法、Torrent→托雷特、Erdtree/Scadutree 混用、地图复合名与首领名。
- 占位符、换行、过短译文及异常“原版”注入检查均为 0；行名称和四类别名的官方精确匹配差异为 0，UI/枚举保留 23 处需按编辑器语境判断的差异。
- 新增抽查与术语索引工具后首次自查，又修复 110 处残留：95 处旧错词（如血猎者的脚步→猎犬步法、埃莱奥诺拉的双刃剑→艾琉诺拉的双头刀、真空切片→真空斩）与 15 处模型复读（如显示显示图标→显示图标、角色角色→角色）。
- 修复少量错位标签（如 `=`、`>`、`Both ways`）和短标签多余句号。

仍保留的已知风格问题：

- 部分旧行名称的方括号前缀样式不统一（约 438 行缺少方括号标记），为避免破坏语义未强制批量改写。
- 项目级别名仍有 17 处不译项；其余 13 个别名类别尚未纳入本轮。
- 少量长技术句仍是直译，语义正确但不够凝练。

## 安装

1. 解压 `Smithbox-3.0.0-zh-CN-Assets.zip`。
2. 把压缩包中的 `Assets/` 覆盖到 Smithbox 3.0.0 安装目录，选择覆盖同名文件。
3. 启动 Smithbox，在设置中选择语言 `Chinese`。
4. 参数注解语言选择 `中文`，GPARAM 注解语言选择 `Chinese`。
5. 如需中文别名，把 `Smithbox-3.0.0-zh-CN-Project.zip` 解压到 **Smithbox 项目文件夹**（含 `project.json` 的那一层），会生成 `.smithbox/Assets/Aliases/*.json`；不需要可不装。

## 边界与已知事项

- 语言包只覆盖 Smithbox 官方原生支持多语言的资源，不包含游戏本体文本、模型、纹理或 regulation 缓存。
- 项目级源别名只写入本仓库的 `Assets/Aliases/ER`，不会进入通用语言包；它们单独打在 `Smithbox-3.0.0-zh-CN-Project.zip` 里（项目内路径 `.smithbox/Assets/Aliases`），也可配置 `project_root` 后运行 `python tools/l10n_cli.py deploy` 直接写入项目文件夹。
- 地名、人名和复合别名仍建议按 `reports/exports/Aliases_ER_*.xlsx` 抽样复核。
- 覆盖率 100% 表示所有应译位置均有不同于英文的译文，不代表逐句语义准确率；准确率评估见 `docs/translation-status.md`。

## 校验

```powershell
Get-FileHash dist\Smithbox-3.0.0-zh-CN-Assets.zip -Algorithm SHA256
# 3CF39F8C2040F06468AEEFE56EE33914D10BBAB2955D172498D6420B17E7FBED
Get-FileHash dist\Smithbox-3.0.0-zh-CN-Project.zip -Algorithm SHA256
# 0936D0B7A24C458563596EF791CBCAC16925361B84CB9347C0C23CA16B169ECF
```
