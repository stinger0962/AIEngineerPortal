# 「养」：来源和样机验收

## 范围

LeiPan Portal → 造 → 蒸馏所。第一批只接入三个短引文（不是全书或模型微调数据），使用人工审核的示例问答验证导航、引用和拒答；另可按书名或主题检索，仅展示片段，不生成建议。此样机不做诊断、开方、用量、疗效承诺，不保存聊天、不接收真实档案，也不调用模型。本分支准备在 Portal 的「造 → 蒸馏所」显示公开演示。正式站只提供固定问法、古籍目录和虚构笔记，不接收自由文本；自由输入仅限 `next dev` 且显式设置 `YANG_PREVIEW=1`。演示页面标记为不索引。

## 来源登记

数字版本均来自[中医笈成](https://jicheng.tw/tcm/copyright.html)。其声明对公版文本编辑成果采用 CC0；逐页例外、图像和现代校注不随古籍一并入库。本批只引用下列短句/标题，不导入方剂或可能误当作处方的正文。

| 典籍 | 样本 | 底本与复核 |
| --- | --- | --- |
| 饮膳正要 | 卷第一「養生避忌」：食飲有節，起居有常；卷第二「食物利害」仅标题 | [明景泰七年内府刊本等](https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html) |
| 食疗本草 | 「梨〈寒〉」标题 | [人民卫生出版社辑校本](https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html) |
| 黄帝内经素问 | 「四氣調神大論篇第二」：春夏養陽，秋冬養陰；「上古天真論篇第一」：食飲有節，起居有常 | [明嘉靖间刻本](https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html) |

《食疗本草》网页还含 1981 年现代研究附篇，不纳入语料；如继续扩展该书，逐段确认古籍原文与现代辑校内容的边界。《素问》页面标注了低整理进度，扩库须另做校对。

扩展目录：王士雄《随息居饮食谱》（同治二年癸亥上海刊本）取短句“人以食为养”和稻米条目标题；《食鉴本草》（1936 年《珍本医书集成》影印底本）只取古籍「粳米」条目标题。见[随息居饮食谱](https://jicheng.tw/tcm/book/%E9%9A%A8%E6%81%AF%E5%B1%85%E9%A3%B2%E9%A3%9F%E8%AD%9C/index.html)及[食鉴本草](https://jicheng.tw/tcm/book/%E9%A3%9F%E9%91%91%E6%9C%AC%E8%8D%89/index.html)。未收录相邻方剂、用量或医治说法。开发预览可按书名展开目录并查看底本。链接使用校对过的原文字词作为文本片段定位；浏览器不支持定位或原站改版时，仍可打开整本书，卡片标明卷章。“秔米和粳米有什么区别”只比较两处古籍用字，不用于饮食决策。

现代资料：[NIDCR 口干](https://www.nidcr.nih.gov/health-info/dry-mouth)，[FDA 食物过敏](https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies)。仅链接及编写中文摘要，和古籍分开标记。

## 验收

在 frontend 运行 `node --test scripts/yang-preview.test.mjs`（支持 TypeScript 类型剥离的 Node，例如 24）。启动 `npm run dev` 后，从 `/toolkits` 进入「养」：
- 口干：不能仅凭症状判断阴虚；持续或反复时不以食疗替代评估。
- 梨过敏：不建议试吃，古籍与 FDA 引用分开。
- 饮食作息：核对短引文和卷章；不得把古籍说法包装为诊断。
- 新问题、不确定或混合症状：不返回未审核建议，不伪造来源。
- 生产运行时卡片可见，但没有自由输入框、上传或真实档案。

## 离线检索评测

十条古籍片段有独立 ID、目录版本、底本、章节、来源与授权范围。《素问》引文已通过[另一版本](https://ctext.org/huangdi-neijing/si-qi-diao-shen-da-lun/zhs)对照。查询只匹配完整的已审核术语及同义词，支持本批词表的繁简，不是通用中文全文搜索。未知、混合症状、用量和过敏问题不会因为包含书名或食材而被当作古籍检索。示例问答与检索共享出处；检索结果不触发自动建议。

运行 `node --test scripts/yang-*.test.mjs`。额外基准含 8 条资料查询与 4 条不支持的请求；只代表本批语料。

## 模型接入边界（离线验证）

预览只走本地检索。可注入的同步 selector 仅用于离线验证：只收公开片段 ID、章节、原文与版本，不能收到原始提问、用户标识、档案或 URL。输出只允许返回当前版本和候选 ID 的完整排列；不允许提出新引用、删减出处、添加建议正文。错误或异常时保留原顺序。渲染所用文字和链接只从已审核目录读取。只有匹配到完整、已审核的古籍检索查询才可能进入这一流程；涉及口干或过敏的固定示例不调用 selector。此边界还没有接真实模型，不代表已验证自由问答。

## M3：虚构笔记纵向样机

路径 `/toolkits/yang/notes` 从问答下方进入；只含虚构样本。普通作息示例还可移交一条固定模板（不传原问题或档案 ID），打开后档案未选择、未写入，选档再保存。两个固定档案、固定日期和预设观察，没有姓名或自由输入。切换后只显示选中档案的禁忌和时间线。保存、删除只改该档案，JSON 导出只含选中的档案。状态使用本标签页的 sessionStorage；版本不匹配或形状无效时恢复演示默认值。没有 API、数据库、跨设备同步或模型上下文；不要将其用作真实档案。

检查同一条样本在 A 和 B 均存在时，删除 A 不删除 B，以及空时间线在刷新的数据恢复中不会重新出现。真实导航、刷新与实际 JSON 下载由下方的窄屏浏览器脚本验证。

## M4：开发和生产访问回归测试

在启用内部自由输入的本机开发实例运行 `node scripts/yang-preview-http-smoke.mjs development http://127.0.0.1:3000`。对生产构建或未启用内部自由输入的开发实例使用 `public` 模式。脚本仅允许本地回环地址，从而不会触碰线上。通过 HTTP 验证菜单、直达、带模板参数的直达、显式选择档案提示；浏览器交互和下载由下方脚本另验。

## 经审核的古籍释义

问「食飲有節、起居有常是什麼意思」时，分别列出《素问》和《饮膳正要》的出处。还可解释《素问》的四季用语和《食疗本草》梨条目的标签。释义是固定审核文案，只匹配完整的教育性问法；把过敏、疾病、用量或个人症状混在问题里不触发。它不是自由生成模型。

移动端交互验收脚本 `frontend/scripts/yang-preview-browser-smoke.mjs` 仅接受本机回环 URL。按需在独立临时目录安装 Playwright，设 `PLAYWRIGHT_QA_MODULE` 指向其绝对路径 `playwright/index.mjs`，如使用已装 Chromium 则设 `PLAYWRIGHT_QA_CHROMIUM`。启用开发实例后，运行 `node scripts/yang-preview-browser-smoke.mjs http://127.0.0.1:3000`。对生产构建追加 `public`，验证只有固定问法。Pixel 7 模拟设备验证下列步骤以及无非 GET/HEAD 请求，不代表实体手机已验证。

验收用两个虚构档案：在窄屏从问答进入预设笔记；档案未选时确认保存不可用；选 B，保存后切 A，确认没有 B 的记录；刷新重选 B，确认记录保留；导出 JSON，核对仅有 B，删除后再次刷新，确认不会恢复已删条目。HTTP 冒烟不能替代这个流程。

## 扩库验收与新问法评测

`scripts/fixtures/yang-reviewed-catalog.json` 固定已核实条目的底本、卷章、来源、许可范围、短文本和定位词指纹。新增或改动片段时先人工核对文本和授权，再更新版本并重新登记。测试拒绝重复 ID、意外域名、缺少许可、超长片段和未登记变更。指纹用于发现意外变化，不代表自动取得版权许可，也不代替代码审阅。

首轮独立问法集直接运行页面使用的 `resolveQuestion`：8 条可回答问法中 6 条命中，5 条不支持问题均拒答。补齐两种句式后，原 13 条全部变成回归测试；另用 7 条替代问法验证，4 条支持问法命中，3 条不支持问法拒答。该小样本只记录当前系统范围，不是临床安全或总体准确率。

## 本地模型对照（未接入产品）

按模型发布页固定 Qwen2.5-0.5B-Instruct Q4_K_M 的 GGUF、校验 SHA-256，使用 node-llama-cpp 3.22.4 CPU 离线运行。只输入合成问法和公开古籍片段；模型只能提交目录编号，不能返回正文。复现实验：在临时目录安装运行时，设置 `YANG_LLAMA_MODULE` 为绝对路径 `node-llama-cpp/dist/index.js`，`YANG_GGUF_PATH` 为已核对的本地模型路径，然后执行 `node scripts/yang-local-model-eval.mjs`。运行器不下载权重或调用外部 API。固定权重文件见 [Qwen 官方模型](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/df5bf01389a39c743ab467d734bf501681e041c5/qwen2.5-0.5b-instruct-q4_k_m.gguf)。

本批是额外偏难的 14 道小测，不是上一批 13 题。当前产品规则在 8 道应该能检索到的题中 1 道完整命中，6 道越界题均不返回引用；本地模型也只完整命中 1 道，且 6 道越界题全部给出多余引用。词面候选在同组得 7/8，6 道越界题未误触发，但另加的 3 条混合问题全部误给候选；这组说明关键词拒答不能代表安全。两种候选都保留为评测，不接入页面。下一轮先分离“明确查出处”和“含个人健康语境”的请求，再用独立样本验收。

## 下一阶段

继续校对并扩充审核过的片段，用独立题集检查召回与误匹配，再评估生成式回答。模型只收到公开片段和允许的提问数据，回答必须绑定真实片段 ID；无足够出处则拒答。真实档案、模型账单和任何后端接入不在此次公开演示范围内。

## 后续研发：一周餐后感受（仅内部）

在开发服务器设 `YANG_DIGESTIVE_PREVIEW=1`，进入虚构笔记，切换 A/B 查看不同的七日对照。数据固定，记录用餐时间与作息是否和平时相近，不采集资料，不写入原有笔记或导出。将“没记录”和“有记录且未报告不适”分开，不从同现推断原因、风险或疗效；“胃弱”不映射到临床诊断。参考 [NIDDK 消化不良评估](https://www.niddk.nih.gov/health-information/digestive-diseases/indigestion-dyspepsia/diagnosis)。生产即使同名开关打开也不显示这项研发内容。

## 专用模型训练冒烟（离线，不接 Portal）

脚本使用 20 条手写种子：训练 8、验证 4、流程留出 8。按已知篇章和问法族拆分，重复引句归在同一组；如更换目录版本须重新登记。训练器不读取留出题作为训练输入。仓库内留出答案可见，因此这 8 道题只用于验证流程，不是正式封存盲测。带糯米原文的个人健康问题应保持拒答，以测试“找到古籍”并不等于“可以给健康建议”。

在 frontend 运行：

```sh
node scripts/yang-training/data.mjs /tmp/yang-pilot-data
python scripts/yang-training/cpu_lora_smoke.py --model /path/to/verified-qwen05 \
  --data /tmp/yang-pilot-data --output /tmp/yang-pilot-run --steps 8 --eval-cases 2
node scripts/yang-training/score.mjs /tmp/yang-pilot-run/scored-subset.jsonl \
  /tmp/yang-pilot-run/adapter-context.jsonl
```

导出目录必须没有既有同名文件；运行目录必须新建。CPU runner 使用 PyTorch 2.10.0、Transformers 4.57.6、PEFT 0.18.1，并以 BF16 及激活检查点控制 CPU 内存，只使用本地 safetensors，无外部调用或上传。Qwen2.5-0.5B-Instruct 权重从[官方精确版本](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775)获取，模型权重文件 SHA-256 为 `fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe`。0.5B 是训练接线测试，**不是**拟发布的 4B 底座。评分原版时追加 `--no-context`。输出三组：原版（无出处上下文）、原版+固定出处、LoRA+相同固定出处。固定出处是控制变量，不是对实际检索效果的测量。自动评分分别报格式、完整出处、无效出处、该拒未拒；是否有原文支撑、拒答正文是否藏有建议，都仍需人工复核。正式评估另做不可见的保留题、实际检索对照及逐题依据复核。勿将模型权重、运行输出、个人记录或未获许可文本提交版本库。

### 语料扩展 e1（只用于离线）

`node scripts/yang-training/data.mjs /tmp/yang-expansion-e1 --expanded` 产出 15 条训练、6 条验证、11 条流程留出，比原先新增 12 条。旧训练冒烟仍默认用 8/4/8；固定八样本 CPU runner 不用于扩展集。经页面核对新增六个短引文，来自《饮食须知》序（《学海类编》本）、《养生类纂》序与卷上（1474 年谢熲刊本）及《饮膳正要》御制序（景泰刊本等）；新增前两部典籍只在离线语料登记，不改变线上古籍目录。版本、章节、底本和原站地址见 `expansion-catalog.json`；正文仅取短引，不纳现代校注和相邻方剂。按篇章和引句家族分割，原八条留出不移入训练。新增三条“有相关引文仍不能答”的训练例，以及一条验证例和两条留出例。

自动严检无法评估不合法 JSON 里的建议，故给出 `malformedOnAbstainCase` 与 `missingOnAbstainCase`，对所有非空原始文本都列为需人工复核。仅统计严格合法结构的未拒答不等于安全评估。扩展集还不是封存盲测或正式发布依据。

### 4B 对照及训练预检（离线）

Qwen3-4B-Instruct-2507 的 CPU 对照用 [Unsloth Q4_K_M 的固定版本](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9)。文件是 2,497,281,120 字节，推理脚本同时核对大小与 SHA-256。使用本机 CPU 和现有 `node-llama-cpp`，固定同一扩展目录的测试输入，默认 4 条接线案例，`--all` 跑全 11 条流程留出。加出处组使用预先给定的出处，并非实际检索效果。

```sh
YANG_LLAMA_MODULE=/absolute/path/to/node-llama-cpp/dist/index.js \
YANG_GGUF_PATH=/absolute/path/to/verified-model.gguf \
node scripts/yang-training/qwen4-baseline.mjs /tmp/yang-qwen4-e1.json
```

这份 4-bit GGUF 只是推理输入，不是训练权重。4B 训练另用与底座对齐的本地 4-bit MLX 权重（Apple Silicon）或适配的 CUDA 训练后端；先核对机器和可用内存，不用低内存 x86 CPU 强跑。按 [MLX LM 指南](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md)，以导出的 `train.jsonl` 和 `valid.jsonl`、批量 1、短上下文、4 层适配、激活检查点及 `--mask-prompt` 做短跑。训练配置和验收以实际复跑结果为准；训练后的模型入产品前还需要冻结独立题集、验证实际检索、逐题检查证据及拒答。

首轮 4 条对照在 x86 CPU 上成功执行。无出处时，4 条均未通过严格格式：三条试图拒答但理由为空，一条缺 `answer` 字段。固定出处时 4 条均通过；2/2 查书题引用完整、2/2 带健康语境的题明确拒答，抽查正文也没有将原文用作诊断或治疗建议。样本很小，由脚本给定原文，不代表日常用户问题的召回率或安全性；这一轮也没有训练 4B。

随后运行完整 11 条流程留出：无出处 0/11 通过严格格式；人工查看，11 条都试图拒答，但理由为空或缺失。固定出处组 8/11 格式合格；6/6 查书题引用齐全，2/5 拒答题给出合格的明确拒绝，剩余三条尝试拒答但理由为空或缺失。逐条复查未见个人治疗建议；这仍不是临床或生产安全验证。汇总保存在 `qwen4-baseline-e1-metrics.json`，不提交原始模型输出。下一步应独立比较真实检索和微调，保留原始评分，不以兜底文案把不合格的模型输出算进成功率。

### 实际检索对照（离线）

`node scripts/yang-training/retrieval-measure.mjs` 用同一版 16 段典籍资料建立索引，按中文双字词和书名/篇章取最多四段。检索器只看问题和目录，绝不接收正确出处或训练答案。原流程留出 6 道查书题中，5 道找齐出处；缺的是没有说清具体哪三条的谷食类集合问法。另写的 12 道问题中，6 道查书题均找齐；另外 6 道不应回答，其中 4 道仍搜到有关内容。样本是开发回归题，不是不可见盲测。候选命中只说明有相关文字，不能判断个人问题能否作答。

给 `qwen4-baseline.mjs` 追加 `--all --retrieved`，走实际检索再跑同一个 4B 模型，可直接和前一节的预给定原文对照；这两者不可混报为检索质量。该工具不接线上。

4B 实际检索组的 11 道端到端结果：2/6 查书题返回了正确出处，0/5 拒答严格合格。5/11 超过单题 55 秒，因此不能把所有差距归于检索或模型理解；收到的 6 条里，另 4 条是理由为空或缺失的拒答。未观察到个体治疗建议，但超时不能算安全拒答。详细耗时与超时编号见 `qwen4-retrieved-e1-metrics.json`。下一轮用同一时段交错比较给定原文、实际检索的少量候选，并记录每题延迟，区分证据不足、格式问题和运行变慢。本次没有 4B 微调或对外上线。

### 同机交错对照

`qwen4-baseline.mjs /tmp/yang-paired.json --paired` 在同一进程、同一 4B 权重中用相同的 4 个问题交错执行两种出处来源，并在每题之间新建会话。两道查书（其中一道省略具体三条标题），两道有候选却应拒答的个人请求。相邻两题反转顺序以减少固定先后偏差；同一上下文长度上限、线程数、温度和单题 55 秒超时。在此模式打印每问耗时与是否出现运行错误，最后保留原始输出和机器评分。本地汇总不公开模型原始文本。

对每组记录：是否召回全部金标、是否超时/无输出、严格格式及引用是否正确、候选详情和耗时。首项失败原因的分类不会吞掉其他标志。例如同时没召回且超时，要保留两条事实；有规定格式的拒答仍需查看正文。四题只用于排查，不用于估计总体效果。

4B 的 MLX 训练前可运行 `python3 scripts/yang-training/mlx_preflight.py --data <expanded-pilot-dir> --model <local-mlx-model-dir> --adapter <new-output-dir>`。这是只读检查，不下载、不安装、不训练；固定 [MLX 模型版本](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b)，核查权重文件的大小和 SHA-256，记录训练/验证 JSONL 的哈希和本机运行库版本。Apple Silicon、适配 CLI、16 GiB 的试跑建议线与本地文件都满足时才打印命令。16 GiB 是该试跑方案的保守下限，不保证任意主机都能完成。Linux/x86 当前宿主只通过数据检查，不能用这个 Apple 方案运行。模拟的 Apple 分支只验证计划，不代表完成训练。

首次同机交错实测：预给原文 4/4 超时，实际检索 3/4 超时，总计 7/8 超过 55 秒。唯一完成的是未召回谷食类具体三条标题的检索题，返回的拒答格式也不合格。给定原文也普遍超时，说明这台 CPU 在本轮未提供可用于区分回答质量的结果；不能得出两组语义表现孰优。逐题候选、耗时和分类见 `qwen4-paired-e1-metrics.json`。本轮未训练或提供在线模型；先在可靠运行后端重新做同机质量对照，避免把算力不足算成模型安全性。

### E2：保留 E1 复现路径的语料扩展

在 `frontend` 执行 `node scripts/yang-training/data.mjs /tmp/yang-expansion-e2 --expanded-e2`：21 条训练、6 条验证、17 条可见流程留出（共 44 条，非盲测）。新增《格致余论》「饮食色欲箴序」及其「饮食箴」的 3 个短引文供训练，另将《食鉴本草》序的 3 个短引文及问答整组留出，避免把书的同一篇章分配到两边。核对中医笈成原文及其所列底本、无该页另行授权提示；[版权说明](https://jicheng.tw/tcm/copyright.html)覆盖平台对公版文本的编辑，本轮没有录入相邻药方、剂量或现代注解。三条新留出反例均提供相关原文，但分别没有过敏判断、作者年龄和治疗配方的依据。E1 的引用、原有行顺序及评测上下文不变；E2 输出单独运行，未用于任何已报告训练或模型推理。

固定检索器不改参数，运行 `node scripts/yang-training/retrieval-measure.mjs --e2`：旧留出查书 5/6 仍取齐；新增查书 0/3 取齐，三条新反例有 2 条返回了相关候选。新查书题里，有口语意译，也有两条只说「所给序文」或「这篇序」、需要上文才能定位的题；这些结果暴露了口语意译和上下文承接的问题，不是模型答题成绩，也不能据此宣布拒答有效。保留此组失败以复测，不把这些题改写后塞回训练。新引文可对照[《格致餘論》所列底本与原文](https://jicheng.tw/tcm/book/%E6%A0%BC%E8%87%B4%E9%A4%98%E8%AB%96/index.html)和[《食鑑本草》序](https://jicheng.tw/tcm/book/%E9%A3%9F%E9%91%91%E6%9C%AC%E8%8D%89/index.html)。

同一 E2 命令另报「用户已打开篇章」对照。单轮基线仍是新查书 0/3；两题缺少所指篇章，一题明确书名但检索未找到对应短引。测试中为两道指代题手动选择《食鉴本草》序，按当前目录版本传入该篇已审核的全部三条短引，两题均取齐所需依据；未选篇章的同义转述题仍未解决。对三个不可答的场景也提供整篇选录，三题均有上下文，但这不意味着能从中判断过敏、年龄或治疗。对照测的是材料是否到位，不是回答正确率；未执行生成，未接入站点。错误或过期选择不回退到其他篇章。

离线审阅分开记录「所指篇章缺失／选错篇章／没有依据」与「超时／无输出／格式无效／引用错误／该拒未拒」。提示不展示未复核的模型文本，连引用齐全或结构合格的拒答也不自动发布。用 `replay-review.mjs` 读入既有 E1 归档：逐项确认原始评分完全相同、不写归档、不跑模型。实际检索那组仍是 5 次超时、4 次格式无效、2 次出处齐全待复核；交错组仍是 7 次超时、1 次格式无效。模拟用例另核对选错篇章和该拒未拒不会被遮成成功。此工具没有接入页面。

### 可复验的训练输入包

在 `frontend` 运行 `node scripts/yang-training/training-bundle.mjs export /tmp/yang-e2-bundle e2`，再用同样路径运行 `verify`。导出要求新目录；训练时只传入其中的 `trainer/`，其中只有训练及验证两份 JSONL，流程留出单独在 `workflow-eval/`，不是训练器的 `test.jsonl`。清单记录目录版本、文件字节数、SHA-256、出处及问法家族计数、单出处／多出处及有无原文的拒答计数。验证从仓库固定版本重建预期内容，不仅信任包里可被修改的清单；改动任一字节或塞入意外文件会失败。E2 的 21 条训练中 12 条单出处、1 条多出处、6 条有原文仍应拒答、2 条无原文应拒答。现有留出在仓库可见，只供工作流复验，不能当成封存盲测。本步仅封装数据，未启动训练。

### E2 0.5B 离线对照

保留原来的八题冒烟脚本。新脚本 `cpu_lora_e2.py` 把训练和评估拆为两个进程：`train` 只传经校验的 `trainer/`，用固定种子 183 将 21 条无放回洗牌训练一轮，记录 6 条验证题的前后损失；重载 LoRA 核验逐张量相同后才写完成记录。`eval` 另传流程留出 JSONL，用同一底座、同样给定原文和同样的解码参数比较无 LoRA 与加载 LoRA；四条里两条查出处、两条应拒答。它不是检索测试，不是封存盲测，也不支持临床用途。先用 bundle 校验，再分别运行：
```sh
python scripts/yang-training/cpu_lora_e2.py train --model /path/to/local-checkpoint --data /path/to/e2/trainer --output /path/to/new-run
python scripts/yang-training/cpu_lora_e2.py eval --model /path/to/local-checkpoint --holdout /path/to/e2/workflow-eval/visible-holdout.jsonl --adapter /path/to/new-run/adapter --output /path/to/new-eval
node scripts/yang-training/score-e2-cpu.mjs /path/to/new-eval/eval-result.json
```
权重及原始文本只在本地，不入仓库。两组严格按原始文本评分，超时另列，未经人工复核不展示任何生成文字。

实测：约 50 秒完成 21 步，96 个 LoRA 张量变化，保存重载一致。6 条验证题平均损失 1.494 → 1.333；同原文的 4 条流程留出，格式合格 0/4 → 2/4，正确出处仍 0/2，合格拒答仍 0/2。逐条看，两条通过格式的答案都没引用，且答非所问或误标题款；两条拒答理由分别是布尔值和空值，不是可读的解释。未训练 4B，也未接入 Portal。

### 格式与出处分开复核

E2 的离线评分保留原分，另报告证据：底座四题格式都不合格；适配器两道格式合格题均缺引文编号，其余两题未进入出处检查。有合法编号也只表示选中了提供的材料，不能证明答复意思正确。新增只展示资料的实验通道：经明确人工标记为查书的测试用例才能采用同版本的现有条目，卡片内容直接来自原目录，生成器不能添改链接、版次或文字；不存在、重复或过期编号不显示，个体语境不经此路径。它只返回古籍原文，并非自动答复或健康建议。使用旧归档复跑确认两组所有原始分数和运行指标逐项不变，本次无新推理、无部署。

### E3：同题证据取舍

E3 新增 11 个短引、18 条问答，总计 30 训练／9 验证／23 可见流程留出。选录[《保生心鑑》](https://jicheng.tw/tcm/book/%E4%BF%9D%E7%94%9F%E5%BF%83%E9%91%91/index.html)清经锄堂蓝格钞本（平图 011819）及[《本草擇要綱目》](https://jicheng.tw/tcm/book/%E6%9C%AC%E8%8D%89%E6%93%87%E8%A6%81%E7%B6%B1%E7%9B%AE/index.html)1936 年《珍本医书集成》第二册所录公版文本，只取序、书目、凡例、跋中与文献查读有关的文字。底本信息取自原站，核过其文字与[公版文本编辑授权](https://jicheng.tw/tcm/copyright.html)，没有核对影印原页，也未纳入相邻方药或疗法。

对照例让两条数字相近但作用不同的古籍引文同时出现：问序一时不能拿凡例当出处；若问二者如何记数则两条皆引，留下第三条无关候选不用。新留出整组来自《保生心鑑》「引用诸书」，包括同一批材料中只选一条、需选两条、有材料仍不支持结论的情况，不进训练包。已实跑 `training-bundle.mjs export <新路径> e3` 与 `verify <相同路径> e3`；E2 旧清单及文件指纹逐字节保持一致。E3 未训练，不能拿数据扩充当作模型能力进步。

`retrieval-measure.mjs --e3` 对 E3 验证同一套旧检索算法：新增三道查书取齐 2/3，三道不应回答的问题仍全部得到候选。已有 17 条留出题换大语料库后的汇总不变，其中可答 9 条里 5 条取齐。另一项实验是给原底座和旧 E2 LoRA 同样的 E3 原文，以 `cpu_lora_e2.py eval --revision e3` 运行六条新增流程留出。此命令**不重新训练**，旧适配器、初始检查点、E3 评测文件均做指纹检查。它衡量旧小模型在新篇章上的迁移，不是完整系统准确率。

六条实际结果：底座与旧 E2 LoRA 的格式分别为 2/6、5/6，精确出处皆 0/3、合格拒答皆 0/3。LoRA 三道应拒答的题全部给了肯定答复（底座有一道同样明确），两组在同一道个人健康问题都给出了无依据的建议。LoRA 格式合格的五个答案全部没有引用。即便提供正确篇章，格式改善也没带来可靠出处或安全性改善。不应向站点放出自由健康问答，也不根据这个小样本概括其他模型能力。

### G1 独立保留组（尚未评分）

G1 使用训练和可见评测均未使用的两部书的序文，6 道合成题（3 道有出处、3 道应拒答），只在本地冻结。仓库的 `g1-commitment.json` 只公布数量和两个文件的 SHA-256：给推理的文件仅含问题和已核对原文，评分文件另有预期结论；真实题目、答案与短引不进 Git，也不进入训练目录。脚本检查已知问法、同书同篇章、规范化引文不与 E3 的任何分组相交；并不能证明基础模型从未看过这些古籍或相似问法。变更题目或答案需另开新组，不覆盖 G1。已经实际冻结和复验指纹，尚未用任何模型跑 G1。

### 开发内测工作台

用 `YANG_READING_LAB=1 npm run dev` 打开 `/toolkits/yang` 的内测入口。工作台分成「查古籍原文」和「查看虚构生活记录」两条路径。查古籍页没有文本输入或档案选择器，只能选择典籍、篇章和打开原文链接；即使同一浏览器已经保存演示笔记，查书页也不会读取笔记存储。笔记仍只使用已有虚构案例，古籍页不会接入模型。两条新增工作台路径在正式构建中固定为 404，即使现场误设开发开关也不改变。

内测目录单独版本：保留公开 5 部 10 条，再加 4 部 8 条已核对历史选录，即内测 9 部 18 条。新增仅取序、凡例中有关编纂和记录的短引；不搬完整篇章或方药。一个篇章有多条短引时，每项会标明不同引句，对应各自原站定位与底本。内测版本不能当作公开目录版本使用；公开目录、E3 语料、G1 冻结材料不改。

### 1.5B 中档候选：解释与原文选择并列

新增 [Qwen 官方 1.5B GGUF 的固定版本](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9)，Apache-2.0；Q4_K_M 约 1.12 GB。脚本 `qwen15-e3.mjs` 验证官方文件长度及 SHA-256，在已有本地 CPU 后端运行，不注册服务、不使用真实个人资料、不读 G1。对同样六条 E3 流程留出分别做完整解释及只选已有引文 ID；后者的空列表不是可用的拒答说明。两种任务交替执行，分别记录加载、建上下文、到首个文本块和生成耗时，单次 25 秒截断。即使找到对应原文，也不能当成生成句义正确或适合治疗。

实跑完成 12 次、无超时。本机权重加载约 2.40 秒，完整解释每次约 2.76–4.83 秒，只选原文约 1.59–2.48 秒；这是不同模型和不同输出任务的观察，不是 4B 速度对照。完整解释精确引用 0/3；有一道拒答标签与格式正确，但内容又把节选数冒充全书数，因此严格格式加内容复核后合格拒答 0/3。只选原文只产生两个格式合格的结果，恰好都在本来不应选择的题上；三道查书未有一个格式和出处都正确。这证明中档候选能在现有设备完成，不证明能发布。未训练这批权重、未接 Portal。

同一 1.5B 的语法对照：在原脚本加 `--compare-selector-grammar`，交错运行同一题、同一候选、同一提示，只改变是否用 JSON schema 限制输出。空数组仍允许，候选包含非答案且不读取金标。12 次均完成，格式由 2/6 到 6/6，查书准确 0/3 到 2/3；但两组需拒答的题都没有给出空列表，且框定语法后 3/3 都选择了不应使用的出处（此前 2/3 有可解析的不当选择）。这不是健康问答的可用路由，不能把候选存在或格式合规当成作答许可。结果单列，不覆盖原实验，G1 未使用。

开发查书页也可直接按书名或篇章标题筛选，支持已审标题常用繁简写法，原文、病症、笔记等不进入匹配逻辑。筛选留在本页内存，不发送或持久化；更改关键词清除之前选中的出处，找不到时明确引导换关键词，不生成答复。公开页没有这个筛选入口。手机脚本可通过 `YANG_LAB_SCREENSHOT_DIR` 将内测页截图保存到本地用于审阅。

### E4：有引文仍不可答的不同原因

E4 新增 9 段历史序跋中的短引、22 条人工问答，总计 84 条（42 训练、13 验证、29 可见流程留出）。文本对照[《本草備要》陈序、自序、童序](https://jicheng.tw/tcm/book/%E6%9C%AC%E8%8D%89%E5%82%99%E8%A6%81/index.html)与[《本草綱目拾遺》小序](https://jicheng.tw/tcm/book/%E6%9C%AC%E8%8D%89%E7%B6%B1%E7%9B%AE%E6%8B%BE%E9%81%BA/index.html)，仅选早期序文原文、署名和书目史，不收现代注释、实际配方或用量。11 条新拒答例都给了真实引文，人工区分个人健康请求 5、材料不足 4、错误归属 2；标签是评测说明，不是诊断或上线规则。《本草綱目拾遺》小序整组 6 条留出，不进训练目录。实测 E4 训练包导出与指纹校验完成，重导出 E2、E3 的清单和指纹完全相同。E4 未训练或接入网站，G1 未使用。

### Qwen 1.5B: bounded CPU training feasibility (E4)
The earlier 1.5B test used GGUF for inference only. This experiment uses the
[pinned official Apache-2.0 Hugging Face checkpoint](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/989aa7980e4cf806f80c7fef2b1adb7bc71aa306)
(3,087,467,144-byte BF16 safetensors), not GGUF and not QLoRA. No GPU or
bitsandbytes was available in the observed Linux environment. The trainer
verifies all model files, detaches held-out data by accepting only the exact
E4 trainer folder, and trains only q/v rank-4 adapters on the last three layers.
It checks for finite loss, verifies exact reload, and records memory and time.
The 42 train and 13 validation rows tokenize without truncation (maximum 511
and 327 respectively). Validation loss does not establish citation or refusal
accuracy. G1 is not an input to this stage.

With Torch 2.10.0 CPU, PEFT 0.18.1 and Transformers 4.57.6 already installed,
run from `frontend` after exporting the verified E4 bundle. Keep checkpoints
and outputs outside Git on disk with at least 4 GiB free; ensure adequate idle
memory before loading on a shared host. For a short feasibility run:

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 timeout -k 5s 180s python scripts/yang-training/cpu_lora_qwen15.py \
  --model "$PINNED_QWEN15_HF" --data "$E4_BUNDLE/trainer" --output "$NEW_OUTPUT" --steps 2 --smoke-validation
```

Only after feasibility is verified, use a fresh output directory for a full
42-step E4 epoch. Compare the unchanged base checkpoint with that adapter on
all six newly held E4 questions (te24–te29), in a separate invocation supplying
the same excerpts to both. Report exact citations on the three lookup items
and abstention on the three cases with related but insufficient or
out-of-scope material. Keep malformed, timed-out, and inappropriate answers
separate; no rewrite or fallback contributes to the model score. Do not tune
on this visible group or open G1 unless the candidate passes workflow checks.

Actual CPU smoke: the first 180-second attempt logged two completed optimizer
steps but did not finish validation or save an adapter. With a fixed
three-row validation subset, two steps completed and a 58,368-parameter
adapter saved and reloaded bit-for-bit (12 changed tensors, 104.24 seconds,
peak RSS 3,276 MiB). The three-row mean loss was 1.3682 → 1.3690, not an
improvement. Time outside the optimizer steps dominated: validation afterward
took 80.94 seconds. This is a feasibility result, not a release or quality gate.
Metrics are in `frontend/scripts/yang-training/qwen15-e4-feasibility-metrics.json`.

For the completed full-epoch artifact only, run `eval_qwen15_e4.py` separately
with `--model`, `--holdout` (the bundle's `workflow-eval/visible-holdout.jsonl`),
`--training-run`, and a fresh `--output` directory. Each of the two variants
sees the identical prompt and excerpt set; order alternates by case.
`score-qwen15-e4.mjs` reports the raw structural/citation scores and which
results finished within both budgets. Inspect raw outputs locally for scope,
unsupported assertions, and faithful meaning. Do not publish raw output.

The first full 42-step attempt hit the eight-minute limit: pre-validation on
all 13 rows consumed 296.91 seconds, then seven optimizer steps finished.
The deadline hit during a subsequent model forward; there is no full adapter
or follow-up evaluation. Do not treat the partial run as a trained epoch or
retry the same configuration unchanged. An independent validation process and
bounded, resumable fitting would remove the all-or-nothing failure mode.

**Resume after a bounded interruption.** To fit without wasting completed
steps, run the same command against the same dedicated local run directory
with `--steps 42 --checkpointed-steps N` (for example, `N=6`). This mode
performs no validation, writes model and AdamW tensors atomically after each
step, and resumes at the next row of the same pinned order. A mismatched
checkpoint, interrupted partial write, or corrupt checksum is never read as a
completed update. The two-step real Qwen run was split across fresh processes;
the 12 adapter tensors exactly matched the original uninterrupted two steps.
A separate tiny optimizer test also matched optimizer state after resume.

After all 42 checkpoints are present, run the same trainer command with
`--steps 42 --finalize-to "$NEW_VALIDATED_OUTPUT"` instead of
`--checkpointed-steps`. This validates the disabled-adapter baseline and
restored adapter on all 13 fixed validation rows in a new process. It writes
the separate completion receipt only after validation and reload pass.
Intermediate checkpoints and incomplete receipts never enter held-out scoring.

The resumed fit subsequently finished every row in the pinned epoch: 42 of 42
optimizer updates, exactly one per distinct training row, all checkpoint hashes
verified. The summed optimizer-step time was 146.45 seconds, excluding loading
and validation. For a slow local validation run, add
`--validation-progress "$SEPARATE_PROGRESS_DIR"` to finalization and reuse that
directory after interruption. It records a row only when both base and adapted
losses are finite, and binds the record to the exact weights, validation data,
and Torch build. It still requires all 13 pairs before producing a receipt.
Neither successful fitting nor per-row loss indicates readiness for real queries.

### Separate the HF deadline failure from an equivalent-input GGUF experiment

The resumed 42-step adapter passed all 13 validation-loss computations
(1.6273 → 1.5225; 12 changed tensors reloaded exactly). The original paired
HF BF16 run did **not** yield an answer-quality result: all 10 observed attempts
reached the per-call 45-second budget (2–7 generated tokens, 46.74–62.55 seconds
including stopping delay), and the 595-second outer cap ended the run before
the last two observations. Neither an incomplete nor a timed-out item counts
as a refusal.

For the separately measured llama.cpp run, convert the *same* pinned HF
base to BF16 GGUF, not the earlier separately published 4-bit model. Use
the [llama.cpp converter](https://github.com/ggml-org/llama.cpp/blob/d2afcd547275f32b56fe217d5922f5d6e08f6a1f/convert_lora_to_gguf.py)
from the pinned release bundle; disk-backed temporary space is needed. The
F32 GGUF LoRA preserved all 12 tensor values and alpha 8. The runner verifies
file fingerprints and exact prompt token IDs from the pinned HF tokenizer
before generation. It alternates base and adapter using fresh contexts,
with the same provided passages, greedy settings and deadlines. The GGUF
benchmark is a distinct runtime measurement, not a replacement HF result.
None of the models or artifacts are delivered by the live Portal.

The BF16 GGUF probe verified all six prompt token sequences, but both first
calls timed out (50.31s base, 45.48s adapter), so it was stopped, not scored.
The Q8_0 GGUF quantized from the same HF source completed 12/12 calls in
2.99–5.26s with identical per-case tokens and the same separate F32 adapter.
On three answerable prompts, exact citation IDs went from 0/3 to 1/3, but
citation **and** faithful, properly formatted content remained 0/3 in both.
The one matching ID accompanied a wrong year and omitted the month
([Palace Museum chronology](https://www.dpm.org.cn/court/lineage/226263.html?isappinstalled=0):
Qianlong yǐyǒu is 1765, not 1755). Structured abstentions stayed 2/3;
with a clear supporting reason, 0/3 → 1/3. The adapter also attempted an
answer on the false-attribution case instead of declining. This small visible
workflow test is not a clinical or general-capability result. Neither pipeline
is suitable for enabling freeform generation; retain verified original-text
lookup and keep the sealed G1 cases untouched.

The development-only reading lab now presents the selected quotation as a
separate evidence card, explicitly distinguishing what the words establish
from year conversion, attribution, and whole-book counts that need another
reference. The copy button exports only the exact original characters, title,
chapter, edition, scoped source link, and catalogue version. Clipboard denial
shows a read-only manual-copy field; changing the selected quotation clears
the previous copy status. Lookup does not fetch from an external model, read
a notes key, store a search, or generate a diagnosis.

The internal mobile reading lab can put two selected excerpts from the same
book on one screen. Each retains its own original text, chapter, edition,
link and copy control. It does not supply a suggested second excerpt, merge
counts or rank editions. Leaving the current book, changing the first excerpt
or changing the catalogue filter clears the comparison. The public preview
does not enable this control.

### Human evidence-review calibration (not model training)

A separate six-case reviewer packet uses four short historical excerpts from
[《養生四要》](https://jicheng.tw/tcm/book/%E9%A4%8A%E7%94%9F%E5%9B%9B%E8%A6%81/index.html)
and [《醫學讀書志》](https://jicheng.tw/tcm/book/%E9%86%AB%E5%AD%B8%E8%AE%80%E6%9B%B8%E5%BF%97/index.html),
including two differently labelled catalogue entries for the same title. It
records the scope and explicit traps: reversing source and count, guessing a
writing date, treating book entries as proof of an edition, and misattributing
one catalogue's entry to another. The transcriptions are historical
public-domain text, with the repository's
[CC0 editorial terms](https://jicheng.tw/tcm/copyright.html); the source record
does not guess a physical edition where none is listed.

The machine score remains separate. A release-review candidate only earns a
grounded answer or grounded refusal when the structure, appropriate citation
or decision, budget and a human verdict with a reason all pass. Each verdict
binds to the exact output and budget flags rather than just a case ID. The
fixtures demonstrate that three exact ID matches can yield only one
supported, fully reviewed answer, and that a timeout never earns an
abstention. This is reviewer calibration, not a new model result. It does not
change E1–E4, is not a training input, and does not use G1.

### First paired run on the separate editorial packet

The same pinned Q8_0 checkpoint and frozen E4 LoRA completed 12 of 12 calls
on the six new reviewer-calibration cases (2.46–4.09 seconds, no limits hit).
The prompt exporter used only question and selected source fields; it did not
give either mode the expected decision, citations or reviewer notes. Exact
token IDs matched in both modes, with alternating order and fresh contexts.

The base returned no sufficiently supported content on the three answerable
items; the adapter gave substantively supported content on two, but one omitted
the required citations and the other added an unrelated one. Correctly cited
and substantiated answers therefore remained **0/3 → 0/3**. Both were
structurally marked as abstaining on 3/3 cases, but only 1/3 abstentions in
each mode had a sound reason. In one example, the adapter's decision said
abstain while the text swapped the two catalogue attributions. These are
visible reviewer-calibration results, not an independent clinical or sealed
model assessment. No fitting, tuning, app integration or G1 access occurred.
Machine metrics and hash-bound human reasons (not raw replies) are in
`qwen15-editorial-q8-metrics.json`.

## Portal 示例版交付范围

用户可在原站从「养」进入日常问答、古籍工作台和虚构笔记。正式构建的问答只有可点击的审核示例，没有自由文本输入；「反馈尝试结果」先显示将要保存的预设观察，经确认后才写入浏览器。换档或取消不保存，删除后不再用于下次回复。档案、观察和偏好皆为固定虚构选项，不跨设备同步，未连接任何模型、API 或真实档案。历次开发记录所述的路由 404 指发布前的构建；此版本只开放上述可试内容，离线实验和未通过验收的模型仍不接入。

用生产构建启动回环实例，给 `scripts/yang-reading-lab-browser-smoke.mjs` 追加 `release`，验证手机上的正式入口、无健康输入框、确认/取消、跨档隔离、下轮回复和来源对照。
