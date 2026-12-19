import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Copy,
  Download,
  FileArchive,
  FileSpreadsheet,
  Globe2,
  LoaderCircle,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { download, request, shortSpecs, statusName, formatField } from "./api";
import type {
  Answer,
  Field,
  Health,
  Locale,
  Page,
  Pair,
  Product,
  RecordData,
  Result,
} from "./types";

export function Modal({
  title,
  t,
  children,
  close,
  locked = false,
  wide = false,
}: {
  title: string;
  t: Pair;
  children: ReactNode;
  close: () => void;
  locked?: boolean;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={(e) => {
        e.preventDefault();
        if (!locked) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !locked) close();
      }}
      aria-label={title}
    >
      <div className="modalBox">
        <header>
          <h2>{title}</h2>
          <button
            disabled={locked}
            className="icon"
            onClick={close}
            aria-label={t("关闭", "Close")}
          >
            <X />
          </button>
        </header>
        <div className="modalContent">{children}</div>
      </div>
    </dialog>
  );
}
interface CatalogResult {
  method: string;
  constraints: Partial<Record<Field, string>>;
  items: Product[];
  page: number;
  total: number;
  partial: boolean;
}
export function Catalog({
  t,
  items,
  id,
}: {
  t: Pair;
  items: Product[];
  id: string;
}) {
  const [q, setQ] = useState("");
  const [result, setResult] = useState<CatalogResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const list = items.filter((p) =>
    (p.sku + " " + p.description)
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  );
  const [page, setPage] = useState(0);
  const size = 30;
  async function lookup(term: string, p = 1) {
    if (!term.trim() || busy) return;
    setQ(term);
    setBusy(true);
    setError("");
    try {
      const data = await request<CatalogResult>(
        "/batches/" + id + "/searches",
        { query: term, page: p, pageSize: size },
      );
      setResult(data);
      setPage(p - 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const visible = result?.items || list.slice(page * size, (page + 1) * size);
  return (
    <>
      <form
        className="catalogQuery"
        onSubmit={(e) => {
          e.preventDefault();
          lookup(q);
        }}
      >
        <label className="searchBox">
          <Search size={17} />
          <input
            aria-label={t("搜索目录", "Search catalog")}
            value={q}
            maxLength={200}
            disabled={busy}
            placeholder={t("按料号或描述搜索", "Search SKU or text")}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(0);
              setResult(undefined);
            }}
          />
        </label>
        <button className="button primary" disabled={busy || !q.trim()}>
          {busy ? <LoaderCircle className="spin" /> : <Sparkles />}
          {t("跨语言检索", "Find across languages")}
        </button>
      </form>
      <div className="prompts">
        {["M6 x 20 socket cap", "A4-70", "Flat washers"].map((term) => (
          <button key={term} disabled={busy} onClick={() => lookup(term)}>
            {term}
          </button>
        ))}
      </div>
      <div className="muted">
        {items[0]?.source} / {result?.total ?? list.length} SKU
      </div>
      {result && (
        <div className="searchReport">
          {result.method === "sku"
            ? t("完全相同的料号", "Exact SKU")
            : result.method === "fields"
              ? t("按已识别字段筛选", "Filtered by recognized fields") +
                " · " +
                Object.entries(result.constraints)
                  .map(([k, v]) => formatField(k as Field, v, t))
                  .join(" / ")
              : t("相似文本，仅供查阅", "Similar text for reference only")}
          {result.partial && result.method === "fields" && (
            <p>
              {t(
                "部分描述未识别，请查看下方原文。",
                "Some terms were not recognized. Check the text below.",
              )}
            </p>
          )}
        </div>
      )}
      {error && <p className="alert">{error}</p>}
      <div className="catRows">
        {visible.map((p) => (
          <div key={p.sku}>
            <span className="mono">{p.row}</span>
            <b className="mono">{p.sku}</b>
            <span>{p.description}</span>
          </div>
        ))}
        {!visible.length && (
          <div className="muted">{t("没有相符的料号", "No SKUs found")}</div>
        )}
      </div>
      <PageNav
        t={t}
        current={page + 1}
        total={Math.ceil((result?.total ?? list.length) / size)}
        change={(d) => (result ? lookup(q, page + d + 1) : setPage(page + d))}
      />
    </>
  );
}
function PageNav({
  t,
  current,
  total,
  change,
}: {
  t: Pair;
  current: number;
  total: number;
  change: (n: number) => void;
}) {
  return total > 1 ? (
    <div className="pager modalPager">
      <button
        className="icon"
        disabled={current === 1}
        aria-label={t("上一页", "Previous page")}
        onClick={() => change(-1)}
      >
        <ChevronLeft />
      </button>
      {current} / {total}
      <button
        className="icon"
        disabled={current >= total}
        aria-label={t("下一页", "Next page")}
        onClick={() => change(1)}
      >
        <ChevronRight />
      </button>
    </div>
  ) : null;
}
export function History({
  t,
  select,
  id,
  remove,
}: {
  t: Pair;
  select: (id: string) => void;
  id?: string;
  remove: () => void;
}) {
  const [data, setData] = useState<Page>();
  const [page, setPage] = useState(1);
  const [deleting, setDeleting] = useState("");
  const [error, setError] = useState("");
  const [tick, reload] = useState(0);
  useEffect(() => {
    let ignore = false;
    request<Page>("/batches?pageSize=8&page=" + page)
      .then((r) => {
        if (!ignore) setData(r);
      })
      .catch((e) => setError(e.message));
    return () => {
      ignore = true;
    };
  }, [page, tick]);
  async function erase() {
    try {
      await request("/batches/" + deleting, undefined, "DELETE");
      if (id === deleting) {
        remove();
        return;
      }
      if (data?.items.length === 1 && page > 1) setPage(page - 1);
      setDeleting("");
      reload((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <p className="muted">
        {t(
          "仅在本机保存，删除后无法在工作台中恢复。",
          "Saved locally. Deleted batches cannot be restored from this app.",
        )}
      </p>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {data?.items.map((r) => (
        <div key={r.id} className="historyItem">
          {deleting === r.id ? (
            <>
              <span>
                {t("删除", "Delete")} <b>{r.title}</b>?
              </span>
              <button className="button" onClick={() => setDeleting("")}>
                {t("取消", "Cancel")}
              </button>
              <button className="button danger" onClick={erase}>
                {t("确认删除", "Delete batch")}
              </button>
            </>
          ) : (
            <>
              <button className="historyLink" onClick={() => select(r.id)}>
                <strong>{r.title}</strong>
                {r.id === id && <span>{t("当前", "Current")}</span>}
                <small>
                  {new Date(r.createdAt).toLocaleString(t("zh-CN", "en-US"))} ·{" "}
                  {r.lines} {t("行", "lines")} · {r.reviewed}{" "}
                  {t("已处理", "reviewed")}
                </small>
              </button>
              <button
                className="icon"
                aria-label={t("删除核对", "Delete batch") + " " + r.title}
                onClick={() => setDeleting(r.id)}
              >
                <Trash2 />
              </button>
            </>
          )}
        </div>
      ))}
      {data && !data.items.length && (
        <div className="empty">{t("还没有历史记录", "No batches yet")}</div>
      )}
      {data && (
        <PageNav
          t={t}
          current={page}
          total={Math.ceil(data.total / data.pageSize)}
          change={(d) => setPage(page + d)}
        />
      )}
    </>
  );
}
export function Draft({ t, draft }: { t: Pair; draft: string }) {
  const [text, setText] = useState(draft);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      ref.current?.select();
      setError(true);
    }
  }
  return (
    <>
      <p className="muted">
        {t(
          "只包含需要买方确认的行。可在复制前修改，关闭后不保留编辑，也不会自动发送。",
          "Only unresolved lines are included. Edits last until you close this window. Nothing is sent.",
        )}
      </p>
      <textarea
        ref={ref}
        className="letter"
        aria-label={t("英文邮件", "Buyer email")}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setCopied(false);
        }}
      />
      {error && (
        <div className="muted">
          {t(
            "请按 Ctrl+C 复制选中的草稿。",
            "Press Ctrl+C to copy the selected draft.",
          )}
        </div>
      )}
      <div className="modalActions">
        <button
          className="button primary"
          onClick={copy}
          disabled={!text.trim()}
        >
          {copied ? <Check /> : <Copy />}
          {copied ? t("已复制", "Copied") : t("复制草稿", "Copy draft")}
        </button>
      </div>
    </>
  );
}
export function Export({
  record,
  t,
  lock,
}: {
  record: RecordData;
  t: Pair;
  lock: (b: boolean) => void;
}) {
  const [language, setLanguage] = useState<Locale>("en");
  const [kind, setKind] = useState<"zip" | "html" | "xlsx">("zip");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  async function save() {
    setBusy(true);
    lock(true);
    setError("");
    try {
      await download(record.id, kind, language);
      setReady(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      lock(false);
    }
  }
  const options = [
    {
      kind: "zip",
      icon: FileArchive,
      title: t("完整交付包", "Delivery bundle"),
      body: record.draft ? "XLSX + HTML + TXT" : "XLSX + HTML",
    },
    {
      kind: "xlsx",
      icon: FileSpreadsheet,
      title: t("Excel 核对表", "Excel workbook"),
      body: t("明细、目录依据与追问", "Review, evidence and questions"),
    },
    {
      kind: "html",
      icon: Globe2,
      title: t("离线核对页", "Offline report"),
      body: t("浏览器打开，可打印", "Printable in a browser"),
    },
  ] as const;
  return (
    <>
      <div className="flexLine">
        <h3>{t("报告语言", "Report language")}</h3>
        <div className="seg">
          {(["en", "zh"] as const).map((l) => (
            <button
              key={l}
              className={language === l ? "selected" : ""}
              onClick={() => {
                setLanguage(l);
                setReady(false);
              }}
            >
              {l === "zh" ? "中文" : "English"}
            </button>
          ))}
        </div>
      </div>
      <div className="exportOptions">
        {options.map(({ kind: k, icon: Icon, title, body }) => (
          <button
            className={kind === k ? "chosen" : ""}
            key={k}
            onClick={() => {
              setKind(k);
              setReady(false);
            }}
          >
            <Icon />
            <span>
              <strong>{title}</strong>
              <small>{body}</small>
            </span>
            {kind === k && <Check />}
          </button>
        ))}
      </div>
      <p className="muted">
        {t(
          "导出整个批次，包含询价原文、候选目录行及文件名。内部备注和问答不会导出。发送前请确认可分享的范围。",
          "Includes the full batch, original descriptions, candidate rows and filenames. Internal notes and chat stay private. Check sharing permissions before sending.",
        )}
      </p>
      {error && <div className="alert">{error}</div>}
      <div className="modalActions">
        {ready && (
          <span role="status">{t("已发起下载", "Download started")}</span>
        )}
        <button className="button primary" disabled={busy} onClick={save}>
          {busy ? <LoaderCircle className="spin" /> : <Download />}
          {t("下载", "Download")} {kind.toUpperCase()}
        </button>
      </div>
    </>
  );
}
export function Ask({
  r,
  id,
  t,
  locale,
  configured,
}: {
  r: Result;
  id: string;
  t: Pair;
  locale: Locale;
  configured: boolean;
}) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Answer>();
  const [error, setError] = useState("");
  const [asked, setAsked] = useState("");
  const [useModel, setUseModel] = useState(configured);
  async function ask(q: string) {
    if (!q.trim() || busy) return;
    setBusy(true);
    setError("");
    setResult(undefined);
    setAsked(q);
    setQuestion("");
    try {
      setResult(
        await request<Answer>("/batches/" + id + "/answers", {
          line: r.request.line,
          question: q,
          locale,
          use_model: useModel,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const prompts = [
    t("为什么是这个结果？", "Why this result?"),
    t("原文在哪里？", "Where are the source rows?"),
    t("怎么用英文追问？", "Draft a clarification"),
  ];
  return (
    <>
      <div className="askContext">
        <span className="mono">#{r.request.line}</span> {r.request.description}
      </div>
      <div className="prompts">
        {prompts.map((q) => (
          <button disabled={busy} key={q} onClick={() => ask(q)}>
            {q}
          </button>
        ))}
      </div>
      <div className="conversation" aria-live="polite">
        {asked && <p className="userQuestion">{asked}</p>}
        {busy && (
          <div className="loading">
            <LoaderCircle className="spin" />
            {t("正在核对原文…", "Checking source rows…")}
          </div>
        )}
        {error && <p className="alert">{error}</p>}
        {result && (
          <div className="answer">
            <div className="answerTitle">
              <Sparkles size={17} />
              {result.mode === "generated"
                ? t("本地模型摘要", "Local model summary")
                : result.mode === "fallback"
                  ? t(
                      "模型输出未采用，展示核对依据",
                      "Model response withheld. Showing evidence.",
                    )
                  : t("核对依据", "Evidence")}
            </div>
            {result.summary && (
              <p>
                {result.summary}{" "}
                {result.citations.map((i) => (
                  <sup key={i}>[{i}]</sup>
                ))}
              </p>
            )}
            {result.facts.map((f) => (
              <article key={f.id}>
                <small className="mono">
                  [{f.id}] {f.source}
                </small>
                <p>{f.text}</p>
              </article>
            ))}
          </div>
        )}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="askForm"
      >
        <input
          className="input"
          maxLength={240}
          autoFocus
          value={question}
          placeholder={t(
            "询问这一行的规格、来源或追问方式",
            "Ask about this line or its sources",
          )}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button
          aria-label={t("提问", "Ask")}
          className="button primary"
          disabled={busy || !question.trim()}
        >
          <Send />
        </button>
      </form>
      <div className="flexLine muted">
        {configured ? (
          <label className="choice">
            <input
              type="checkbox"
              checked={useModel}
              onChange={() => setUseModel(!useModel)}
            />
            {t("使用本机语言模型", "Use local language model")}
          </label>
        ) : (
          <span>
            {t("当前使用规则和目录证据", "Using rules and catalog evidence")}
          </span>
        )}
        <span>{t("不会修改核对结果", "Read only")}</span>
      </div>
    </>
  );
}
export function ReviewDialog({
  t,
  r,
  apply,
}: {
  t: Pair;
  r: Result;
  apply: (note: string) => Promise<void>;
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const accept = r.status === "match",
    reopen = r.decision !== "open";
  return (
    <>
      <h3 className="reviewTitle">
        #{r.request.line} · {shortSpecs(r.specs)} / {statusName(r.status, t)}
      </h3>
      <p>
        {reopen
          ? t(
              "将撤回当前标记，保留处理记录。",
              "This removes the current decision but keeps its history.",
            )
          : accept
            ? t(
                "确认已核对料号 " +
                  r.candidates[0].product.sku +
                  " 的来源与已列参数。",
                "Confirm the source and checked fields for " +
                  r.candidates[0].product.sku +
                  ".",
              )
            : t(
                "保留原询价和差异，等买方回复后可新建核对。",
                "The open question stays in the report. Start a new batch after the buyer responds.",
              )}
      </p>
      <textarea
        aria-label={t("内部备注", "Internal note")}
        maxLength={300}
        rows={3}
        placeholder={t(
          "内部备注（选填，不会导出）",
          "Internal note (optional, excluded from exports)",
        )}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      {error && (
        <p className="alert">
          <CircleAlert />
          {error}
        </p>
      )}
      <div className="modalActions">
        <button
          className="button primary"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await apply(text);
            } catch (e) {
              setError((e as Error).message);
              setBusy(false);
            }
          }}
        >
          {reopen
            ? t("撤回标记", "Reopen")
            : accept
              ? t("确认已复核", "Accept this match")
              : t("保留疑问并搁置", "Place on hold")}
        </button>
      </div>
    </>
  );
}
export function Info({ t, health }: { t: Pair; health: Health }) {
  return (
    <div className="infoText">
      <div className="infoIntro">
        <ShieldCheck />
        <strong>{t("本机单人工作台", "Local single-user workspace")}</strong>
        <small>v{health.version}</small>
      </div>
      <h3>{t("如何核对", "How matching works")}</h3>
      <p>
        {health.retrieval === "hybrid"
          ? t(
              "同时按 BM25 关键词和 MiniLM 多语言向量召回，融合两个排名。",
              "Ranks from BM25 and multilingual MiniLM are fused.",
            )
          : t(
              "当前用 BM25 进行关键词检索。",
              "BM25 keyword retrieval is active.",
            )}
        {t(
          "程序再检查目录中的其余记录，防止忽略同规格的第二个料号。",
          " All remaining records are checked for duplicate or compatible entries.",
        )}
      </p>
      <h3>{t("哪些行可以确认", "When to accept a match")}</h3>
      <p>
        {t(
          "品类、直径、等级、数量和适用的长度完整，已列规格无冲突，且只剩一条相符记录。示意图仅辅助查看，不用于生产或选型。",
          "One record must agree with all stated fields. Type, diameter, grade, quantity and applicable length are required. Sketches are illustrative only.",
        )}
      </p>
      <h3>{t("问答和数据", "Answers and data")}</h3>
      <p>
        {health.modelConfigured
          ? t(
              "已配置本地语言模型。摘要仅供参考，以原始证据为准。",
              "Local chat is configured. Verify summaries against the source rows.",
            )
          : t(
              "未配置语言模型，问答直接返回比对证据。",
              "Without a chat model, answers show the evidence directly.",
            )}
        {t(
          "核对记录保存在本机，可从历史记录删除。不会代发邮件或给出价格。",
          " Batch history is stored locally and can be deleted. The app never sends mail or sets prices.",
        )}
      </p>
    </div>
  );
}
