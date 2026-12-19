import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  ArrowLeft,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Check,
  CircleCheck,
  CircleHelp,
  CircleMinus,
  FileSpreadsheet,
  Search,
  Sparkles,
  X,
  GitPullRequestArrow,
  NotebookPen,
  FileText,
  Layers3,
  CheckCheck,
  PauseCircle,
  RotateCcw,
} from "lucide-react";
import { Drawing, Thumb } from "./Parts";
import {
  fieldName,
  formatField,
  shortSpecs,
  statusName,
  statusList,
  finding,
} from "./api";
import type {
  Pair,
  Result,
  Candidate,
  Status,
  RecordData,
  DialogName,
  Field,
  Check as CheckType,
} from "./types";

export function Badge({ status, t }: { status: Status; t: Pair }) {
  const Icon = {
    clarify: CircleHelp,
    conflict: AlertTriangle,
    match: CircleCheck,
    unlisted: CircleMinus,
  }[status];
  return (
    <span className={"badge " + status}>
      <Icon size={14} strokeWidth={2.1} />
      {statusName(status, t)}
    </span>
  );
}
function titleOf(r: Result) {
  const desc = r.request.description;
  const before = desc.split(/\s+[mM]\s*\d/)[0].replace(/[,，; -]+$/, "");
  return before.length > 2 && before.length !== desc.length ? before : desc;
}
type Filters = Status | "all";
export function Queue({
  record,
  t,
  index,
  onSelect,
  filter,
  setFilter,
  search,
  setSearch,
  shown,
}: {
  record: RecordData;
  t: Pair;
  index: number;
  onSelect: (i: number) => void;
  filter: Filters;
  setFilter: (f: Filters) => void;
  search: string;
  setSearch: (s: string) => void;
  shown: number[];
}) {
  const [searching, setSearching] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const results = record.results;
  const reviewed = results.filter((r) => r.decision !== "open").length;
  useEffect(() => {
    const active = ref.current?.querySelector<HTMLElement>(
      "[aria-current=true]",
    );
    if (active && ref.current) {
      const parent = ref.current,
        top = active.offsetTop - parent.scrollTop;
      if (top < 40) parent.scrollTop = active.offsetTop - 40;
      if (top + active.offsetHeight > parent.clientHeight)
        parent.scrollTop =
          active.offsetTop + active.offsetHeight - parent.clientHeight;
    }
  }, [index, filter]);
  return (
    <section className="panel queue" aria-label={t("询价明细", "RFQ items")}>
      <div className="filters">
        {searching ? (
          <label className="searchBox">
            <Search size={18} />
            <input
              autoFocus
              placeholder={t(
                "按原文、行号或料号搜索",
                "Search by text, line or SKU",
              )}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setSearch("");
                  setSearching(false);
                }
              }}
            />
            <button
              className="icon"
              aria-label={t("关闭搜索", "Close search")}
              onClick={() => {
                setSearching(false);
                setSearch("");
              }}
            >
              <X />
            </button>
          </label>
        ) : (
          <>
            <div className="tabs" role="group" aria-label={t("筛选", "Filter")}>
              {(["all", ...statusList] as Filters[]).map((s) => {
                const n =
                  s === "all"
                    ? results.length
                    : results.filter((r) => r.status === s).length;
                return (
                  n > 0 && (
                    <button
                      key={s}
                      aria-pressed={filter === s}
                      className={filter === s ? "selected" : ""}
                      onClick={() => setFilter(s)}
                    >
                      {s === "all" ? t("全部", "All") : statusName(s, t)}{" "}
                      <span>{n}</span>
                    </button>
                  )
                );
              })}
            </div>
            <button
              className="icon searchButton"
              aria-label={t("搜索询价行", "Find a line")}
              onClick={() => setSearching(true)}
            >
              <Search />
            </button>
          </>
        )}
      </div>
      <div ref={ref} className="queueList">
        <div className="queueGrid tableHeader">
          <span>{t("行号", "Line")}</span>
          <span>{t("询价描述", "Buyer description")}</span>
          <span>
            {t("数量", "Qty")} <small> / pcs</small>
          </span>
          <span>{t("核对结果", "Result")}</span>
          <span />
        </div>
        {shown.map((i) => {
          const r = results[i];
          return (
            <button
              className="queueGrid row"
              key={r.request.line}
              aria-current={index === i}
              onClick={() => onSelect(i)}
            >
              <span className="lineNo mono">{r.request.line}</span>
              <span className="rowDesc">
                <span className="partPreview">
                  <Thumb family={r.specs.family} />
                </span>
                <span className="rowText">
                  <strong title={r.request.description}>{titleOf(r)}</strong>
                  <span className="mono">
                    {shortSpecs(r.specs) || r.request.source}
                  </span>
                </span>
              </span>
              <span className="mono quantity">
                {r.request.quantity?.toLocaleString("en-US") || "—"}
              </span>
              <span className="rowState">
                <Badge status={r.status} t={t} />
              </span>
              <span className="rowArrow">
                {r.decision === "accepted" ? (
                  <CheckCheck className="green" size={17} />
                ) : r.decision === "held" ? (
                  <PauseCircle size={16} />
                ) : (
                  <ChevronRight size={16} />
                )}
              </span>
            </button>
          );
        })}
        {!shown.length && (
          <div className="empty">
            <Search />
            {t("没有匹配的询价行", "No lines found")}
            <button
              className="link"
              onClick={() => {
                setFilter("all");
                setSearch("");
                setSearching(false);
              }}
            >
              {t("清除筛选", "Clear filters")}
            </button>
          </div>
        )}
      </div>
      <div className="queueFoot">
        <span>{t("共 " + shown.length + " 行", shown.length + " lines")}</span>
        <span className="reviewProgress">
          {t("已处理", "Reviewed")}{" "}
          <strong>
            {reviewed} / {results.length}
          </strong>
          <progress max={results.length} value={reviewed} />
        </span>
      </div>
    </section>
  );
}

function Evidence({ row, c, t }: { row: Result; c?: Candidate; t: Pair }) {
  const entries = [
    { icon: FileText, title: t("买方原文", "Buyer text"), data: row.request },
    ...(c
      ? [
          {
            icon: FileSpreadsheet,
            title: t("目录原文", "Catalog text"),
            data: c.product,
          },
        ]
      : []),
  ];
  return (
    <div className="evidence">
      {entries.map(({ icon: Icon, title, data }) => (
        <article key={title}>
          <div className="cellTitle">
            <Icon size={16} />
            {title}
            <span className="mono">
              {data.source} · {t("第 " + data.row + " 行", "row " + data.row)}
            </span>
          </div>
          <p>{data.description}</p>
        </article>
      ))}
      {c && (
        <p className="muted">
          {t(
            "以下排名反映检索顺序，最终核对以规格为准。",
            "Ranks reflect retrieval order. Field comparisons determine the result.",
          )}
        </p>
      )}
      {c && (
        <div className="ranks">
          {[
            ["BM25", c.lexical_rank],
            ["MiniLM", c.semantic_rank],
            ["RRF", c.retrieval_rank],
          ].map(([key, value]) => (
            <div key={key}>
              {key}
              <b className="mono">{value ? "#" + value : "—"}</b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
function Trace({ row, t }: { row: Result; t: Pair }) {
  const labels: Record<string, string> = {
    extract_specs: t("解析规格", "Extract fields"),
    retrieve: t("检索候选", "Retrieve catalog entries"),
    check_fields: t("逐项核对", "Check each field"),
    check_remainder: t("检查其余目录行", "Check remaining rows"),
    accept_evidence: t("保留唯一候选", "Keep one candidate"),
    ask_buyer: t("生成追问", "Draft a question"),
  };
  return (
    <ol className="trace">
      {row.trace.map(({ tool, detail: d }) => {
        const text =
          tool === "extract_specs"
            ? (d.fields as Field[])
                .map((f) => fieldName(f, t))
                .join(t("、", ", "))
            : tool === "retrieve"
              ? String(d.strategy) +
                " · " +
                t(
                  "从 " + d.catalog + " 条中取前 " + d.shortlist + " 条",
                  "Top " + d.shortlist + " of " + d.catalog,
                )
              : tool.startsWith("check")
                ? t(
                    "本轮检查 " +
                      d.examined +
                      " 条，累计 " +
                      d.viable +
                      " 条符合。",
                    d.examined + " checked, " + d.viable + " viable so far.",
                  )
                : finding(row, t);
        return (
          <li key={tool}>
            <b>{labels[tool]}</b>
            <code>{tool}</code>
            <p>{text}</p>
          </li>
        );
      })}
    </ol>
  );
}

function Comparison({ row, c, t }: { row: Result; c?: Candidate; t: Pair }) {
  if (!c)
    return (
      <div className="empty">
        <CircleMinus />
        {finding(row, t)}
      </div>
    );
  const checks = [...c.checks];
  const extra: Field[] = [];
  if (row.status === "clarify")
    for (const key of row.reasons) {
      if (
        [
          "family",
          "diameter",
          "length",
          "pitch",
          "grade",
          "standard",
          "finish",
          "thread",
        ].includes(key) &&
        !checks.some((ch) => ch.field === key)
      )
        extra.push(key as Field);
    }
  for (const k of extra)
    checks.push({ field: k, requested: null, catalog: null, state: "missing" });
  const order = [
    "family",
    "diameter",
    "length",
    "pitch",
    "standard",
    "grade",
    "finish",
    "thread",
  ];
  checks.sort((a, b) => order.indexOf(a.field) - order.indexOf(b.field));
  const flag = (f: CheckType) =>
    f.state === "different"
      ? "diff"
      : f.state === "missing" ||
          (f.state === "extra" && row.reasons.includes(f.field))
        ? "gap"
        : f.state === "same"
          ? "same"
          : "extra";
  return (
    <div className="compare">
      <div className="compareLine labels">
        <span>{t("参数", "Field")}</span>
        <span>{t("询价要求", "Requested")}</span>
        <span>{t("目录规格", "Catalog")}</span>
        <span />
      </div>
      {checks.map((f) => {
        const state = flag(f);
        return (
          <div className={"compareLine " + state} key={f.field}>
            <span>{fieldName(f.field, t)}</span>
            <span>{formatField(f.field, f.requested, t)}</span>
            <span>{formatField(f.field, f.catalog, t)}</span>
            <span className="fieldIcon">
              {state === "same" ? (
                <Check size={16} />
              ) : state === "gap" ? (
                <CircleHelp size={15} />
              ) : state === "diff" ? (
                <X size={16} />
              ) : (
                <CircleMinus size={14} />
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function Inspector({
  row,
  t,
  onMove,
  position,
  count,
  onClose,
  setDialog,
  mobile,
  record,
}: {
  row: Result;
  t: Pair;
  onMove: (d: number) => void;
  position: number;
  count: number;
  onClose: () => void;
  setDialog: (s: DialogName) => void;
  mobile: boolean;
  record: RecordData;
}) {
  const [slot, setSlot] = useState(0);
  const [tab, setTab] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const c = row.candidates[slot];
  const decision = row.decision;
  const spec = c?.specs || row.specs;
  const source = row.request;
  const menu = useRef<HTMLDivElement>(null);
  const history = record.history.filter((h) => h.line === source.line);
  const held = decision === "held";
  useEffect(() => {
    if (!expanded) return;
    const close = (e: PointerEvent) => {
      if (!menu.current?.contains(e.target as Node)) setExpanded(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [expanded]);
  return (
    <section
      className={"panel inspector" + (mobile ? " mobileShow" : "")}
      aria-label={t("核对详情", "Line details")}
    >
      <header className="detailHead">
        <button
          className="icon mobileOnly"
          aria-label={t("返回明细", "Back to items")}
          onClick={onClose}
        >
          <ArrowLeft />
        </button>
        <span className="lineBadge mono">#{source.line}</span>
        <h2>{t("规格核对", "Specification review")}</h2>
        <div className="pager">
          <button
            disabled={position <= 0}
            className="icon"
            aria-label={t("上一行", "Previous line")}
            onClick={() => onMove(-1)}
          >
            <ChevronLeft />
          </button>
          <span className="mono">
            {position + 1} / {count}
          </span>
          <button
            className="icon"
            disabled={position === count - 1 || position < 0}
            aria-label={t("下一行", "Next line")}
            onClick={() => onMove(1)}
          >
            <ChevronRight />
          </button>
        </div>
      </header>
      <div className="inspectorBody">
        <div className="blueprint">
          <span className="figLabel">{t("候选示意", "Candidate sketch")}</span>
          {spec.family ? <Drawing s={spec} /> : <FileText size={48} />}
          <span className="figNote">{t("非等比例", "NTS")}</span>
        </div>
        <div className="skuBar">
          <div ref={menu} className="skuMenu">
            <button
              className="sku"
              aria-label={t("切换候选料号", "Choose candidate")}
              aria-expanded={expanded}
              disabled={row.candidates.length < 2}
              onClick={() => setExpanded(!expanded)}
            >
              <Layers3 size={17} />
              <span className="mono">
                {c?.product.sku || t("无候选", "No candidate")}
              </span>
              {row.candidates.length > 1 && <ChevronDown size={16} />}
            </button>
            {expanded && (
              <div className="pop">
                {row.candidates.map((cand, i) => (
                  <button
                    key={cand.product.sku}
                    onClick={() => {
                      setSlot(i);
                      setExpanded(false);
                    }}
                  >
                    <span>
                      <b className="mono">{cand.product.sku}</b>
                      <small>{cand.product.description}</small>
                    </span>
                    {slot === i && <Check size={17} />}
                  </button>
                ))}
              </div>
            )}
          </div>
          {c && (
            <button className="link cite" onClick={() => setTab(1)}>
              <FileSpreadsheet size={14} />
              {t(
                "目录第 " + c.product.row + " 行",
                "Catalog row " + c.product.row,
              )}
              <ArrowRight size={13} />
            </button>
          )}
        </div>
        <div className="detailTabs tabs">
          {[
            t("字段对比", "Compare"),
            t("原文依据", "Sources"),
            t("Agent 轨迹", "Agent trace"),
          ].map((name, i) => (
            <button
              key={i}
              className={tab === i ? "selected" : ""}
              aria-pressed={tab === i}
              onClick={() => setTab(i)}
            >
              {i === 2 && <GitPullRequestArrow size={15} />}
              {name}
            </button>
          ))}
        </div>
        {tab === 0 ? (
          <Comparison row={row} c={c} t={t} />
        ) : tab === 1 ? (
          <Evidence row={row} c={c} t={t} />
        ) : (
          <Trace row={row} t={t} />
        )}
        {tab === 0 && c && (
          <div
            className={
              "finding " + (slot && !c.compatible ? "conflict" : row.status)
            }
          >
            {row.status === "match" && !slot ? (
              <CircleCheck size={17} />
            ) : (
              <CircleHelp size={17} />
            )}
            <span>
              {slot && !c.compatible
                ? t(
                    "这条备选与询价要求不符，仅用于对照。",
                    "This alternative conflicts with the request. Use it for comparison only.",
                  )
                : finding(row, t)}
            </span>
          </div>
        )}
        {tab === 2 && history.length > 0 && (
          <div className="reviewLog">
            {history.map((h) => (
              <div key={h.version}>
                <b>
                  v{h.version} · {new Date(h.at).toLocaleString()}
                </b>
                <p>
                  {h.decision} {h.note}
                </p>
              </div>
            ))}
          </div>
        )}
        {decision !== "open" && (
          <div className="decisionNote">
            <NotebookPen size={15} />
            {held ? t("已搁置", "On hold") : t("已复核", "Reviewed")} {row.note}
          </div>
        )}
      </div>
      <footer className="detailFoot">
        <button className="button assistant" onClick={() => setDialog("chat")}>
          <Sparkles />
          {t("问 AI", "Ask AI")}
        </button>
        <button
          className={"button " + (decision === "open" ? "primary" : "")}
          onClick={() => setDialog("review")}
          disabled={slot > 0 && row.status === "match" && decision === "open"}
        >
          {decision !== "open" ? (
            <RotateCcw />
          ) : row.status === "match" ? (
            <CheckCheck />
          ) : (
            <PauseCircle />
          )}
          {decision !== "open"
            ? t("重新处理", "Reopen")
            : row.status === "match"
              ? t("确认匹配", "Accept match")
              : t("标记待确认", "Put on hold")}
        </button>
      </footer>
    </section>
  );
}
