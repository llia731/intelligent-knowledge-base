import "./upload-visual.css";
import { createFileRoute, Link } from "@tanstack/react-router";
import { Pause, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { collectionNames } from "@/lib/kb/collections";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import {
  commitKnowledgeDoc,
  getRagStatus,
} from "@/lib/kb/rag.functions";
import type { Sensitivity } from "@/lib/kb/types";

export const Route = createFileRoute("/_app/upload")({ component: UploadPage });

const STEPS = ["读取文本", "敏感检测", "分块", "写入索引"];
const FORMATS = ["PDF", "Word", "Excel", "PPT", "TXT", "Markdown", "OFD", "图片", "音视频"];

type Task = {
  id: string;
  name: string;
  size: string;
  state: "解析中" | "已完成" | "排队中" | "待审核" | "失败";
  demo?: boolean;
};

const DEMO_TASKS: Task[] = [
  { id: "d1", name: "2025 年度产品规划.pdf", size: "24.8 MB", state: "解析中", demo: true },
  { id: "d2", name: "客户线索汇总.xlsx", size: "3.2 MB", state: "已完成", demo: true },
  { id: "d3", name: "产品发布会回放.mp4", size: "128 MB", state: "排队中", demo: true },
];

const TRACK = [
  { label: "排队中", n: 12, tone: "bg-slate-100 text-slate-600" },
  { label: "解析中", n: 5, tone: "bg-blue-50 text-blue-600" },
  { label: "分块中", n: 3, tone: "bg-amber-50 text-amber-600" },
  { label: "向量化中", n: 2, tone: "bg-violet-50 text-violet-600" },
  { label: "已完成", n: 146, tone: "bg-emerald-50 text-emerald-600" },
  { label: "失败", n: 2, tone: "bg-rose-50 text-rose-600" },
];

function UploadPage() {
  const addDocument = useKb((s) => s.addDocument);
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const recordTrace = useKb((s) => s.recordTrace);
  const canReview = useCan()("内容审核");
  const scopes = collectionNames(docs, collections);
  const [title, setTitle] = useState("");
  const [collection, setCollection] = useState(scopes[0] ?? "产品帮助中心");
  const [sensitivity, setSensitivity] = useState<Sensitivity>("internal");
  const [content, setContent] = useState("");
  const [phase, setPhase] = useState(-1);
  const [notice, setNotice] = useState("");
  const [pendingTitle, setPendingTitle] = useState("");
  const [tasks, setTasks] = useState<Task[]>(DEMO_TASKS);
  const [paused, setPaused] = useState(false);
  const [url, setUrl] = useState("https://example.com/article");
  const [rss, setRss] = useState("https://example.com/feed.xml");
  const [article, setArticle] = useState("");
  // 服务端 commit（M11 接缝）：rag-core 单写者（检索服务实例）接通后，本地入库完成可同推服务端索引。
  const [ragReady, setRagReady] = useState(false);
  const [commitToServer, setCommitToServer] = useState(false);
  const [serverNote, setServerNote] = useState("");
  const [serverCommitState, setServerCommitState] = useState<"idle" | "busy" | "done" | "failed">("idle");
  useEffect(() => {
    let alive = true;
    getRagStatus()
      .then((status) => {
        if (!alive) return;
        setRagReady(status.ok);
        if (status.ok) setServerNote(`服务端直提已接通（单写者），可勾选推送 rag-core 索引。`);
      })
      .catch(() => {
        /* 未登录/不可达：commit 开关不可用，本地演示流程不受影响 */
      });
    return () => {
      alive = false;
    };
  }, []);
  const pausedRef = useRef(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const timerRef = useRef<number | null>(null);
  const activeTaskRef = useRef<string | null>(null);
  const icon = (name: string) => (
    <span aria-hidden="true" className={`upload-icon upload-icon-${name}`} />
  );
  useEffect(
    () => () => {
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
    },
    [],
  );
  function cancelTask(id?: string) {
    if (!id || id === activeTaskRef.current) {
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
      timerRef.current = null;
      activeTaskRef.current = null;
      pausedRef.current = false;
      setPaused(false);
      setPhase(-1);
    }
    setTasks((list) =>
      id ? list.filter((item) => item.id !== id) : list.filter((item) => item.state === "已完成"),
    );
    setNotice("已取消页面内未完成任务，不会继续写入本地文档。");
  }
  function pausePipeline(next: boolean) {
    if (!activeTaskRef.current) {
      setNotice("当前只有原型示例任务，没有正在执行的本地任务可暂停。");
      return;
    }
    pausedRef.current = next;
    setPaused(next);
    setTasks((list) =>
      list.map((item) =>
        item.id === activeTaskRef.current ? { ...item, state: next ? "排队中" : "解析中" } : item,
      ),
    );
  }

  async function onFile(file: File) {
    if (activeTaskRef.current) {
      setNotice("请先完成或取消当前本地任务，再读取文件。");
      return;
    }
    if (!/\.(txt|md|markdown|csv)$/i.test(file.name)) {
      setNotice("该格式解析服务未接入，仅接受 TXT / Markdown / CSV 文本；未写入文档。");
      return;
    }
    if (file.size > 1024 * 1024) {
      setNotice("文本文件超过 1 MiB 本地演示读取限制，未读取或写入。");
      return;
    }
    try {
      const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      if (text.length > 20000) {
        setNotice("文本超过 20000 字本地演示限制，未读取；请拆分文件，不会静默截断。");
        return;
      }
      if (text.includes("\u0000")) {
        setNotice("该文件不是可识别的 UTF-8 文本，未写入文档。");
        return;
      }
      setContent(text);
      setTitle(file.name.replace(/\.[^.]+$/, ""));
      setNotice(
        "已读取文本，可在下方本地文本入库区核对后保存。未调用 PDF、Office 或远程解析服务。",
      );
      requestAnimationFrame(() =>
        document
          .querySelector(".upload-local-editor")
          ?.scrollIntoView({ block: "center", behavior: "auto" }),
      );
    } catch {
      setNotice("文件读取失败，未写入文档。请重试或粘贴文本。");
    }
  }

  function submitText() {
    if (
      activeTaskRef.current ||
      content.trim().length < 20 ||
      (phase >= 0 && phase < STEPS.length)
    ) {
      setNotice("请先提供至少 20 字正文，或上传 txt / md / csv。");
      return;
    }
    const name = title.trim() || "未命名文档";
    const taskId = `t-${Date.now()}`;
    setTasks((list) => [
      {
        id: taskId,
        name,
        size: `${Math.max(1, Math.round(new TextEncoder().encode(content).length / 1024))} KB`,
        state: "解析中",
      },
      ...list,
    ]);
    activeTaskRef.current = taskId;
    pausedRef.current = false;
    setPaused(false);
    const started = performance.now();
    setPhase(0);
    let step = 0;
    const timer = window.setInterval(() => {
      if (pausedRef.current) return;
      step += 1;
      if (step >= STEPS.length) {
        window.clearInterval(timer);
        timerRef.current = null;
        activeTaskRef.current = null;
        const result = addDocument({ title: name, collection, content, sensitivity });
        setPhase(-1);
        setTasks((list) =>
          list.map((item) =>
            item.id === taskId ? { ...item, state: result.review ? "待审核" : "已完成" } : item,
          ),
        );
        setNotice(
          result.review
            ? `《${result.doc.title}》已进入人工复核，通过前不会被问答引用。`
            : `《${result.doc.title}》已写入本地索引，共 ${result.doc.chunks.length} 个切片。`,
        );
        setPendingTitle(result.review ? result.doc.title : "");
        recordTrace({
          kind: "知识上传",
          collection,
          query: result.doc.title,
          hits: result.review ? [] : [{ title: result.doc.title, score: result.doc.chunks.length }],
          answer: result.review ? "待审核" : "已索引",
          ms: Math.round(performance.now() - started),
        });
        setTitle("");
        setContent("");
        if (ragReady && commitToServer) {
          // 服务端 commit 闭环（M11）：本地入库完成后可选推送 rag-core 单写者实例（mode=commit）。
          // 结果如实展示 committed_indexed（检索可见）或 committed_unindexed（不可见，不伪装）。
          setServerCommitState("busy");
          void commitKnowledgeDoc({
            data: { title: result.doc.title, text: content, mime: "text/plain", sensitivity },
          })
            .then((res) => {
              setServerNote(
                res.ok
                  ? `服务端 commit：job ${res.jobId}，状态 ${res.status}${res.indexRevision ? `，索引修订推进到 ${res.indexRevision}` : "（服务端未接索引腿，检索暂时不可见）"}。${res.notes.length ? `服务端注记：${res.notes.join("；")}` : ""}`
                : `服务端 commit 失败（${res.code}）：${res.message}`,
              );
              setServerCommitState(res.ok ? "done" : "failed");
            })
            .catch(() => {
              setServerCommitState("failed");
              setServerNote("服务端 commit 调用失败（未登录或网络异常）。");
            });
        }
      } else {
        setPhase(step);
      }
    }, 280);
    timerRef.current = timer;
  }

  return (
    <div className="upload-page">
      <h1 className="page-h">知识上传</h1>
      <p className="page-sub">支持多格式文档、批量上传与网络内容采集。</p>

      <div className="upload-layout">
        <section className="card upload-drop-card">
          <div
            className="drop"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault();
              if (event.dataTransfer.files.length > 1) {
                setNotice("当前仅支持单文件文本读取，批量上传未接入；没有读取任何文件。");
                return;
              }
              const file = event.dataTransfer.files?.[0];
              if (file) void onFile(file);
            }}
          >
            <span className="upload-hero grid size-12 place-items-center rounded-2xl bg-[var(--m-blue-soft)] text-[var(--m-blue)]">
              {icon("cloud")}
            </span>
            <p className="mt-3 text-base font-semibold">拖拽文件到此处上传</p>
            <p className="mt-1 text-sm text-[var(--m-sub)]">
              本地支持 TXT / Markdown / CSV 单文件；批量、文件夹及粘贴文件未接入
            </p>
            <div className="mt-4 flex gap-2">
              <button
                type="button"
                className="btn"
                disabled={phase >= 0}
                onClick={() => fileRef.current?.click()}
              >
                {icon("file-plus")}选择文件
              </button>
              <button type="button" className="btn ghost" disabled title="文件夹批量读取尚未接入">
                {icon("folder")}选择文件夹
              </button>
            </div>
            <input
              ref={fileRef}
              type="file"
              accept=".txt,.md,.markdown,.csv"
              className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void onFile(file);
              }}
            />
          </div>
          <p className="mt-4 text-xs text-[var(--m-faint)]">
            原型格式展示 · 本地仅 TXT / Markdown / CSV
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {FORMATS.map((item, i) => (
              <span key={item} className="chip">
                {i !== 5 ? icon(`format-${i}`) : null}
                {item}
              </span>
            ))}
          </div>
        </section>

        <section className="card upload-network">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            {icon("network")}网络内容采集
          </h2>
          <p className="note mt-1">采集服务未接入，按钮禁用，不会发起抓取。</p>
          <label className="mt-4 block text-sm font-medium">
            URL 抓取
            <div className="mt-2 flex gap-2">
              <input className="field" value={url} onChange={(e) => setUrl(e.target.value)} />
              <button type="button" className="btn" disabled title="采集服务尚未接入">
                抓取
              </button>
            </div>
          </label>
          <label className="mt-3 block text-sm font-medium">
            RSS 订阅
            <div className="mt-2 flex gap-2">
              <input className="field" value={rss} onChange={(e) => setRss(e.target.value)} />
              <button type="button" className="btn" disabled title="采集服务尚未接入">
                订阅
              </button>
            </div>
          </label>
          <label className="mt-3 block text-sm font-medium">
            公众号文章
            <div className="mt-2 flex gap-2">
              <input
                className="field"
                value={article}
                placeholder="粘贴公众号文章链接"
                onChange={(e) => setArticle(e.target.value)}
              />
              <button type="button" className="btn" disabled title="采集服务尚未接入">
                采集
              </button>
            </div>
          </label>
          <p className="mt-4 text-sm font-medium">第三方同步</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <button type="button" className="btn ghost" disabled title="同步服务尚未接入">
              {icon("yuque")}语雀
            </button>
            <button type="button" className="btn ghost" disabled title="同步服务尚未接入">
              {icon("feishu")}飞书
            </button>
          </div>
        </section>

        <section className="card upload-progress">
          <div className="upload-queue-header">
            <h2 className="text-base font-semibold">
              {icon("list")}批量上传进度{" "}
              <span className="text-xs font-normal text-[var(--m-sub)]">
                {tasks.length} 个页面内任务
              </span>
            </h2>
            <div className="flex gap-2">
              <button type="button" className="btn ghost" onClick={() => pausePipeline(!paused)}>
                {paused ? "全部继续" : "全部暂停"}
              </button>
              <button type="button" className="btn ghost" onClick={() => cancelTask()}>
                全部取消
              </button>
            </div>
          </div>
          <ul className="divide-y divide-[var(--m-line)]">
            {tasks.map((task) => (
              <li key={task.id} className="flex items-center gap-3 py-3">
                <span
                  className="grid size-9 place-items-center rounded-lg bg-[var(--m-paper)] text-[var(--m-blue)]"
                  style={{
                    color: task.name.endsWith(".xlsx")
                      ? "#009966"
                      : task.name.endsWith(".mp4")
                        ? "#e07100"
                        : "#1d6cff",
                    background: task.name.endsWith(".xlsx")
                      ? "#ecfdf5"
                      : task.name.endsWith(".mp4")
                        ? "#fffbeb"
                        : "#eff6ff",
                  }}
                >
                  {icon(
                    task.name.endsWith(".xlsx")
                      ? "task-sheet"
                      : task.name.endsWith(".mp4")
                        ? "task-video"
                        : "task-doc",
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="upload-task-title">
                    <p className="truncate text-sm font-medium" title={task.name}>
                      {task.name}
                      {task.demo ? <small className="upload-example-label">原型示例</small> : null}
                    </p>
                    <span className="text-xs text-[var(--m-sub)]">{task.size}</span>
                  </div>
                  <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#eef1f5]">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width:
                          task.state === "已完成" || task.state === "待审核"
                            ? "100%"
                            : task.demo
                              ? task.state === "解析中"
                                ? `${(438 / 608) * 100}%`
                                : `${(213 / 607) * 100}%`
                              : `${Math.max(0, phase) * 25}%`,
                        background:
                          task.state === "已完成"
                            ? "#009966"
                            : task.state === "排队中"
                              ? "#e07100"
                              : "#1d6cff",
                      }}
                    />
                  </div>
                </div>
                <span
                  className={
                    task.state === "已完成"
                      ? "tag green"
                      : task.state === "失败"
                        ? "tag red"
                        : task.state === "排队中" || task.state === "待审核"
                          ? "tag orange"
                          : "tag blue"
                  }
                >
                  {task.state}
                </span>
                <button
                  type="button"
                  className="icon-btn"
                  disabled={Boolean(task.demo) || task.id !== activeTaskRef.current}
                  aria-label={`${task.state === "已完成" ? "重试" : paused && task.id === activeTaskRef.current ? "继续" : "暂停"} ${task.name}`}
                  title={task.demo ? "原型示例，无远程解析任务" : "仅当前本地任务可暂停/继续"}
                  onClick={() => pausePipeline(!paused)}
                >
                  {task.state === "已完成"
                    ? icon("retry")
                    : paused && task.id === activeTaskRef.current
                      ? "继续"
                      : icon("pause")}
                </button>
                <button
                  type="button"
                  aria-label="移除"
                  className="icon-btn"
                  onClick={() => cancelTask(task.id)}
                >
                  <X size={14} />
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section className="card upload-track">
          <h2 className="text-base font-semibold">{icon("track")}处理状态追踪</h2>
          <p className="note mb-2">计数为原型示例，不是解析集群的实时队列。</p>
          <ul className="space-y-2">
            {TRACK.map((item, i) => (
              <li
                key={item.label}
                className="flex items-center justify-between rounded-xl bg-[var(--m-paper)] px-3 py-2"
              >
                <span className="flex items-center gap-2 text-sm">
                  <span className={`upload-track-icon upload-track-icon-${i}`}>
                    {i !== 2 ? (
                      icon(`status-${i}`)
                    ) : (
                      <img aria-hidden="true" alt="" src="/modao/upload/chunk.png" width="16" />
                    )}
                  </span>
                  {item.label}
                </span>
                <b>{item.n}</b>
              </li>
            ))}
          </ul>
        </section>

        <section className="card upload-multimodal">
          <h2 className="text-base font-semibold">{icon("multimodal")}多模态解析</h2>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {[
              ["音频转写", "语音转文本"],
              ["视频转写", "字幕与摘要"],
              ["图片 OCR", "文字识别"],
              ["图纸表格", "工程图解析"],
              ["扫描件 PDF", "OCR 后结构化"],
            ].map(([title, desc], i) => (
              <button
                key={title}
                type="button"
                className="rounded-xl bg-[var(--m-paper)] px-3 py-4 text-center"
                onClick={() => setNotice(`${title}未接入解析服务，当前仅支持文本入库。`)}
              >
                <span className={`upload-mode-icon upload-mode-${i}`}>{icon(`mode-${i}`)}</span>
                <p className="text-sm font-medium">{title}</p>
                <p className="text-xs text-[var(--m-sub)]">{desc}</p>
              </button>
            ))}
          </div>
        </section>
        <section className="card upload-local-editor">
          <h2>本地文本入库</h2>
          <p className="note">
            演示扩展：仅写浏览器本地文档。步骤与计时均为本地流程，不是远程解析或向量化；文本文件限制
            20000 字，支持 UTF-8 TXT / Markdown / CSV。
          </p>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="text-xs text-[var(--m-sub)]">
              入库标题
              <input
                className="field mt-1"
                disabled={phase >= 0}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="文档标题"
              />
            </label>
            <label className="text-xs text-[var(--m-sub)]">
              知识库
              <select
                className="select mt-1"
                disabled={phase >= 0}
                value={collection}
                onChange={(e) => setCollection(e.target.value)}
              >
                {scopes.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>
            <label className="text-xs text-[var(--m-sub)]">
              密级
              <select
                className="select mt-1"
                disabled={phase >= 0}
                value={sensitivity}
                onChange={(e) => setSensitivity(e.target.value as Sensitivity)}
              >
                <option value="public">公开</option>
                <option value="internal">内部</option>
                <option value="restricted">受限（需审核）</option>
              </select>
            </label>
          </div>
          <textarea
            className="area mt-3"
            rows={4}
            disabled={phase >= 0}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="粘贴正文。含身份证号、薪资明细、机密字样会进入复核。这是为实现入库闭环补充的字段。"
          />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button type="button" className="btn" disabled={phase >= 0} onClick={submitText}>
              {phase >= 0 ? STEPS[phase] : "开始入库"}
            </button>
            {ragReady ? (
              <label className="flex items-center gap-1 text-xs text-[var(--m-sub)]">
                <input
                  type="checkbox"
                  aria-label="同时提交服务端索引"
                  checked={commitToServer}
                  disabled={phase >= 0}
                  onChange={(e) => setCommitToServer(e.target.checked)}
                />
                同时推送 rag-core 索引（单写者）
              </label>
            ) : null}
            <button type="button" className="btn ghost" onClick={() => pausePipeline(!paused)}>
              <Pause size={14} />
              {paused ? "继续" : "暂停流水线"}
            </button>
            {pendingTitle && canReview ? (
              <Link to="/admin/review" className="text-sm text-[var(--m-blue)]">
                去审核《{pendingTitle}》
              </Link>
            ) : null}
          </div>
        </section>
      </div>
      {serverNote ? (
        <div className="upload-notice" role="status" data-server-commit={serverCommitState}>
          <span>{serverNote}</span>
          <button
            type="button"
            aria-label="关闭服务端提交提示"
            onClick={() => {
              setServerNote("");
              setServerCommitState("idle");
            }}
          >
            ×
          </button>
        </div>
      ) : null}
      {notice ? (
        <div className="upload-notice" role="status">
          <span>{notice}</span>
          <button type="button" aria-label="关闭上传提示" onClick={() => setNotice("")}>
            ×
          </button>
        </div>
      ) : null}
    </div>
  );
}
