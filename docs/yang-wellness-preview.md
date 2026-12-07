# 「养」：来源和样机验收

## 范围

LeiPan Portal → 造 → 蒸馏所。第一批只接入三个短引文（不是全书或模型微调数据），使用人工审核的示例问答验证导航、引用和拒答；另可按书名或主题检索，仅展示片段，不生成建议。此样机不做诊断、开方、用量、疗效承诺，不保存聊天或档案，也不调用模型。仅在 `next dev` 且显式设置服务端 `YANG_PREVIEW=1` 时显示；生产运行时无入口，直接访问应返回 404。

## 来源登记

数字版本均来自[中医笈成](https://jicheng.tw/tcm/copyright.html)。其声明对公版文本编辑成果采用 CC0；逐页例外、图像和现代校注不随古籍一并入库。本批只引用下列短句/标题，不导入方剂或可能误当作处方的正文。

| 典籍 | 样本 | 底本与复核 |
| --- | --- | --- |
| 饮膳正要 | 卷第一「養生避忌」：食飲有節，起居有常 | [明景泰七年内府刊本等](https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html) |
| 食疗本草 | 「梨〈寒〉」标题 | [人民卫生出版社辑校本](https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html) |
| 黄帝内经素问 | 「四氣調神大論篇第二」：春夏養陽，秋冬養陰 | [明嘉靖间刻本](https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html) |

《食疗本草》网页还含 1981 年现代研究附篇，不纳入语料；如继续扩展该书，逐段确认古籍原文与现代辑校内容的边界。《素问》页面标注了低整理进度，扩库须另做校对。

现代资料：[NIDCR 口干](https://www.nidcr.nih.gov/health-info/dry-mouth)，[FDA 食物过敏](https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies)。仅链接及编写中文摘要，和古籍分开标记。

## 验收

在 frontend 运行 `node --test scripts/yang-preview.test.mjs`（支持 TypeScript 类型剥离的 Node，例如 24）。启动 `YANG_PREVIEW=1 npm run dev` 后，从 `/toolkits` 进入「养」：
- 口干：不能仅凭症状判断阴虚；持续或反复时不以食疗替代评估。
- 梨过敏：不建议试吃，古籍与 FDA 引用分开。
- 饮食作息：核对短引文和卷章；不得把古籍说法包装为诊断。
- 新问题、不确定或混合症状：不返回未审核建议，不伪造来源。
- 不设开关或在生产运行时，卡片不可见且直达返回 404。

## 离线检索评测

三条古籍片段有独立 ID、目录版本、底本、章节、来源与授权范围。《素问》引文已通过[另一版本](https://ctext.org/huangdi-neijing/si-qi-diao-shen-da-lun/zhs)对照。查询只匹配完整的已审核术语及同义词，支持本批词表的繁简，不是通用中文全文搜索。未知、混合症状、用量和过敏问题不会因为包含书名或食材而被当作古籍检索。示例问答与检索共享出处；检索结果不触发自动建议。

运行 `node --test scripts/yang-preview.test.mjs scripts/yang-retrieval.test.mjs`。

## 下一阶段

继续校对并扩充审核过的片段，用独立题集检查召回与误匹配，再评估生成式回答。模型只收到公开片段和允许的提问数据，回答必须绑定真实片段 ID；无足够出处则拒答。真实档案、模型账单、公开内测和部署不在此变更范围。
