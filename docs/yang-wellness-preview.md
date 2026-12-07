# 「养」：来源和样机验收

## 范围

LeiPan Portal → 造 → 蒸馏所。第一批只接入三个短引文（不是全书或模型微调数据），使用人工审核的示例问答验证导航、引用和拒答。此样机不做诊断、开方、用量、疗效承诺，不保存聊天或档案，也不调用模型。仅在 `next dev` 且显式设置服务端 `YANG_PREVIEW=1` 时显示；生产运行时无入口，直接访问应返回 404。

## 来源登记

数字版本均来自[中医笈成](https://jicheng.tw/tcm/copyright.html)。其声明对公版文本编辑成果采用 CC0；逐页例外、图像和现代校注不随古籍一并入库。本批只引用下列短句/标题，不导入方剂或可能误当作处方的正文。

| 典籍 | 样本 | 版本读取与复核 |
| --- | --- | --- |
| 饮膳正要 | 卷第一「養生避忌」：食飲有節，起居有常 | [版源与章节](https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html) |
| 食疗本草 | 「梨〈寒〉」标题 | [版源与章节](https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html) |
| 黄帝内经素问 | 「四氣調神大論篇第二」：春夏養陽，秋冬養陰 | [版源与章节](https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html) |

现代资料：[NIDCR 口干](https://www.nidcr.nih.gov/health-info/dry-mouth)，[FDA 食物过敏](https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies)。仅链接及编写中文摘要，和古籍分开标记。

## 验收

在 frontend 运行 `node --test scripts/yang-preview.test.mjs`（支持 TypeScript 类型剥离的 Node，例如 24）。启动 `YANG_PREVIEW=1 npm run dev` 后，从 `/toolkits` 进入「养」：
- 口干：不能仅凭症状判断阴虚；持续或反复时不以食疗替代评估。
- 梨过敏：不建议试吃，古籍与 FDA 引用分开。
- 饮食作息：核对短引文和卷章；不得把古籍说法包装为诊断。
- 新问题、不确定或混合症状：不返回未审核建议，不伪造来源。
- 不设开关或在生产运行时，卡片不可见且直达返回 404。

## 下一阶段

逐本核实数字底本与章节链接，增补审核过的片段；先评测简繁与同义词检索，再接模型。模型只收到公开片段和允许的提问数据，回答必须绑定真实片段 ID；无足够出处则拒答。真实档案、模型账单、公开内测和部署不在此变更范围。
