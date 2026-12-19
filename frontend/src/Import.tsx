import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  CircleAlert,
  Download,
  FileSpreadsheet,
  FileText,
  LoaderCircle,
  UploadCloud,
} from "lucide-react";
import type { Batch, Pair, Product, RequestLine } from "./types";
import { preview, request, template } from "./api";

type Props = {
  t: Pair;
  done: (id: string) => void;
  example: Batch;
  lock: (value: boolean) => void;
};
export default function Import({ t, done, example, lock }: Props) {
  const [name, setName] = useState(
    "RFQ-" + new Date().toISOString().slice(2, 10).replaceAll("-", ""),
  );
  const [tab, setTab] = useState<"paste" | "file">("paste");
  const [content, setContent] = useState("");
  const [rfq, setRfq] = useState<File>();
  const [cat, setCat] = useState<File>();
  const [demo, setDemo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [ready, setReady] = useState<Batch>();
  const [idempotency, setKey] = useState(crypto.randomUUID());
  useEffect(() => {
    setReady(undefined);
    setError("");
    setKey(crypto.randomUUID());
  }, [name, tab, content, rfq, cat, demo]);
  async function process() {
    lock(true);
    setBusy(true);
    setError("");
    try {
      if (!ready) {
        const file =
          tab === "paste"
            ? new File([content], "rfq.txt", { type: "text/plain" })
            : rfq;
        if (!file) throw new Error(t("先提供询价单", "Supply an RFQ"));
        const [lines, catalog] = await Promise.all([
          preview<RequestLine>(file, "rfq"),
          demo
            ? Promise.resolve(example.catalog)
            : cat
              ? preview<Product>(cat, "catalog")
              : Promise.reject(new Error(t("请提供目录", "Supply a catalog"))),
        ]);
        setReady({ title: name.trim(), lines, catalog });
      } else {
        const { id } = await request<{ id: string }>(
          "/batches",
          ready,
          "POST",
          idempotency,
        );
        done(id);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      lock(false);
      setBusy(false);
    }
  }
  const canStart = !!(
    name.trim() &&
    (tab === "file" ? rfq : content.trim()) &&
    (demo || cat) &&
    !busy
  );
  const sample = () => {
    setTab("paste");
    setDemo(true);
    setName("RFQ-2419");
    setContent(
      example.lines
        .map((l) => [l.line, l.description, l.quantity].join("\t"))
        .join("\n"),
    );
  };
  return (
    <div className="importForm">
      {!ready ? (
        <fieldset disabled={busy}>
          <div className="flexLine">
            <label className="inputLabel" htmlFor="batchName">
              {t("核对名称", "Batch title")}
            </label>
            <button className="link" onClick={sample}>
              {t("填入整套示例", "Use example files")}
            </button>
          </div>
          <input
            className="input"
            id="batchName"
            value={name}
            maxLength={100}
            onChange={(e) => setName(e.target.value)}
          />
          <div className="flexLine">
            <h3>{t("买方询价", "Buyer RFQ")}</h3>
            <div className="seg">
              {(["paste", "file"] as const).map((v, i) => (
                <button
                  className={tab === v ? "selected" : ""}
                  key={v}
                  onClick={() => setTab(v)}
                >
                  {i ? t("上传文件", "Upload") : t("粘贴文本", "Paste")}
                </button>
              ))}
            </div>
          </div>
          {tab === "paste" ? (
            <>
              <textarea
                aria-label={t("询价原文", "RFQ text")}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                maxLength={120000}
                rows={4}
                placeholder={
                  "Socket head cap screw M6 x 20 ISO 4762 500 pcs\nHex nut M8 A2-70 DIN 934 250 pcs"
                }
              />
              <p className="muted">
                {t(
                  "每行一种商品，数量后加 pcs。支持从表格粘贴行号、描述和数量。",
                  "One item per line, including quantity in pcs. Tab-separated columns are supported.",
                )}
              </p>
            </>
          ) : (
            <Drop t={t} file={rfq} assign={setRfq} role="rfq" />
          )}
          <div className="flexLine">
            <h3>{t("供应商目录", "Supplier catalog")}</h3>
            <label className="choice">
              <input
                type="checkbox"
                checked={demo}
                onChange={(e) => setDemo(e.target.checked)}
              />
              {t("使用示例目录", "Use example catalog")}
            </label>
          </div>
          {!demo ? (
            <Drop t={t} file={cat} assign={setCat} role="catalog" />
          ) : (
            <div className="selectedFile">
              <FileSpreadsheet size={18} /> catalog.csv ·{" "}
              {example.catalog.length} {t("条虚构料号", "fictional SKUs")}
            </div>
          )}
          <div className="templates">
            <Download size={15} />
            <span>{t("下载样表", "Download examples")}</span>
            <button
              className="link"
              onClick={() =>
                template("rfq.csv", [
                  ["line", "description", "quantity"],
                  ...example.lines.map((x) => [
                    x.line,
                    x.description,
                    String(x.quantity),
                  ]),
                ])
              }
            >
              rfq.csv
            </button>
            <button
              className="link"
              onClick={() =>
                template("catalog.csv", [
                  ["sku", "description"],
                  ...example.catalog.map((x) => [x.sku, x.description]),
                ])
              }
            >
              catalog.csv
            </button>
          </div>
          <p className="muted">
            {t(
              "支持公制紧固件，每次最多 200 行询价、2,000 条目录，每份 4 MiB。只在本机处理，历史记录会保存两份输入中的文本。",
              "Metric fasteners only. Up to 200 lines and 2,000 SKUs, 4 MiB per file. Parsed text is stored in local history.",
            )}
          </p>
        </fieldset>
      ) : (
        <>
          <div className="previewSummary">
            <Check />
            {ready.lines.length} {t("行询价", "lines")} · {ready.catalog.length}{" "}
            {t("条目录", "SKUs")}
          </div>
          <h3>{t("请核对导入内容", "Check imported data")}</h3>
          <div className="previewTable">
            {ready.lines.map((r) => (
              <div key={r.line}>
                <b className="mono">{r.line}</b>
                <span>{r.description}</span>
                <strong>{r.quantity || "—"} pcs</strong>
              </div>
            ))}
          </div>
          <h3>{t("目录前 3 条", "First 3 catalog rows")}</h3>
          <div className="previewTable">
            {ready.catalog.slice(0, 3).map((p) => (
              <div key={p.sku}>
                <b className="mono">{p.sku}</b>
                <span>{p.description}</span>
              </div>
            ))}
          </div>
          <p className="muted">
            {t(
              "请确认没有漏行或错列。文件中未标明的数量将留空。",
              "Check for missing lines or shifted columns. Unknown quantities stay blank.",
            )}
          </p>
        </>
      )}
      {error && (
        <p className="alert" role="alert">
          <CircleAlert size={17} />
          {error}
        </p>
      )}
      <div className="modalActions">
        {ready && (
          <button
            disabled={busy}
            className="button"
            onClick={() => setReady(undefined)}
          >
            {t("返回修改", "Back")}
          </button>
        )}
        <button
          disabled={!canStart}
          className="button primary"
          onClick={process}
        >
          {busy ? (
            <>
              <LoaderCircle className="spin" />
              {t("正在处理", "Processing")}
            </>
          ) : (
            <>
              {ready
                ? t("开始核对", "Run review")
                : t("预览数据", "Preview rows")}
              <ArrowRight />
            </>
          )}
        </button>
      </div>
    </div>
  );
}

function Drop({
  t,
  file,
  assign,
  role,
}: {
  t: Pair;
  file?: File;
  assign: (f: File) => void;
  role: "catalog" | "rfq";
}) {
  const [active, setActive] = useState(false);
  return (
    <label
      className={"dropZone" + (active ? " active" : "")}
      onDragOver={(e) => {
        e.preventDefault();
        setActive(true);
      }}
      onDragLeave={() => setActive(false)}
      onDrop={(e) => {
        e.preventDefault();
        setActive(false);
        const f = e.dataTransfer.files[0];
        if (f) assign(f);
      }}
    >
      <input
        type="file"
        accept={".txt,.csv,.tsv,.xlsx" + (role === "rfq" ? ",.pdf" : "")}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) assign(f);
        }}
      />
      {file ? <FileText /> : <UploadCloud />}
      <div>
        <strong>
          {file ? file.name : t("选择文件或拖到这里", "Choose or drop a file")}
        </strong>
        <p>
          {role === "rfq"
            ? t(
                "CSV、XLSX、TXT、TSV 或单行文字 PDF，不支持扫描件",
                "CSV, XLSX, TXT, TSV or one-line-per-item text PDF",
              )
            : t(
                "CSV、XLSX、TXT 或 TSV，列名为 sku 和 description",
                "CSV, XLSX, TXT or TSV with sku and description",
              )}
        </p>
      </div>
    </label>
  );
}
