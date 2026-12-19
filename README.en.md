# Threadline RFQ

[中文](README.md) · [Check runs](https://github.com/BryantZJQ/threadline-rfq/actions) · [RFQ](examples/rfq.csv) · [Catalog](examples/catalog.csv) · [Download the offline sample](https://raw.githubusercontent.com/BryantZJQ/threadline-rfq/main/examples/review.html)

A local workbench for checking English requests for quotation against Chinese fastener catalogs. It compares stated fields, traces each candidate back to its source row and drafts questions for the buyer.

**Try line 03.** The buyer requested 300 socket head cap screws in M8 × 35, DIN 912, class 12.9. Catalog row 7 looks close. It lists 30 mm. Threadline flags the conflict and leaves the unique SKU blank.

![The workbench compares the requested length with the catalog entry](assets/workbench-en.png)

## Run locally

Use Python 3.12 and Node.js 22.12 or newer. On Windows with the Python launcher and npm, double-click `start.cmd`. The first run downloads dependencies and builds the UI. For other platforms or manual setup, run these commands in the repository root.

```bash
python -m venv .venv
# Activate with source .venv/bin/activate or .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m threadline serve --open
```

If a package mirror is missing a pinned release, append `--index-url https://pypi.org/simple` to the install command. On setup failure, `start.cmd` retries once using PyPI for that installation only.

Open [the workbench](http://127.0.0.1:8765) and select **EN**. The built-in synthetic example has eight lines and 35 SKUs. Four lines have one eligible catalog row, two need clarification and two have conflicting fields. Use the arrow keys to move between lines. **Sources** shows the original wording. **Agent trace** shows which rows the policy checked. **Questions** opens a draft. Nothing is sent.

For just the ZIP file, skip the frontend and use the CLI with a fresh output path.

```bash
python -m threadline match --rfq examples/rfq.csv --catalog examples/catalog.csv --out outputs/review.zip
```

The ZIP contains a three-sheet Excel workbook, a printable offline HTML report and, when needed, a plain-text draft. The CLI leaves no batch history.

## How a decision works

1. [Parse](threadline/ingest.py) one item per row and preserve the source location. [Extract](threadline/specs.py) metric size, pitch, grade, family, standard, finish and thread coverage. Missing pitch stays unknown.
2. [Retrieve](threadline/retrieval.py) with BM25 over raw terms and normalized fields. Optional 384-dimensional multilingual embeddings are mean-pooled, normalized and combined with BM25 using reciprocal rank fusion.
3. [Verify](threadline/agent.py) the top eight, then sweep every remaining record for competing variants. Only one eligible row with the required fields and quantity can advance to review. Ties, unresolved modifiers and discrepancies require clarification. The workbench shows at most three candidates and reports the total viable count.
4. [Answer](threadline/answers.py) questions using the current row's retrieved evidence. An optional local LLM chooses among read-only tools and can synthesize one cited sentence. Strong intents, schema checks, reference checks and value comparisons constrain this step. Invalid or unavailable answers fall back to evidence cards. These checks cannot catch every language error. The model cannot approve a SKU, change a quantity, send email or set prices.
5. [Record](threadline/store.py) human decisions with SQLite, idempotency keys and optimistic row versions. [Export](threadline/reports.py) the comparison without internal notes or chat. See the [versioned API schema](http://127.0.0.1:8765/api/v1/openapi.json) while the server is running.

## Local AI options

The base installation runs lexical retrieval and rule-based evidence cards. It makes no model calls. A separate installer downloads pinned files and verifies their SHA-256 hashes. Review each upstream license before use. No weights or native runtimes are committed.

```bash
python -m pip install -r requirements-ai.txt
python -m scripts.fetch_models
# Optional Windows x64 chat server and model
python -m scripts.fetch_models --chat --windows-runtime
python -m scripts.fetch_models --chat --windows-runtime --check
python -m threadline serve --local-chat --open
```

The first download installs [multilingual MiniLM](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2) and its tokenizer, about 135 MB. Adding [Qwen2.5 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) brings the total to about 1.28 GB. The optional mirror flag is `--source modelscope`. You can run either retrieval mode with or without a chat server.

To use a trusted local OpenAI-compatible chat server with structured JSON responses, set `THREADLINE_LLM_URL` to a loopback HTTP base URL such as `http://127.0.0.1:8766/v1` and `THREADLINE_LLM_NAME` to its model alias (default `threadline`). Run `python -m scripts.check_models` from a second activated terminal with the same URL and installed embeddings to exercise actual generation. [Health](http://127.0.0.1:8765/api/v1/health) shows configuration only.

## Evaluation

On the 35 uniquely answerable cases in the [synthetic regression set](evals/cases.csv), raw BM25, field-aware BM25, dense retrieval and RRF placed the target first in **33, 35, 10 and 23** cases respectively. Numeric near-duplicates are a weak spot for this embedding model. The full verifier produced the expected status and SKU on all 70 fixtures in both [lexical](evals/lexical.json) and [hybrid](evals/hybrid.json) modes. These fixtures were developed alongside the rules. Customer accuracy remains unmeasured.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q --cov=threadline
python -m evals.run
python -m scripts.bench
# With optional embeddings
python -m evals.run --dense
python -m scripts.bench --dense
# From the activated environment after building the frontend
cd frontend
npx playwright install chromium --only-shell
npm test
```

The benchmark generates 200 RFQ lines and 2,000 catalog items, verifies all four states and checks the expected SKUs before reporting elapsed time.

## Boundaries

- One local operator. Keep the server on loopback. Web batches persist unencrypted in `.local/batches.sqlite3` until deleted from History. Downloads, backups and originals are separate. Use authorized, minimized data and inspect filenames and descriptions before sharing.
- Inputs are UTF-8 CSV, TSV, plain text, value-only single-sheet XLSX or simple selectable-text RFQ PDFs up to 12 pages. Limit each file to 4 MiB, each batch to 200 requests and 2,000 catalog rows. Use unique IDs and quantities in pieces. Start with `line,description,quantity` and `sku,description`. Separate size, material, grade, finish, standard, thread coverage and unit columns are also supported.
- The vocabulary covers six metric families. Scans, complex PDF tables, pack conversions and engineering drawings are outside scope. Sketches are illustrative. An aligned row requires human review. Confirm substitution, material suitability, stock, price and lead time with qualified parties.

Developed with AI assistance. All example records, test cases and screenshots are synthetic.
