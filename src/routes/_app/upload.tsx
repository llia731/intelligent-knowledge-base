import { createFileRoute, Link } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AudioLines,
  CircleCheck,
  Clock3,
  CloudUpload,
  FileText,
  FolderOpen,
  Globe2,
  Image,
  Layers,
  List,
  Pause,
  Play,
  RotateCcw,
  ScanText,
  Video,
  X,
} from "lucide-react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { collectionNames } from "@/lib/kb/collections";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import type { Sensitivity } from "@/lib/kb/types";
import { cn, uid } from "@/lib/utils";

export const Route = createFileRoute("/_app/upload")({ component: UploadPage });

type Stage = "queued" | "reading" | "scan" | "index" | "done" | "review" | "failed" | "cancelled";
type UploadTask = {
  id: string;
  title: string;
  file?: File;
  content?: string;
  size: number;
  collection: string;
  sensitivity: Sensitivity;
  stage: Stage;
  paused: boolean;
  error?: string;
  started: number;
};
const LABELS: Record<Stage, string> = {
  queued: "排队中",
  reading: "读取中",
  scan: "待敏感检测",
  index: "待分块索引",
  done: "已完成",
  review: "待审核",
  failed: "失败",
  cancelled: "已取消",
};
const PROGRESS: Record<Stage, number> = {
  queued: 0,
  reading: 20,
  scan: 40,
  index: 65,
  done: 100,
  review: 100,
  failed: 0,
  cancelled: 0,
};
const active = (task: UploadTask) => ["queued", "reading", "scan", "index"].includes(task.stage);
const field =
  "mt-1 min-h-10 w-full rounded-md border border-line bg-paper px-3 text-sm outline-none focus:border-teal";

function UploadPage() {
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const can = useCan();
  const scopes = collectionNames(docs, collections);
  const [collection, setCollection] = useState(scopes[0] ?? "默认知识库");
  const [sensitivity, setSensitivity] = useState<Sensitivity>("internal");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [notice, setNotice] = useState("");
  const [dragging, setDragging] = useState(false);
  const [tasks, setTasks] = useState<UploadTask[]>([]);
  const tasksRef = useRef<UploadTask[]>([]);
  const mounted = useRef(true);
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
  const [urls, setUrls] = useState({ url: "", rss: "", wechat: "" });
  const updateTasks = useCallback((fn: (old: UploadTask[]) => UploadTask[]) => {
    tasksRef.current = fn(tasksRef.current);
    if (mounted.current) setTasks(tasksRef.current);
  }, []);
  const patch = useCallback(
    (id: string, values: Partial<UploadTask>) => {
      updateTasks((old) => old.map((task) => (task.id === id ? { ...task, ...values } : task)));
    },
    [updateTasks],
  );

  useEffect(() => {
    mounted.current = true;
    folderInput.current?.setAttribute("webkitdirectory", "");
    const timer = window.setInterval(() => {
      const task = tasksRef.current.find((item) => active(item) && !item.paused);
      if (!task || task.stage === "reading") return;
      if (!useKb.getState().can("知识上传")) {
        patch(task.id, { stage: "failed", error: "当前角色已无知识上传权限" });
        return;
      }
      if (task.stage === "queued") {
        if (task.file && !/\.(txt|md|markdown|csv)$/i.test(task.file.name)) {
          patch(task.id, {
            stage: "failed",
            error: "该格式的解析服务尚未接通，请上传 TXT、Markdown 或 CSV。",
          });
          return;
        }
        if (task.size > 2 * 1024 * 1024) {
          patch(task.id, {
            stage: "failed",
            error: "本地处理仅支持 2 MB 以内的文本，请拆分后上传。",
          });
          return;
        }
        if (!task.file) {
          patch(task.id, { stage: "scan" });
          return;
        }
        patch(task.id, { stage: "reading" });
        void task.file
          .text()
          .then((text) => {
            if (
              !mounted.current ||
              tasksRef.current.find((item) => item.id === task.id)?.stage === "cancelled"
            )
              return;
            patch(task.id, { content: text, stage: "scan" });
          })
          .catch(() => {
            if (
              mounted.current &&
              tasksRef.current.find((item) => item.id === task.id)?.stage !== "cancelled"
            )
              patch(task.id, { stage: "failed", error: "文件读取失败，请重试。" });
          });
      } else if (task.stage === "scan") {
        if ((task.content?.trim().length ?? 0) < 20) {
          patch(task.id, { stage: "failed", error: "正文至少需要 20 个字符。" });
        } else if (task.content?.includes("\u0000")) {
          patch(task.id, {
            stage: "failed",
            error: "文件不是可读取的文本，请转换为 UTF-8 文本后上传。",
          });
        } else patch(task.id, { stage: "index" });
      } else if (task.stage === "index") {
        try {
          const result = useKb.getState().addDocument({
            title: task.title,
            content: task.content ?? "",
            collection: task.collection,
            sensitivity: task.sensitivity,
          });
          patch(task.id, { stage: result.review ? "review" : "done" });
          useKb.getState().recordTrace({
            kind: "知识上传",
            collection: task.collection,
            query: result.doc.title,
            hits: result.review
              ? []
              : [{ title: result.doc.title, score: result.doc.chunks.length }],
            answer: result.review ? "待审核" : "已索引",
            ms: Math.round(performance.now() - task.started),
          });
          setNotice(
            result.review
              ? `《${task.title}》已进入人工复核，通过前不会被问答引用。`
              : `《${task.title}》已索引，共 ${result.doc.chunks.length} 个切片，现在可以检索。`,
          );
        } catch (error) {
          patch(task.id, {
            stage: "failed",
            error: error instanceof Error ? error.message : "索引失败",
          });
        }
      }
    }, 250);
    return () => {
      mounted.current = false;
      window.clearInterval(timer);
    };
  }, [patch]);

  function addFiles(files: File[]) {
    const next = files.slice(0, 50).map((file): UploadTask => ({
      id: uid("upload"),
      title: file.name.replace(/\.[^.]+$/, ""),
      file,
      size: file.size,
      collection,
      sensitivity,
      stage: "queued",
      paused: false,
      started: performance.now(),
    }));
    updateTasks((old) => [...old, ...next]);
    setNotice(
      files.length > 50
        ? "本次已加入前 50 个文件，其余文件请分批添加。"
        : `已加入 ${next.length} 个文件，按当前知识库与密级处理。`,
    );
  }
  const allPaused = tasks.some(active) && tasks.filter(active).every((task) => task.paused);
  const pendingReview = tasks.some((task) => task.stage === "review");
  if (!can("知识上传")) return <NeedPerm perm="知识上传">{null}</NeedPerm>;

  return (
    <div>
      <PageTitle kicker="支持多格式文档、批量上传与网络内容采集。" title="知识上传" />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <div className="space-y-5">
          <Panel className="p-5">
            <div
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                addFiles(Array.from(event.dataTransfer.files));
              }}
              className={cn(
                "flex min-h-60 flex-col items-center justify-center rounded-lg border border-dashed p-6 text-center transition-colors",
                dragging ? "border-teal bg-blue-50" : "border-line",
              )}
            >
              <span className="mb-4 grid size-14 place-items-center rounded-xl bg-blue-50 text-teal">
                <CloudUpload className="size-7" />
              </span>
              <h2 className="text-base font-semibold">拖拽文件到此处上传</h2>
              <p className="mt-2 text-sm text-muted">支持单个或批量文本文件，也可在下方粘贴正文</p>
              <div className="mt-5 flex flex-wrap justify-center gap-3">
                <button
                  type="button"
                  onClick={() => fileInput.current?.click()}
                  className="inline-flex min-h-10 items-center gap-2 rounded-md bg-teal px-4 text-sm text-teal-fg"
                >
                  <FileText className="size-4" />
                  选择文件
                </button>
                <button
                  type="button"
                  onClick={() => folderInput.current?.click()}
                  className="inline-flex min-h-10 items-center gap-2 rounded-md border border-line bg-paper px-4 text-sm"
                >
                  <FolderOpen className="size-4" />
                  选择文件夹
                </button>
              </div>
              <input
                ref={fileInput}
                aria-label="选择上传文件"
                type="file"
                multiple
                className="sr-only"
                onChange={(event) => {
                  addFiles(Array.from(event.target.files ?? []));
                  event.target.value = "";
                }}
              />
              <input
                ref={folderInput}
                aria-label="选择上传文件夹"
                type="file"
                multiple
                className="sr-only"
                onChange={(event) => {
                  addFiles(Array.from(event.target.files ?? []));
                  event.target.value = "";
                }}
              />
            </div>
            <p className="mb-2 mt-4 text-xs text-muted">
              当前可处理：TXT、Markdown、CSV · 每文件最多 2 MB
            </p>
            <div className="flex flex-wrap gap-2">
              {["PDF", "Word", "Excel", "PPT", "TXT", "Markdown", "OFD", "图片", "音视频"].map(
                (format) => (
                  <span
                    key={format}
                    className={cn(
                      "rounded bg-paper px-2 py-1 text-xs",
                      ["TXT", "Markdown"].includes(format) ? "text-teal" : "text-muted",
                    )}
                    title={
                      ["TXT", "Markdown"].includes(format) ? "支持本地解析" : "解析服务尚未接通"
                    }
                  >
                    {format}
                  </span>
                ),
              )}
            </div>
            <p className="mt-2 text-xs text-muted">
              PDF、Office、OFD、图片及音视频解析服务尚未接通。
            </p>
            <div className="mt-5 grid gap-3 border-t border-line pt-4 sm:grid-cols-2">
              <label className="text-sm">
                知识库
                <select
                  value={collection}
                  onChange={(event) => setCollection(event.target.value)}
                  className={field}
                >
                  {scopes.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                密级
                <select
                  value={sensitivity}
                  onChange={(event) => setSensitivity(event.target.value as Sensitivity)}
                  className={field}
                >
                  <option value="public">公开</option>
                  <option value="internal">内部</option>
                  <option value="restricted">受限（需审核）</option>
                </select>
              </label>
            </div>
            <details className="mt-4 rounded-md border border-line p-3">
              <summary className="cursor-pointer text-sm font-medium text-teal">
                粘贴正文入库
              </summary>
              <label className="mt-3 block text-sm">
                标题
                <input
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  className={field}
                  placeholder="输入文档标题"
                />
              </label>
              <label className="mt-3 block text-sm">
                正文
                <textarea
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  rows={5}
                  className={`${field} py-2`}
                  placeholder="至少 20 字；敏感内容与受限密级将进入人工复核。"
                />
              </label>
              <button
                type="button"
                disabled={content.trim().length < 20}
                onClick={() => {
                  updateTasks((old) => [
                    ...old,
                    {
                      id: uid("upload"),
                      title: title.trim() || "未命名文档",
                      content,
                      size: new Blob([content]).size,
                      collection,
                      sensitivity,
                      stage: "queued",
                      paused: false,
                      started: performance.now(),
                    },
                  ]);
                  setTitle("");
                  setContent("");
                }}
                className="mt-3 min-h-10 rounded-md bg-teal px-4 text-sm text-teal-fg disabled:opacity-40"
              >
                提交并索引
              </button>
            </details>
          </Panel>
          <Panel>
            <div className="flex flex-wrap items-center gap-2 border-b border-line p-4">
              <List className="size-4 text-muted" />
              <h2 className="text-sm font-semibold">批量上传进度</h2>
              <span className="rounded bg-paper px-2 py-1 text-xs text-muted">
                {tasks.length} 个任务
              </span>
              <div className="ml-auto flex gap-2">
                <button
                  type="button"
                  disabled={!tasks.some(active)}
                  onClick={() =>
                    updateTasks((old) =>
                      old.map((task) => (active(task) ? { ...task, paused: !allPaused } : task)),
                    )
                  }
                  className="rounded-md border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  {allPaused ? "全部继续" : "全部暂停"}
                </button>
                <button
                  type="button"
                  disabled={!tasks.some(active)}
                  onClick={() =>
                    updateTasks((old) =>
                      old.map((task) => (active(task) ? { ...task, stage: "cancelled" } : task)),
                    )
                  }
                  className="rounded-md border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  全部取消
                </button>
              </div>
            </div>
            {tasks.length === 0 ? (
              <p className="p-8 text-center text-sm text-muted">
                尚无上传任务，选择文件或粘贴正文开始。
              </p>
            ) : (
              <ul className="divide-y divide-line">
                {tasks.map((task) => (
                  <li key={task.id} className="flex items-start gap-3 p-4">
                    <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-teal">
                      <FileText className="size-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap justify-between gap-2 text-sm">
                        <span className="truncate font-medium">{task.title}</span>
                        <span className="text-xs text-muted">
                          {Math.max(1, Math.ceil(task.size / 1024))} KB ·{" "}
                          {task.paused && active(task) ? "已暂停" : LABELS[task.stage]}
                        </span>
                      </div>
                      <div
                        role="progressbar"
                        aria-label={`${task.title}处理进度`}
                        aria-valuenow={PROGRESS[task.stage]}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        className="mt-2 h-1.5 overflow-hidden rounded-full bg-paper"
                      >
                        <div
                          className={cn(
                            "h-full rounded-full transition-all",
                            task.stage === "done"
                              ? "bg-emerald-500"
                              : task.stage === "review"
                                ? "bg-amber-500"
                                : "bg-teal",
                          )}
                          style={{ width: `${PROGRESS[task.stage]}%` }}
                        />
                      </div>
                      {task.error ? (
                        <p className="mt-2 text-xs text-red-600">{task.error}</p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 gap-1">
                      {active(task) ? (
                        <>
                          <button
                            type="button"
                            aria-label={`${task.paused ? "继续" : "暂停"}${task.title}`}
                            onClick={() => patch(task.id, { paused: !task.paused })}
                            className="grid size-8 place-items-center rounded hover:bg-paper"
                          >
                            {task.paused ? (
                              <Play className="size-3.5" />
                            ) : (
                              <Pause className="size-3.5" />
                            )}
                          </button>
                          <button
                            type="button"
                            aria-label={`取消${task.title}`}
                            onClick={() => patch(task.id, { stage: "cancelled" })}
                            className="grid size-8 place-items-center rounded hover:bg-paper"
                          >
                            <X className="size-3.5" />
                          </button>
                        </>
                      ) : ["failed", "cancelled"].includes(task.stage) ? (
                        <button
                          type="button"
                          aria-label={`重试${task.title}`}
                          onClick={() =>
                            patch(task.id, {
                              stage: "queued",
                              paused: false,
                              error: undefined,
                              started: performance.now(),
                            })
                          }
                          className="grid size-8 place-items-center rounded hover:bg-paper"
                        >
                          <RotateCcw className="size-3.5" />
                        </button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {notice ? (
              <p role="status" className="border-t border-line px-4 py-3 text-sm text-muted">
                {notice}
              </p>
            ) : null}
            {pendingReview && can("内容审核") ? (
              <Link to="/admin/review" className="inline-flex px-4 pb-4 text-sm text-teal">
                前往内容审核 →
              </Link>
            ) : null}
          </Panel>
          <Panel className="p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <ScanText className="size-4" />
              多模态解析
            </h2>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[
                [AudioLines, "音频转写"],
                [Video, "视频转写"],
                [Image, "图片 OCR"],
                [Layers, "图纸表格"],
                [ScanText, "扫描件 PDF"],
              ].map(([Icon, label]) => {
                const Glyph = Icon as typeof AudioLines;
                return (
                  <div
                    key={String(label)}
                    className="rounded-lg border border-line p-3 text-center"
                  >
                    <Glyph className="mx-auto mb-3 size-5 text-teal" />
                    <p className="text-xs">{String(label)}</p>
                    <p className="mt-1 text-[11px] text-muted">尚未接通</p>
                  </div>
                );
              })}
            </div>
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel className="p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Globe2 className="size-4" />
              网络内容采集
            </h2>
            <p className="mt-2 text-xs leading-5 text-muted">
              采集服务尚未接通，当前不会抓取或同步外部内容。
            </p>
            {(
              [
                {
                  key: "url",
                  label: "URL 抓取",
                  placeholder: "https://example.com/article",
                  action: "抓取",
                },
                {
                  key: "rss",
                  label: "RSS 订阅",
                  placeholder: "https://example.com/feed.xml",
                  action: "订阅",
                },
                {
                  key: "wechat",
                  label: "公众号文章",
                  placeholder: "粘贴公众号文章链接",
                  action: "采集",
                },
              ] as const
            ).map((item) => (
              <label key={item.key} className="mt-4 block text-xs">
                {item.label}
                <div className="mt-1 flex gap-2">
                  <input
                    type="url"
                    value={urls[item.key]}
                    onChange={(event) =>
                      setUrls((old) => ({ ...old, [item.key]: event.target.value }))
                    }
                    placeholder={item.placeholder}
                    className="min-h-9 min-w-0 flex-1 rounded-md border border-line bg-paper px-2 text-xs"
                  />
                  <button
                    type="button"
                    disabled
                    title="采集服务尚未接通"
                    className="rounded-md bg-teal px-3 text-xs text-white opacity-40"
                  >
                    {item.action}
                  </button>
                </div>
              </label>
            ))}
            <p className="mb-2 mt-4 text-xs">第三方同步</p>
            <div className="grid grid-cols-2 gap-2">
              {["语雀", "飞书"].map((name) => (
                <button
                  type="button"
                  key={name}
                  disabled
                  title="第三方同步尚未接通"
                  className="min-h-9 rounded-md border border-line bg-paper text-xs text-muted"
                >
                  {name} · 未接通
                </button>
              ))}
            </div>
          </Panel>
          <Panel className="p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Activity className="size-4" />
              处理状态追踪
            </h2>
            <div className="mt-4 space-y-2">
              {(["queued", "reading", "index", "review", "done", "failed"] as Stage[]).map(
                (stage) => (
                  <div
                    key={stage}
                    className="flex min-h-12 items-center gap-3 rounded-md bg-paper px-3 text-sm"
                  >
                    <span
                      className={cn(
                        "grid size-7 place-items-center rounded-full",
                        stage === "done"
                          ? "bg-emerald-50 text-emerald-600"
                          : stage === "failed"
                            ? "bg-red-50 text-red-500"
                            : "bg-blue-50 text-teal",
                      )}
                    >
                      {stage === "done" ? (
                        <CircleCheck className="size-4" />
                      ) : (
                        <Clock3 className="size-4" />
                      )}
                    </span>
                    {stage === "index" ? "待分块 / 索引" : LABELS[stage]}
                    <span className="ml-auto tabular-nums text-teal">
                      {
                        tasks.filter((task) =>
                          stage === "index"
                            ? ["scan", "index"].includes(task.stage)
                            : task.stage === stage,
                        ).length
                      }
                    </span>
                  </div>
                ),
              )}
            </div>
            <p className="mt-4 text-xs leading-5 text-muted">
              仅统计本页任务。文本在浏览器本地分块入库；向量化服务尚未接通。离开页面会停止未完成任务。
            </p>
          </Panel>
        </div>
      </div>
    </div>
  );
}
