import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  ChevronDown,
  CircleAlert,
  ClipboardList,
  Download,
  FileSpreadsheet,
  FileText,
  History as HistoryIcon,
  Languages,
  LoaderCircle,
  Mail,
  Plus,
  ShieldCheck,
  X,
} from "lucide-react";
import "@fontsource-variable/space-grotesk";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./style.css";
import { Mark } from "./Parts";
import { Inspector, Queue } from "./Workbench";
import {
  Ask,
  Catalog,
  Draft,
  Export,
  History,
  Info,
  Modal,
  ReviewDialog,
} from "./Dialogs";
import Import from "./Import";
import { request } from "./api";
import type {
  Batch,
  DialogName,
  Health,
  Locale,
  Page,
  Pair,
  RecordData,
  Status,
} from "./types";

function App() {
  const [locale, setLocale] = useState<Locale>(
    localStorage.getItem("tl-language") === "en" ? "en" : "zh",
  );
  const t: Pair = (zh, en) => (locale === "zh" ? zh : en);
  const [health, setHealth] = useState<Health>();
  const [record, setRecord] = useState<RecordData>();
  const [demo, setDemo] = useState<Batch>();
  const [dialog, setDialog] = useState<DialogName>(null);
  const [loading, setLoading] = useState(true);
  const [locked, setLocked] = useState(false);
  const [error, setError] = useState("");
  const [index, setIndex] = useState(0);
  const [mobile, setMobile] = useState(false);
  const [filter, changeFilter] = useState<Status | "all">("all");
  const [search, changeSearch] = useState("");
  const [activeId, setActiveId] = useState("");
  async function select(id: string) {
    setError("");
    try {
      const next = await request<RecordData>("/batches/" + id);
      setRecord(next);
      changeFilter("all");
      changeSearch("");
      setIndex(0);
      setMobile(false);
      setDialog(null);
      localStorage.setItem("tl-current", id);
    } catch (e) {
      setError((e as Error).message);
      setDialog(null);
    }
  }
  async function seed(data: Batch) {
    setLoading(true);
    try {
      const { id } = await request<{ id: string }>(
        "/batches",
        data,
        "POST",
        "threadline-demo-1",
      );
      localStorage.setItem("tl-seeded", "yes");
      localStorage.setItem("tl-demo", id);
      setActiveId(id);
      await select(id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  async function init(allowExample = true) {
    setLoading(true);
    setError("");
    try {
      const [status, example, page] = await Promise.all([
        request<Health>("/health"),
        request<Batch>("/examples/fasteners"),
        request<Page>("/batches"),
      ]);
      setHealth(status);
      setDemo(example);
      setActiveId(localStorage.getItem("tl-demo") || "");
      const current = localStorage.getItem("tl-current");
      if (page.total) {
        const selected = page.items.find((p) => p.id === current);
        await select(selected?.id || page.items[0].id);
      } else if (allowExample && !localStorage.getItem("tl-seeded"))
        await seed(example);
      else {
        setRecord(undefined);
        setDialog(null);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void init();
  }, []);
  useEffect(() => {
    document.title = "Threadline · " + t("询价核对", "RFQ review");
    document.documentElement.lang = locale === "zh" ? "zh-CN" : "en";
    localStorage.setItem("tl-language", locale);
  }, [locale]);
  const shownFor = (f: Status | "all", term: string) =>
    record?.results.reduce<number[]>((out, r, i) => {
      if (f !== "all" && r.status !== f) return out;
      if (
        term.trim() &&
        ![
          r.request.description,
          r.request.line,
          ...r.candidates.map((c) => c.product.sku),
        ]
          .join(" ")
          .toLowerCase()
          .includes(term.trim().toLowerCase())
      )
        return out;
      out.push(i);
      return out;
    }, []) ?? [];
  const shown = shownFor(filter, search);
  const position = shown.indexOf(index);
  const row = record?.results[index];
  const setFilter = (f: Status | "all") => {
    changeFilter(f);
    const next = shownFor(f, search);
    if (!next.includes(index)) setIndex(next[0] ?? -1);
  };
  const setSearch = (term: string) => {
    changeSearch(term);
    const next = shownFor(filter, term);
    if (!next.includes(index)) setIndex(next[0] ?? -1);
  };
  const move = (d: number) => {
    const next = shown[position + d];
    if (next !== undefined) setIndex(next);
  };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        dialog ||
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey
      )
        return;
      if (e.key === "Escape") setMobile(false);
      if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        e.preventDefault();
        move(e.key === "ArrowDown" ? 1 : -1);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  useEffect(() => {
    document.body.classList.toggle("detailOpen", mobile);
  }, [mobile]);
  async function review(note: string) {
    if (!row || !record) return;
    const decision =
      row.decision !== "open"
        ? "open"
        : row.status === "match"
          ? "accepted"
          : "held";
    const sku = decision === "accepted" ? row.candidates[0].product.sku : null;
    setLocked(true);
    try {
      await request("/batches/" + record.id + "/reviews", {
        line: row.request.line,
        decision,
        note,
        sku,
        version: row.version,
      });
      setRecord(await request<RecordData>("/batches/" + record.id));
      setDialog(null);
    } finally {
      setLocked(false);
    }
  }
  const count = record?.results.filter((r) => r.question).length || 0;
  const titles = {
    new: t("新建核对", "New review"),
    catalog: t("产品目录", "Catalog"),
    history: t("历史记录", "History"),
    draft: t("英文追问草稿", "Buyer clarification draft"),
    export: t("导出核对结果", "Export results"),
    chat: t("询问这一行", "Ask about this line"),
    review: t("处理询价行", "Review this line"),
    model: t("本地运行信息", "Local processing"),
  };
  const body = () => {
    switch (dialog) {
      case "new":
        return (
          demo && <Import t={t} example={demo} done={select} lock={setLocked} />
        );
      case "catalog":
        return (
          record && <Catalog t={t} items={record.catalog} id={record.id} />
        );
      case "history":
        return (
          <History
            t={t}
            select={select}
            id={record?.id}
            remove={() => init(false)}
          />
        );
      case "draft":
        return record && <Draft draft={record.draft} t={t} />;
      case "export":
        return record && <Export t={t} record={record} lock={setLocked} />;
      case "chat":
        return (
          row &&
          record && (
            <Ask
              t={t}
              r={row}
              id={record.id}
              locale={locale}
              configured={!!health?.modelConfigured}
            />
          )
        );
      case "review":
        return row && <ReviewDialog t={t} r={row} apply={review} />;
      case "model":
        return health && <Info t={t} health={health} />;
      default:
        return null;
    }
  };
  return (
    <>
      <header className="siteHeader">
        <div className="bar wrap">
          <button
            className="brand"
            onClick={() => {
              setFilter("all");
              setSearch("");
              setMobile(false);
            }}
          >
            <Mark />
            Threadline
          </button>
          <nav>
            <button
              className="active"
              onClick={() => {
                changeFilter("all");
                changeSearch("");
                setIndex(0);
                setMobile(false);
              }}
            >
              <ClipboardList />
              {t("核对工作台", "Workbench")}
            </button>
            <button disabled={!record} onClick={() => setDialog("catalog")}>
              <BookOpen />
              {titles.catalog}
            </button>
            <button onClick={() => setDialog("history")}>
              <HistoryIcon />
              {titles.history}
            </button>
          </nav>
          <div className="tools">
            <button
              className="local"
              title={titles.model}
              onClick={() => setDialog("model")}
              disabled={!health}
            >
              <span className="led" />
              {t("本机运行", "Local")}
            </button>
            <button
              className="lang"
              aria-label={t("Switch to English", "切换到中文")}
              onClick={() => setLocale(locale === "zh" ? "en" : "zh")}
            >
              <Languages size={17} />
              {t("EN", "中文")}
            </button>
            <button
              className="button primary new"
              disabled={!demo}
              onClick={() => setDialog("new")}
            >
              <Plus />
              {titles.new}
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {error && (
          <div className="alert globalError" role="alert">
            <CircleAlert />
            {error}
            <button className="link" onClick={() => init()}>
              {t("重试", "Retry")}
            </button>
            <button className="icon" onClick={() => setError("")}>
              <X />
            </button>
          </div>
        )}
        {loading ? (
          <div className="loading center">
            <LoaderCircle className="spin" />
            {t("正在载入核对工作台…", "Preparing the workbench…")}
          </div>
        ) : record ? (
          <>
            <section className="batchHead">
              <div className="batchIdentity">
                <div className="batchTitle">
                  <button
                    title={titles.history}
                    onClick={() => setDialog("history")}
                  >
                    <h1>{record.title}</h1>
                    <ChevronDown size={18} />
                  </button>
                  {(activeId === record.id ||
                    (record.title === "RFQ-2419" &&
                      record.results[0].request.source === "rfq.csv" &&
                      record.catalog.length === 35)) && (
                    <span className="sample">{t("示例数据", "Example")}</span>
                  )}
                </div>
                <div className="subline">
                  <span>
                    <FileText />
                    {record.results[0].request.source}
                  </span>
                  <i />
                  <button onClick={() => setDialog("catalog")}>
                    <FileSpreadsheet />
                    {record.catalog[0].source}{" "}
                    <span>({record.catalog.length} SKU)</span>
                  </button>
                </div>
              </div>
              <div className="batchActions">
                <button
                  className="button"
                  disabled={!record.draft}
                  onClick={() => setDialog("draft")}
                >
                  <Mail />
                  {t("追问草稿", "Questions")}
                  <span className="amount">{count}</span>
                </button>
                <button
                  className="button dark"
                  onClick={() => setDialog("export")}
                >
                  <Download />
                  {t("导出结果", "Export")}
                </button>
              </div>
            </section>
            <div className="workspace">
              <Queue
                {...{
                  record,
                  index,
                  t,
                  filter,
                  setFilter,
                  search,
                  setSearch,
                  shown,
                }}
                onSelect={(i) => {
                  setIndex(i);
                  setMobile(true);
                }}
              />
              {row ? (
                <Inspector
                  key={record.id + ":" + index}
                  {...{ row, t, position, setDialog, mobile, record }}
                  onMove={move}
                  count={shown.length}
                  onClose={() => setMobile(false)}
                />
              ) : (
                <section className="panel inspector empty">
                  <BookOpen />
                  {t("选择一行查看详情", "Select an item")}
                </section>
              )}
            </div>
            <footer className="pageFoot">
              <button onClick={() => setDialog("model")}>
                <ShieldCheck size={15} />
                {t("数据仅保存在本机", "Data stays on this device")}
              </button>
              <span>
                {t("使用", "Use")} <kbd>↑</kbd> <kbd>↓</kbd>{" "}
                {t("切换询价行", "to move between items")}
              </span>
            </footer>
          </>
        ) : (
          <div className="empty center">
            <ClipboardList />
            <h2>{t("从一张询价单开始", "Start with an RFQ")}</h2>
            <button
              className="button primary"
              onClick={() => setDialog("new")}
              disabled={!demo}
            >
              {titles.new}
            </button>
            <button
              className="link"
              disabled={!demo}
              onClick={() => demo && seed(demo)}
            >
              {t("载入示例数据", "Load example")}
            </button>
          </div>
        )}
      </main>
      {dialog && (
        <Modal
          t={t}
          title={titles[dialog]}
          locked={locked}
          wide={dialog === "catalog" || dialog === "new"}
          close={() => setDialog(null)}
        >
          {body()}
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
