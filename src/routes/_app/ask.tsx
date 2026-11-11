import { createFileRoute } from "@tanstack/react-router";
import {
  Bot,
  FileText,
  ImagePlus,
  Mic,
  Plus,
  Send,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { PageTitle, Panel } from "@/components/app-shell";
import { askKnowledge } from "@/lib/kb/ask.functions";
import { collectionNames } from "@/lib/kb/collections";
import { toCitations, useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import type { Citation } from "@/lib/kb/types";
import { cn, uid } from "@/lib/utils";

export const Route = createFileRoute("/_app/ask")({
  component: ChatPage,
});

function ChatPage() {
  const chats = useKb((s) => s.chats);
  const activeChatId = useKb((s) => s.activeChatId);
  const setActiveChat = useKb((s) => s.setActiveChat);
  const newChat = useKb((s) => s.newChat);
  const toggleFavorite = useKb((s) => s.toggleFavorite);
  const appendMessage = useKb((s) => s.appendMessage);
  const patchMessage = useKb((s) => s.patchMessage);
  const feedback = useKb((s) => s.feedback);
  const hits = useKb((s) => s.hits);
  const strict = useKb((s) => s.settings.strict);
  const assistants = useKb((s) => s.assistants);
  const recordTrace = useKb((s) => s.recordTrace);
  const can = useCan();
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const [scope, setScope] = useState("全部知识库");
  const bottom = useRef<HTMLDivElement>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [openCite, setOpenCite] = useState<Citation | null>(null);
  const [filter, setFilter] = useState<"all" | "fav">("all");
  const [assistantId, setAssistantId] = useState("");
  const assistant = assistants.find((item) => item.id === assistantId) ?? null;

  const chat = chats.find((c) => c.id === activeChatId) ?? chats[0];
  const list = useMemo(
    () => (filter === "fav" ? chats.filter((c) => c.favorite) : chats),
    [chats, filter],
  );

  const names = collectionNames(docs, collections);
  const effectiveScope = assistant?.collection || scope;
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [chat?.messages.length, busy]);

  async function send(suggestion?: string) {
    const question = (suggestion ?? draft).trim();
    if (!question || busy || !chat) return;
    setDraft("");
    setBusy(true);
    const started = performance.now();
    const found = hits(question, 5, effectiveScope === "全部知识库" ? undefined : effectiveScope);
    const citations = toCitations(found);
    const userId = uid("m");
    const asstId = uid("m");
    appendMessage(chat.id, {
      id: userId,
      role: "user",
      content: question,
      citations: [],
    });
    appendMessage(chat.id, {
      id: asstId,
      role: "assistant",
      content: "正在依据知识库作答…",
      citations,
      pending: true,
    });
    try {
      const result = await askKnowledge({
        data: {
          question,
          strict,
          contexts: citations.map((c) => ({
            id: c.docId,
            title: c.title,
            excerpt: c.excerpt,
          })),
          style: assistant?.style,
        },
      });
      patchMessage(chat.id, asstId, {
        pending: false,
        content: result.ok
          ? result.text
          : `${result.error}。下面是已召回的原文切片，可先核对来源。`,
      });
      recordTrace({
        kind: "AI 问答",
        collection: effectiveScope,
        query: question,
        hits: found
          .slice(0, 3)
          .map((item) => ({ title: item.doc.title, score: Number(item.score.toFixed(2)) })),
        answer: result.ok ? result.text : result.error,
        ms: Math.round(performance.now() - started),
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : "问答失败";
      patchMessage(chat.id, asstId, {
        pending: false,
        content: `${message}。已保留召回切片，可先查看原文。`,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageTitle kicker="基于知识库内容的自然语言智能问答" title="AI 问答" />
      <div className="grid items-start gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
        <Panel className="overflow-hidden lg:min-h-[680px]">
          <div className="border-b border-line p-4">
            <button
              type="button"
              onClick={() => {
                newChat();
                setDraft("");
              }}
              className="flex min-h-10 w-full items-center justify-center gap-2 rounded-md bg-teal text-sm font-medium text-teal-fg"
            >
              <Plus className="size-4" />
              新对话
            </button>
          </div>
          <div className="p-3">
            <div className="mb-3 grid grid-cols-2 gap-1 text-xs">
              <button
                type="button"
                className={cn(
                  "min-h-9 rounded-md",
                  filter === "all" ? "bg-teal/10 font-medium text-teal" : "text-muted",
                )}
                onClick={() => setFilter("all")}
              >
                历史会话
              </button>
              <button
                type="button"
                className={cn(
                  "min-h-9 rounded-md",
                  filter === "fav" ? "bg-teal/10 font-medium text-teal" : "text-muted",
                )}
                onClick={() => setFilter("fav")}
              >
                收藏会话
              </button>
            </div>
            <ul className="flex max-h-72 flex-col gap-1 overflow-auto lg:max-h-[400px]">
              {list.length === 0 ? (
                <li className="px-2 py-6 text-xs text-muted">还没有收藏的会话。</li>
              ) : (
                list.map((item) => (
                  <li key={item.id} className="flex min-w-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setActiveChat(item.id)}
                      className={cn(
                        "min-h-10 min-w-0 flex-1 truncate rounded-md px-2 text-left text-xs",
                        item.id === chat?.id ? "bg-paper font-medium text-teal" : "hover:bg-paper",
                      )}
                    >
                      {item.title}
                    </button>
                    <button
                      type="button"
                      aria-label={item.favorite ? "取消收藏" : "收藏会话"}
                      onClick={() => toggleFavorite(item.id)}
                      className="grid size-8 shrink-0 place-items-center"
                    >
                      <Star
                        className={cn(
                          "size-3.5",
                          item.favorite ? "fill-amber-400 text-amber-500" : "text-muted",
                        )}
                      />
                    </button>
                  </li>
                ))
              )}
            </ul>
            <label className="mt-5 block border-t border-line pt-4 text-xs text-muted">
              问答助手
              <select
                value={assistantId}
                onChange={(event) => setAssistantId(event.target.value)}
                className="mt-2 min-h-9 w-full rounded-md border border-line bg-card px-2 text-xs text-ink"
              >
                <option value="">默认知识助手</option>
                {assistants.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="mt-4 block text-xs text-muted">
              知识库范围
              <select
                value={effectiveScope}
                disabled={!!assistant}
                onChange={(event) => setScope(event.target.value)}
                className="mt-2 min-h-9 w-full rounded-md border border-line bg-card px-2 text-xs text-ink disabled:bg-paper"
              >
                <option>全部知识库</option>
                {names.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>
            <p className="mt-3 text-xs leading-5 text-muted">
              {can("受限知识") ? "仅召回当前角色已授权的知识。" : "当前角色已隐藏受限知识。"}
            </p>
          </div>
        </Panel>
        <Panel className="flex min-w-0 flex-col overflow-hidden lg:h-[min(760px,calc(100vh-160px))] lg:min-h-[600px]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
            <div className="flex items-center gap-2">
              <span className="grid size-8 place-items-center rounded-full bg-teal/10 text-teal">
                <Bot className="size-4" />
              </span>
              <h2 className="text-sm font-medium">{assistant?.name || "AI 助手"}</h2>
            </div>
            <div className="flex items-center gap-2 text-xs text-muted">
              <span>模型</span>
              <span
                className="rounded-md border border-line bg-paper px-3 py-1.5"
                title="当前调用服务端配置的模型，暂不支持切换"
              >
                默认服务
              </span>
            </div>
          </div>
          <div
            className="max-h-[70vh] min-h-80 flex-1 space-y-5 overflow-y-auto p-4 sm:p-6"
            aria-live="polite"
            aria-busy={busy}
          >
            <div className="mx-auto max-w-lg py-5 text-center">
              <span className="mx-auto grid size-12 place-items-center rounded-xl bg-teal/10 text-teal">
                <Sparkles className="size-6" />
              </span>
              <h3 className="mt-4 text-lg font-semibold">我是你的 AI 知识助手</h3>
              <p className="mt-2 text-xs leading-5 text-muted">
                基于企业知识库，为你提供可溯源的问答服务。
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {["公司年假多少天", "如何申请报销", "试用期转正流程", "会议室怎么预定"].map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={busy}
                    onClick={() => void send(q)}
                    className="min-h-8 rounded-full border border-line bg-paper px-3 text-xs disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
            {chat?.messages
              .filter(
                (message, index) =>
                  !(index === 0 && message.role === "assistant" && !message.citations.length),
              )
              .map((message) => (
                <article
                  key={message.id}
                  className={cn(
                    "max-w-3xl",
                    message.role === "user" ? "ml-auto flex flex-col items-end" : "",
                  )}
                >
                  <div className="mb-2 flex items-center gap-2 text-xs text-muted">
                    {message.role === "assistant" && <Bot className="size-4 text-teal" />}
                    {message.role === "user" ? "你" : "AI 助手"}
                  </div>
                  <div
                    className={cn(
                      "max-w-full rounded-lg px-4 py-3 text-sm leading-7",
                      message.role === "user" ? "bg-teal text-teal-fg" : "w-full bg-paper",
                    )}
                  >
                    <AnswerText text={message.content} />
                  </div>
                  {message.role === "assistant" && message.citations.length > 0 && (
                    <div className="mt-3 grid w-full gap-2 sm:grid-cols-2">
                      {message.citations.map((cite) => (
                        <button
                          key={`${message.id}-${cite.index}`}
                          type="button"
                          onClick={() => setOpenCite(cite)}
                          className="min-w-0 rounded-md border border-line bg-card p-3 text-left"
                        >
                          <span className="flex items-center gap-2 text-xs font-medium text-teal">
                            <FileText className="size-4 shrink-0" />
                            <span className="truncate">
                              【{cite.index}】{cite.title}
                            </span>
                          </span>
                          <span className="mt-2 line-clamp-2 text-xs leading-5 text-muted">
                            {cite.excerpt}
                          </span>
                          <span className="mt-2 block text-xs text-teal">查看原文切片 →</span>
                        </button>
                      ))}
                    </div>
                  )}
                  {message.role === "assistant" && !message.pending && (
                    <div className="mt-2 flex items-center gap-1">
                      <button
                        type="button"
                        aria-label="有用"
                        onClick={() => feedback(chat.id, message.id, "up")}
                        className={cn(
                          "grid size-9 place-items-center rounded-md",
                          message.feedback === "up" ? "bg-ok-bg text-ok" : "text-muted",
                        )}
                      >
                        <ThumbsUp className="size-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="不满意"
                        onClick={() => feedback(chat.id, message.id, "down")}
                        className={cn(
                          "grid size-9 place-items-center rounded-md",
                          message.feedback === "down" ? "bg-warn-bg text-copper" : "text-muted",
                        )}
                      >
                        <ThumbsDown className="size-3.5" />
                      </button>
                      {message.feedback === "down" && (
                        <span className="ml-1 text-xs text-copper">已交给审核</span>
                      )}
                    </div>
                  )}
                </article>
              ))}
            <div ref={bottom} />
          </div>
          <form
            className="border-t border-line p-4"
            onSubmit={(event) => {
              event.preventDefault();
              void send();
            }}
          >
            <div className="flex items-end gap-2">
              <span title="图片解析服务尚未接入" className="hidden sm:block">
                <button
                  type="button"
                  disabled
                  aria-label="图片输入尚未接入"
                  className="grid size-10 place-items-center rounded-md border border-line text-muted/40"
                >
                  <ImagePlus className="size-4" />
                </button>
              </span>
              <span title="语音转写服务尚未接入" className="hidden sm:block">
                <button
                  type="button"
                  disabled
                  aria-label="语音输入尚未接入"
                  className="grid size-10 place-items-center rounded-md border border-line text-muted/40"
                >
                  <Mic className="size-4" />
                </button>
              </span>
              <label className="sr-only" htmlFor="question">
                输入问题
              </label>
              <textarea
                id="question"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void send();
                  }
                }}
                rows={2}
                maxLength={2000}
                placeholder="输入问题，Enter 发送，Shift + Enter 换行"
                className="min-h-10 min-w-0 flex-1 resize-none rounded-md border border-line bg-paper px-3 py-2 text-sm outline-none focus:border-teal"
              />
              <button
                type="submit"
                disabled={busy || !draft.trim()}
                className="flex min-h-10 items-center justify-center gap-2 rounded-md bg-teal px-3 text-sm font-medium text-teal-fg disabled:opacity-50"
              >
                <Send className="size-4" />
                <span className="hidden sm:inline">{busy ? "作答中" : "发送"}</span>
                <span className="sr-only sm:hidden">发送</span>
              </button>
            </div>
            <p className="mt-2 text-center text-[11px] text-muted">
              AI 生成内容仅供参考，请结合原文核对。图片与语音输入暂未开放。
            </p>
          </form>
        </Panel>
      </div>
      {openCite && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="回答来源"
        >
          <Panel className="max-h-[85vh] w-full max-w-xl overflow-auto p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs text-teal">回答来源 【{openCite.index}】</p>
                <h2 className="mt-2 text-lg font-semibold">{openCite.title}</h2>
              </div>
              <button
                type="button"
                aria-label="关闭来源"
                onClick={() => setOpenCite(null)}
                className="grid size-8 shrink-0 place-items-center rounded border border-line"
              >
                <X className="size-4" />
              </button>
            </div>
            <p className="mt-4 whitespace-pre-wrap rounded-md bg-paper p-4 text-sm leading-7">
              {openCite.excerpt}
            </p>
            <p className="mt-3 text-xs text-muted">
              当前展示召回的文本切片；原文件页码与相似度评分未提供。
            </p>
            <button
              type="button"
              onClick={() => setOpenCite(null)}
              className="mt-4 min-h-9 rounded-md border border-line px-4 text-sm"
            >
              关闭
            </button>
          </Panel>
        </div>
      )}
    </div>
  );
}

/** Render a small safe subset of answer formatting without interpreting HTML. */
function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words">
      {text
        .split(/(```[\s\S]*?```)/g)
        .filter(Boolean)
        .map((part, i) =>
          part.startsWith("```") ? (
            <pre
              key={i}
              className="overflow-x-auto rounded-md border border-line bg-card p-3 font-mono text-xs leading-6 text-ink"
            >
              <code>{part.replace(/^```[^\n]*\n?/, "").replace(/```$/, "")}</code>
            </pre>
          ) : (
            <p key={i} className="whitespace-pre-wrap">
              {part
                .split(/(\*\*[^*]+\*\*)/g)
                .map((piece, j) =>
                  piece.startsWith("**") ? <strong key={j}>{piece.slice(2, -2)}</strong> : piece,
                )}
            </p>
          ),
        )}
    </div>
  );
}
