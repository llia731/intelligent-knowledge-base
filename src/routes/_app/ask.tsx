import * as Dialog from "@radix-ui/react-dialog";
import "./ask-visual.css";
import { createFileRoute } from "@tanstack/react-router";
import { Copy, Plus, Star, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { askKnowledge, getChatModels } from "@/lib/kb/ask.functions";
import {
  askRagQuestion,
  getRagStatus,
} from "@/lib/kb/rag.functions";
import { toCitations, useKb } from "@/lib/kb/store";
import type { Citation } from "@/lib/kb/types";
import { uid } from "@/lib/utils";

export const Route = createFileRoute("/_app/ask")({ component: AskPage });

const SUGGEST = ["公司年假多少天", "如何申请报销", "试用期转正流程", "会议室怎么预定"];
const HISTORY_SAMPLE = [
  "如何申请报销",
  "年假政策说明",
  "IT 设备报修流程",
  "试用期转正需要准备什么",
];

function AskPage() {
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
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<"all" | "fav">("all");
  const [assistantId, setAssistantId] = useState("");
  const [modelId, setModelId] = useState("");
  const [chatModels, setChatModels] = useState<{ id: string; label: string }[]>([]);
  const [modelStatus, setModelStatus] = useState("正在获取内网模型…");
  const [openCite, setOpenCite] = useState<Citation | null>(null);
  const [showSample, setShowSample] = useState(true);
  const [copyStatus, setCopyStatus] = useState("");
  // rag-core 服务端证据问答（M11 接缝）：受权检索+证据拼装+网关生成都在服务端；
  // 浏览器不再提供上下文。未接通时回落原演示链并如实标注。
  const [ragReady, setRagReady] = useState(false);
  const [ragNote, setRagNote] = useState("");
  const citationOpener = useRef<HTMLElement | null>(null);
  const icon = (name: string) => (
    <span aria-hidden="true" className={`ask-icon ask-icon-${name}`} />
  );
  async function copyAnswer(text: string) {
    try {
      if (!navigator.clipboard?.writeText) throw Error("Clipboard unavailable");
      await navigator.clipboard.writeText(text);
      setCopyStatus("已复制当前回答");
    } catch {
      setCopyStatus("复制失败，请检查浏览器剪贴板权限。");
    }
  }

  useEffect(() => {
    let active = true;
    getChatModels()
      .then(({ models }) => {
        if (!active) return;
        setChatModels(models);
        setModelId((previous) =>
          models.some((model) => model.id === previous) ? previous : (models[0]?.id ?? ""),
        );
        setModelStatus(models.length ? "" : "当前没有已配置且被网关列出的生成模型");
      })
      .catch(() => {
        if (!active) return;
        setChatModels([]);
        setModelId("");
        setModelStatus("模型列表获取失败，请检查内网服务");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const status = await getRagStatus();
        if (!active) return;
        if (status.ok) {
          setRagReady(true);
          setRagNote(
            `服务端证据问答已接通（${status.strategies.join("/")}，修订 ${status.indexRevision ?? "未记录"}）：受权检索、证据拼装与生成均由服务端完成，浏览器不提供上下文。`,
          );
        } else {
          setRagNote(`服务端证据问答未接通：${status.reason}。当前问答为本地演示链（上下文由浏览器提供）。`);
        }
      } catch {
        if (active) setRagNote("服务端证据问答状态探测失败。当前问答为本地演示链。");
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const assistant = assistants.find((item) => item.id === assistantId) ?? null;
  const chat = chats.find((item) => item.id === activeChatId) ?? chats[0];
  const visible = chats.filter((item) => (filter === "fav" ? item.favorite : true));
  const userMessages = chat?.messages.filter((item) => item.role === "user") ?? [];

  async function send(text?: string) {
    const question = (text ?? draft).trim();
    // ragReady（服务端证据问答）不依赖本地聊天模型目录：生成由 rag-core 网关完成（M11 方案 A）。
    if (!question || busy || !chat || (!modelId && !ragReady)) return;
    setShowSample(false);
    setDraft("");
    setBusy(true);
    const started = performance.now();
    const collection =
      assistant && assistant.collection !== "全部知识库" ? assistant.collection : undefined;
    if (ragReady) {
      // 服务端证据问答闭环：rag-core 受权检索 → 证据拼装 → 网关生成（M5 契约单遍语义）。
      appendMessage(chat.id, { id: uid("m"), role: "user", content: question, citations: [] });
      const pendingId = uid("m");
      appendMessage(chat.id, {
        id: pendingId,
        role: "assistant",
        content: "正在检索知识库并组织证据作答…",
        citations: [],
        pending: true,
      });
      try {
        const result = await askRagQuestion({ data: { query: question, topK: 5 } });
        if (result.ok) {
          const evidenceCitations: Citation[] = result.evidence.map((item) => ({
            docId: `rag:${item.documentId}#${item.chunkId}`,
            title: item.headingPath ? item.headingPath.split("/").pop()! : item.documentId,
            excerpt: `证据 ${item.evidenceNo}：文档 ${item.documentId}（修订 ${result.indexRevision}）`,
            index: item.evidenceNo,
          }));
          patchMessage(chat.id, pendingId, {
            pending: false,
            content:
              result.answer ??
              `服务端受权检索未找到足够依据，已拒绝作答（${result.answerStatus}）；没有证据就不会编造答案。`,
            citations: evidenceCitations,
          });
        recordTrace({
          kind: "AI 问答",
            collection: collection ?? "全部知识库",
            query: question,
            hits: result.evidence.map((item) => ({ title: item.documentId, score: item.evidenceNo })),
            answer: result.answer ?? `拒绝作答（${result.answerStatus}）`,
            ms: Math.round(performance.now() - started),
          });
        } else if (result.code === "RAG_GENERATOR_BUSY") {
          // C-排队 UX（2026-12-02）：rag-core 设计为快速拒绝、不排队——前端如实呈现
          // "模型忙/稍后可重试"，不编造"前方 N 人"队列位（服务器并无队列深度数据）。
          patchMessage(chat.id, pendingId, {
            pending: false,
            content: `模型忙（请稍后重试）：${result.message}`,
          });
        } else {
          patchMessage(chat.id, pendingId, {
            pending: false,
            content: `服务端问答失败（${result.code}）：${result.message}`,
          });
        }
      } catch (error) {
        patchMessage(chat.id, pendingId, {
          pending: false,
          content: error instanceof Error ? error.message : "服务端问答失败",
        });
      } finally {
        setBusy(false);
      }
      return;
    }
    const found = hits(question, 5, collection);
    const citations = toCitations(found);
    appendMessage(chat.id, { id: uid("m"), role: "user", content: question, citations: [] });
    const pendingId = uid("m");
    appendMessage(chat.id, {
      id: pendingId,
      role: "assistant",
      content: "正在依据知识库作答…",
      citations,
      pending: true,
    });
    try {
      const result = await askKnowledge({
        data: {
          question,
          modelId,
          strict,
          style: assistant?.style,
          contexts: citations.map((item) => ({
            id: item.docId,
            title: item.title,
            excerpt: item.excerpt,
          })),
        },
      });
      patchMessage(chat.id, pendingId, {
        pending: false,
        content: result.ok ? result.text : result.error,
      });
      recordTrace({
        kind: "AI 问答",
        collection: collection ?? "全部知识库",
        query: question,
        hits: found.slice(0, 5).map((item) => ({ title: item.doc.title, score: item.score })),
        answer: result.ok ? result.text : result.error,
        ms: Math.round(performance.now() - started),
      });
    } catch (error) {
      patchMessage(chat.id, pendingId, {
        pending: false,
        content: error instanceof Error ? error.message : "问答失败",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ask-page">
      <h1 className="page-h">AI 问答</h1>
      <p className="page-sub">基于知识库内容的自然语言智能问答</p>
      <div className="ask-layout">
        <aside className="card ask-history">
          <div className="ask-new">
            <button
              type="button"
              className="btn w-full"
              onClick={() => {
                newChat();
                setShowSample(true);
              }}
            >
              <Plus size={14} />
              新对话
            </button>
          </div>
          <p className="mt-4 px-1 text-xs font-semibold text-[var(--m-sub)]">历史会话</p>
          <div className="mt-2 space-y-1">
            {HISTORY_SAMPLE.map((item) => (
              <button
                key={item}
                type="button"
                className="w-full rounded-lg px-2 py-1.5 text-left text-sm hover:bg-[var(--m-paper)]"
                onClick={() => {
                  setDraft(item);
                  setShowSample(true);
                }}
              >
                {item}
                <small className="ask-example-label">示例</small>
              </button>
            ))}
            {visible
              .filter((item) => item.title !== "新对话")
              .map((item) => (
                <div key={item.id} className="ask-chat-row">
                  <button
                    type="button"
                    className="ask-chat-select"
                    onClick={() => {
                      setActiveChat(item.id);
                      setShowSample(false);
                    }}
                  >
                    {item.title}
                  </button>
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={`收藏会话 ${item.title}`}
                    aria-pressed={item.favorite}
                    onClick={() => toggleFavorite(item.id)}
                  >
                    <Star
                      size={14}
                      className={item.favorite ? "fill-amber-400 text-amber-500" : ""}
                    />
                  </button>
                </div>
              ))}
          </div>
          <button
            type="button"
            className="mt-3 text-left text-xs text-[var(--m-blue)]"
            onClick={() => setFilter(filter === "fav" ? "all" : "fav")}
          >
            {filter === "fav" ? "查看全部会话" : "收藏会话"}
          </button>
          <div className="ask-static-favorites">
            <p>
              {icon("star")}入职指引合集 <small className="ask-example-label">示例</small>
            </p>
            <p>
              {icon("star")}财务报销百问百答 <small className="ask-example-label">示例</small>
            </p>
          </div>
          <label className="mt-4 block text-xs text-[var(--m-sub)]">
            AI 助手
            <select
              className="select mt-1"
              value={assistantId}
              onChange={(e) => setAssistantId(e.target.value)}
              aria-label="选择助手"
            >
              <option value="">不限定知识库</option>
              {assistants.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </aside>

        <section className="card ask-main">
          <div className="ask-header">
            <h2 className="flex items-center gap-2 text-base font-medium">
              <span className="ask-avatar">{icon("robot")}</span>AI 助手
            </h2>
            <label className="flex items-center gap-2 text-xs text-[var(--m-sub)]">
              模型
              <select
                aria-label="选择内网生成模型"
                className="select"
                style={{ width: 120 }}
                value={modelId}
                disabled={busy || chatModels.length === 0}
                onChange={(event) => setModelId(event.target.value)}
              >
                {chatModels.length === 0 ? <option value="">暂无可用模型</option> : null}
                {chatModels.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {modelStatus ? (
            <p role="status" className="note ask-model-notice">
              {modelStatus}。只显示服务端目录，不使用演示模型。
            </p>
          ) : null}
          {ragNote ? (
            <p role="status" className="note ask-model-notice">
              {ragNote}
            </p>
          ) : null}

          <div className="ask-messages">
            {showSample && userMessages.length === 0 ? (
              <div>
                <div className="ask-welcome">
                  <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-[var(--m-blue-soft)] text-[var(--m-blue)]">
                    {icon("sparkles")}
                  </span>
                  <p className="mt-3 text-xl font-semibold">我是你的 AI 知识助手</p>
                  <p className="text-sm text-[var(--m-sub)]">
                    基于企业知识库，为你提供可信、可溯源的问答服务。
                  </p>
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    {SUGGEST.map((item) => (
                      <button
                        key={item}
                        type="button"
                        className="chip"
                        onClick={() => void send(item)}
                      >
                        {item}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="ask-sample-question">
                  <span>公司年假多少天？</span>
                </div>
                <div className="ask-sample-answer">
                  <div className="ask-sample-answer-body">
                    <p>根据《员工手册》第 3.2 条规定，公司员工年假标准如下：</p>
                    <ul className="mt-1 list-disc pl-5">
                      <li>
                        入职满 1 年不满 10 年：每年 <b>5 天</b>
                      </li>
                      <li>
                        入职满 10 年不满 20 年：每年 <b>10 天</b>
                      </li>
                      <li>
                        入职满 20 年及以上：每年 <b>15 天</b>
                      </li>
                    </ul>
                    <p className="mt-2">
                      年假需在当年 12 月 31 日前休完，可累计至次年的上限为 2 天。如有疑问，可联系 HR
                      确认个人工龄折算。
                    </p>
                    <pre className="mt-3 overflow-auto rounded-lg bg-white p-3 text-xs text-[var(--m-sub)]">{`// 示例：查询剩余年假\nGET /api/leave/balance?type=annual`}</pre>
                  </div>
                  <p className="mt-3 text-xs">
                    可信度 <span className="tag green">{icon("shield")}高</span>
                    <span className="ask-example-feedback">
                      {[
                        ["like", "有用"],
                        ["dislike", "不满意"],
                        ["help", "帮助"],
                      ].map(([name, label]) => (
                        <button
                          key={name}
                          type="button"
                          disabled
                          aria-label={`示例${label}`}
                          title="原型示例，未提交反馈或调用帮助服务"
                        >
                          {icon(name)}
                        </button>
                      ))}
                    </span>{" "}
                    <span className="note ml-2">以上为原型示例排版，不是本次模型调用。</span>
                  </p>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    <button
                      type="button"
                      className="rounded-xl border border-[var(--m-line)] bg-white px-3 py-2 text-left text-sm"
                      onClick={() =>
                        setOpenCite({
                          docId: "sample",
                          title: "员工手册 2024.pdf",
                          excerpt: "第 3.2 条 年假标准",
                          index: 1,
                        })
                      }
                    >
                      <span className="ask-cite-top">
                        <span>{icon("file")}员工手册 2024.pdf</span>
                        <span className="note">P.12</span>
                      </span>
                      <span className="ask-cite-score">
                        <span>相似度（示例）</span>
                        <b>96%</b>
                      </span>
                    </button>
                    <button
                      type="button"
                      className="rounded-xl border border-[var(--m-line)] bg-white px-3 py-2 text-left text-sm"
                      onClick={() =>
                        setOpenCite({
                          docId: "sample2",
                          title: "HR 政策 FAQ.docx",
                          excerpt: "年假累计说明",
                          index: 2,
                        })
                      }
                    >
                      <span className="ask-cite-top">
                        <span>{icon("file")}HR 政策 FAQ.docx</span>
                        <span className="note">P.4</span>
                      </span>
                      <span className="ask-cite-score">
                        <span>相似度（示例）</span>
                        <b>88%</b>
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            ) : null}

            {chat?.messages
              .filter((item) => item.id !== "m_welcome")
              .map((message) => (
                <div key={message.id} className={message.role === "user" ? "flex justify-end" : ""}>
                  <div
                    className={
                      message.role === "user"
                        ? "max-w-[80%] rounded-2xl bg-[var(--m-blue)] px-3 py-2 text-sm text-white"
                        : "max-w-[92%] rounded-2xl bg-[var(--m-paper)] p-4 text-sm leading-7"
                    }
                  >
                    <p className="whitespace-pre-wrap">{message.content}</p>
                    {message.role === "assistant" && !message.pending ? (
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          className="icon-btn"
                          aria-label="有用"
                          onClick={() => feedback(chat.id, message.id, "up")}
                        >
                          <ThumbsUp size={14} />
                        </button>
                        <button
                          type="button"
                          className="icon-btn"
                          aria-label="不满意"
                          onClick={() => feedback(chat.id, message.id, "down")}
                        >
                          <ThumbsDown size={14} />
                        </button>
                        <button
                          type="button"
                          className="icon-btn"
                          aria-label="复制"
                          onClick={() => void copyAnswer(message.content)}
                        >
                          <Copy size={14} />
                        </button>
                        {message.citations.map((cite) => (
                          <button
                            key={cite.docId + cite.index}
                            type="button"
                            className="chip"
                            onClick={() => setOpenCite(cite)}
                          >
                            [{cite.index}] {cite.title}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </div>
              ))}
          </div>

          <form
            className="ask-composer"
            onSubmit={(event) => {
              event.preventDefault();
              void send();
            }}
          >
            <button
              type="button"
              className="ask-input-tool"
              disabled
              aria-label="附件"
              title="附件解析服务尚未接入"
            >
              {icon("attachment")}
            </button>
            <button
              type="button"
              className="ask-input-tool"
              disabled
              aria-label="语音输入"
              title="语音服务尚未接入"
            >
              {icon("microphone")}
            </button>
            <input
              aria-label="问答输入"
              className="field"
              placeholder={modelId || ragReady ? "输入问题，按 Enter 发送" : "暂无可用模型，无法发送"}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              disabled={!modelId && !ragReady}
            />
            <button
              className="btn"
              type="submit"
              disabled={busy || !draft.trim() || (!modelId && !ragReady)}
              aria-label={busy ? "作答中" : "发送"}
            >
              {icon("send")}
            </button>
          </form>
          {copyStatus ? (
            <p className="note ask-copy-status" role="status">
              {copyStatus}
            </p>
          ) : null}
        </section>
      </div>

      <Dialog.Root
        open={Boolean(openCite)}
        onOpenChange={(open) => {
          if (!open) setOpenCite(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="ask-cite-backdrop" />
          <Dialog.Content
            className="ask-cite-dialog"
            onOpenAutoFocus={() => {
              citationOpener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              citationOpener.current?.focus();
            }}
          >
            <Dialog.Title>{openCite?.title}</Dialog.Title>
            <Dialog.Description>{openCite?.excerpt}</Dialog.Description>
            <p className="note">
              {openCite?.docId.startsWith("sample")
                ? "原型示例引用，不是知识库切片。"
                : openCite?.docId.startsWith("rag:")
                  ? "rag-core 服务端受权检索给出的证据切片（evidence_listed 语义：列出示给模型的证据，非逐句归属）。"
                  : "来自当前召回的本地切片；不是服务端可信召回。"}
            </p>
            <Dialog.Close className="btn">关闭</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
