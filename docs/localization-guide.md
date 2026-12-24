# 术语与本土化复核规范

目标不是逐字英译，而是让《艾尔登法环》玩家在 Smithbox 中读到符合官方简中习惯、同时不丢失技术含义的文本。

## 1. 翻译优先级

1. 官方简中已有固定译名；
2. 项目已经确认的统一术语；
3. Smithbox 开发者语境中的技术含义；
4. 中文表达自然、简洁，界面标签优先短译。

不要因为某词在日常英语中有常见译法，就覆盖游戏官方术语。例如 `Poise` 不是“姿态”，`Stamina` 不是“耐力”。

## 2. 核心游戏术语

| English | 简体中文 | 备注 |
|---|---|---|
| Elden Ring | 艾尔登法环 | 作品名 |
| Lands Between | 交界地 | 世界区域 |
| Erdtree | 黄金树 |  |
| Shadow of the Erdtree | 黄金树之影 | DLC |
| Nightreign | 黑夜君临 | 相关作品/模式名 |
| Rune | 卢恩 |  |
| Great Rune | 大卢恩 |  |
| Rune Arc | 卢恩圆弧 |  |
| Remembrance | 追忆 | 不用“纪念品” |
| Grace / Site of Grace | 赐福 / 赐福点 | 按上下文 |
| Scadutree | 幽影树 | 官方文本 |
| Scadutree Blessing | 幽影树庇佑 | Blessing 在此译“庇佑” |
| Talisman | 护符 | 不用“护身符” |
| Ashes of War | 战灰 |  |
| Spirit Ashes | 骨灰 |  |
| Flask | 圣杯瓶 |  |
| Wondrous Physick | 灵药圣杯瓶 |  |
| Crystal Tear | 结晶露滴 |  |
| Golden Seed | 黄金种子 |  |
| Sacred Tear | 圣杯露滴 |  |
| Memory Stone | 记忆石 |  |
| Memory of Grace | 赐福记忆 |  |
| Perfume Bottle | 调香瓶 |  |
| Pouch | 随身包 |  |
| Torrent | 灵马 |  |
| Cracked Pot | 龟裂壶 |  |
| Ritual Pot | 仪式壶 |  |

## 3. 战斗与状态术语

| English | 简体中文 | 备注 |
|---|---|---|
| HP / FP | HP / FP | 缩写保留 |
| Stamina | 精力 | 不用“耐力” |
| Poise | 韧性 | Poise damage = 韧性伤害 |
| Critical | 致命一击 | Critical attack = 致命一击 |
| Sorcery | 魔法 |  |
| Incantation | 祷告 | 不用泛化的“咒语” |
| Poison | 中毒 | 抗性按语境写“中毒抗性” |
| Scarlet Rot | 猩红腐败 |  |
| Blood Loss | 出血 |  |
| Frostbite | 冻伤 | 不用“霜冻” |
| Madness | 发狂 |  |
| Sleep | 催眠 |  |
| Death Blight | 骤死 |  |

## 4. 已核对的装备名

| English | 官方/采用译名 |
|---|---|
| Greatsword | 大剑 |
| Great Katana | 大刀 |
| Twinblade | 双头剑 |
| Greataxe | 巨斧 |
| Hammer | 石槌 |
| Heavy Spear | 厚重矛 |
| Scythe | 大镰刀 |
| Lantern | 携带照明灯 |
| Shriek of Milos | 灭洛斯的狂嚎 |

装备译名不能仅按单词字面类推。新增物品名应先查官方对照，再决定是否需要音译、意译或保留专名。

## 5. Smithbox 技术术语

| English | 简体中文 |
|---|---|
| Retail | 原版 |
| Padding | 填充 |
| Unknown | 未知 |
| Unused | 未使用 |
| viewport | 视口 |
| map | 地图 |
| project | 项目 |
| collision | 碰撞 |
| Lever | 拉杆 |
| Examine | 调查 |
| Hitbox | 判定框 / 攻击判定框（按语境） |
| Hurtbox | 受击判定框 |
| Throw Escape | 挣脱投技 |
| Defense Rating | 防御率（本作减伤率字段，避免误解为防御力） |

`Retail` 在参数注解中表示游戏零售版本的原始状态，统一译“原版”，禁止译成“零售价”。

## 6. 保留原文的情况

以下内容通常不应为了覆盖率而强行翻译：

- 内部字段名、资源名、事件名和脚本标识符；
- `FBX`、`FLVER`、`BLAS`、`SpEffect` 等格式或技术缩写；
- 单独快捷键、文件扩展名、纯数字和纯占位符；
- 官方没有可靠译名且翻译会破坏检索对照的内部名称。

允许出现“中文说明 + 英文标识符”的形式，例如“导航方向（Flip X）”，但不要生成无解释的中英混杂病句。

## 7. 占位符与格式

- `{0}`、`{1}`、`{name}` 等必须原样保留，数量与名称均一致；
- `%d`、`%.2f`、`{2:0.##}` 等格式不能改写；
- 原文换行数量必须一致；
- 枚举开头的数字和分隔符不能变化；
- 不擅自增加 Markdown、引号、解释或译者注；
- 方括号、连字符、后缀如 `- Bullet` 应结合游戏对象含义处理，不能机械删除。

## 8. 复核优先级

### 高优先级

- 高频出现文本；
- 游戏专名、物品名、状态名；
- 不可直译的交互提示；
- 长句中含否定、条件、比较和多个机制的注解；
- 同义词混用，例如“祝福 / 庇佑”。

### 中优先级

- 简短但依赖上下文的 UI 标签；
- 带角色名、地点名或装备名的句子；
- 带 Bullet、Behavior、Generation 等开发术语的复合名称。

### 低优先级

- 明确保留的英文标识符；
- 纯格式标记和内部配置键。

## 9. 记录问题的方式

复核时至少记录：文件、键或行 ID、英文原文、当前中文、建议中文、问题类型。系统性错误应回溯扫描全部资源，而不是只修抽样中见到的那一条。
