# Threadline RFQ

**把英文紧固件询价逐行对到中文产品目录，标出冲突、缺失信息和可追溯的料号。**

[![Checks](https://github.com/BryantZJQ/threadline-rfq/actions/workflows/checks.yml/badge.svg)](https://github.com/BryantZJQ/threadline-rfq/actions/workflows/checks.yml) · [English](README.en.md) · [示例询价](examples/rfq.csv) · [示例目录](examples/catalog.csv) · [下载离线报告](https://raw.githubusercontent.com/BryantZJQ/threadline-rfq/main/examples/review.html)

买家要 **M8 × 35**，目录只有 25 mm 和 30 mm。一个相似度很高的搜索结果仍可能导致错报。Threadline 把原文、候选规格、来源行号和需要买家回答的问题放在同一处。打开示例的第 03 行即可复现。

![Threadline 中文核对台，第一行缺少材质等级](assets/workbench-zh.png)

## 一分钟看懂

首次运行会加载 8 行虚构询价和 35 条虚构料号。左侧可用 ↑ ↓ 切换行，右侧可以切换候选和查看原文。

| 询价 | 发生了什么 | 程序如何处理 |
| --- | --- | --- |
| 01 | M6 × 20，ISO 4762，未指定等级 | 目录第 2、3 行分别为 A2-70 和 A4-70。保留两项，草拟追问 |
| 02 | M10 × 40，DIN 933，8.8，镀锌 | 仅 HX-1040-88 符合已列要求，等待人工复核 |
| 03 | 要求长度 35 mm | 对照目录第 7 行的 30 mm，标出冲突，不填写唯一料号 |
| 08 | 要求 A4-70 | 同尺寸候选为 A2-70，保留原规格并追问 |

点 **原文依据** 回看来源，点 **Agent 轨迹** 查看每步检查数量。点 **问 AI** 查看带行号的解释。**导出结果** 会生成三表 Excel、离线 HTML 和有疑点时的英文邮件草稿。草稿保存在本地，程序没有发信或下单能力。

<details><summary>查看本地 Qwen 回答与原文引用</summary>

![本地模型对第 01 行的解释和三处引用](assets/answer.png)

</details>

## 在本机运行

使用 Python 3.12 和 Node.js 22.12+。Windows 安装好 Python Launcher 和 npm 后，双击 `start.cmd`。首次运行需要网络下载依赖和构建前端。也可以在仓库根目录分步运行。

```bash
python -m venv .venv
# Windows PowerShell 用 .\.venv\Scripts\Activate.ps1 激活
# macOS / Linux 用 source .venv/bin/activate 激活
python -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m threadline serve --open
```

若镜像源暂缺锁定版本，可在安装命令后加 `--index-url https://pypi.org/simple`。`start.cmd` 在首次依赖安装失败时，会自动使用官方 PyPI 重试一次，不改全局设置。

在浏览器打开 [127.0.0.1:8765](http://127.0.0.1:8765)。按 Ctrl+C 停止。更新前端源文件后重新执行构建命令。前端和后端同源，字体随构建产物提供。

只处理文件可以跳过 Node 和浏览器。命令行默认导出英文，新文件名须以 `.zip` 结尾，已有文件不会被覆盖。

```bash
python -m threadline match --rfq examples/rfq.csv --catalog examples/catalog.csv --out outputs/example.zip
```

## 启用真正的本地模型

基础安装使用 BM25 检索、逐字段校验和规则证据卡，**不会下载或调用模型**。下面两项可以分别启用。模型文件和运行时均未提交。

1. 向量检索。安装可选依赖和约 135 MB 的 [多语言 MiniLM](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2) 权重及分词器，重启后自动识别。

```bash
python -m pip install -r requirements-ai.txt
python -m scripts.fetch_models
```

2. 本地问答。Windows x64 可选择安装 [Qwen2.5 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) 和 [llama.cpp CPU b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368)。下列命令包含上一步的模型，合计约 1.28 GB。下载脚本按固定 SHA-256 校验，`--check` 只验证本机已有文件。如需使用 ModelScope，可在下载命令后加 `--source modelscope`。请先确认上游许可和适用条件。

```bash
python -m scripts.fetch_models --chat --windows-runtime
python -m scripts.fetch_models --chat --windows-runtime --check
python -m threadline serve --local-chat --open
```

其他平台可自行运行支持结构化 JSON 响应的本地聊天服务，在启动前设置 `THREADLINE_LLM_URL=http://127.0.0.1:8766/v1` 和 `THREADLINE_LLM_NAME`（默认 `threadline`）。只接受本机回环 HTTP 地址。配置的本地服务必须由你信任和管理。健康接口 [health](http://127.0.0.1:8765/api/v1/health) 区分 `hybrid` 和 `lexical`。`modelConfigured` 只表示设置了问答地址。要验证实际生成，在另一个已激活的终端设置同一 URL 后运行 `python -m scripts.check_models`。

## 从输入到结论

```mermaid
flowchart LR
    A[询价和目录] --> B[解析规格与来源行]
    B --> C[BM25 和可选 MiniLM]
    C --> D[前 8 条候选]
    D --> E[检查字段并扫描剩余目录]
    E --> F{唯一符合且要求完整?}
    F -->|是| G[待复核料号]
    F -->|否| H[待澄清 / 冲突 / 未收录]
    G --> I[带行号的证据]
    H --> I
    I --> J[只读问答与引用校验]
    I --> K[复核与导出]
```

- [规格解析](threadline/specs.py) 处理公制尺寸、别名、等级、标准、螺距、表面处理和螺纹范围。多个互相矛盾的字段或未解析的限定词会触发复核。没有填写的螺距不会被自动补全。
- [检索](threadline/retrieval.py) 把规格作为 BM25 词项。可选 ONNX 编码器将文本映射为 384 维向量，使用注意力掩码做均值池化与归一化，再用 RRF 融合两个排名。目录搜索可以直接查料号，识别出的规格会限制结果。
- [核对 Agent](threadline/agent.py) 按固定策略调用提取、检索、字段比较和追问工具。先检查前 8 条，再扫描其余记录。两个同规格料号即使一个排在第 24，也不能给出唯一匹配。每行最多展示 3 条候选，并保留相符总数。长度接近只影响冲突样本的展示顺序。
- [检索增强问答](threadline/answers.py) 根据当前行问题选择对照、原文、澄清或能力边界工具，取回原文和结构化证据。可选模型输出受类型限制的计划和带引用的摘要。程序检查引用、数字、字段和值的顺序，失败时退回证据卡。文本校验仍可能漏掉错误，结论、料号和导出内容均由确定性逻辑产生。
- [本地存储](threadline/store.py) 用 SQLite 保存批次和复核状态。创建与复核用 `Idempotency-Key` 去重，行版本防止两个页面相互覆盖。[API](threadline/api.py) 使用 `/api/v1` 与 `{code, message, data}`，可查看 [OpenAPI](http://127.0.0.1:8765/api/v1/openapi.json)。

## 评测与复现

[70 条自建回归样例](evals/cases.csv) 覆盖 35 条可匹配、18 条待澄清、12 条冲突和 5 条未收录。下表只比较 35 条有唯一目标的检索排名。

| 排名方法 | 第 1 名命中 | 前 3 名命中 | 平均倒数排名 |
| --- | ---: | ---: | ---: |
| 原文 BM25 | 33 / 35 | 35 / 35 | 0.9667 |
| BM25 加规格词项 | 35 / 35 | 35 / 35 | 1.0000 |
| 多语言 MiniLM | 10 / 35 | 18 / 35 | 0.4637 |
| RRF 融合 | 23 / 35 | 29 / 35 | 0.7679 |

向量模型容易混淆只差一个数字的料号。此集合上，加入向量反而降低了首位命中数。通过全目录校验后，[纯词项模式](evals/lexical.json) 和 [混合模式](evals/hybrid.json) 都有 70 条状态及目标料号符合预期。样例和规则共同开发，结果只用于发现回归，没有独立客户测试集。

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q --cov=threadline
python -m evals.run
python -m scripts.bench
# 安装向量依赖和权重后再运行以下两项
python -m evals.run --dense
python -m scripts.bench --dense
```

`scripts.bench` 使用程序生成的 200 行询价和 2,000 条目录，校验四类状态和目标料号，并分别计时核对与 ZIP 导出。浏览器测试需要先构建前端，并在已激活 Python 环境的终端运行。

```bash
cd frontend
npx playwright install chromium --only-shell
npm test
```

## 数据约束

- 支持内六角圆柱头、外六角、沉头、圆头、六角螺母和平垫圈。仅核对给定文字中可识别的公制要求。示意图不按比例绘制。
- 询价建议使用 `line,description,quantity`，目录使用 `sku,description`。每行一个物料，编号唯一，数量以件计。可另列 `size,material,grade,standard,finish,thread coverage,unit`。输入可用 UTF-8 CSV、TSV、纯文本和单工作表纯值 XLSX。询价还可使用每行一项、最多 12 页的可选中文字 PDF。扫描件、含多行表头的 PDF、公式、包装换算和英制换算超出范围。
- 每个输入文件最多 4 MiB，每批 200 行询价、2,000 条目录。导入前删除价格、姓名、电话和无关列，确认具有处理授权。导出包含原文、文件名与候选料号，请检查接收人。手工备注和问答内容不进入交付包。
- 单人本地应用，批次明文存于 `.local/batches.sqlite3`。历史记录支持删除。删除记录不会移除原始输入、备份或已下载的报告。请勿对外网开放端口。命令行匹配不写入批次库。
- 任何字段一致结果都需要人工复核。标准等效、工程适用性、实物检验、库存、价格与交期需另行确认。

本项目使用 AI 辅助开发。所有示例、评测数据和界面截图均使用虚构记录。
