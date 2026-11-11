import { createFileRoute } from "@tanstack/react-router";
import "./config-visual.css";
import { useEffect, useRef, useState } from "react";
import { NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import type { ResourceLink } from "@/lib/kb/types";

export const Route = createFileRoute("/_app/admin/config")({
  component: () => (
    <NeedPerm perm="知识库配置">
      <ConfigPage />
    </NeedPerm>
  ),
});

const SOURCES = [
  { name: "产品帮助中心", type: "在线文档", status: "同步中", at: "2026-09-15 09:10" },
  { name: "官方网站 FAQ", type: "网页抓取", status: "同步中", at: "2026-09-15 08:45" },
  { name: "工单知识库", type: "数据库", status: "待配置", at: "—" },
  { name: "Confluence 空间", type: "第三方 Wiki", status: "失败", at: "2026-09-14 22:00" },
];

function ConfigPage() {
  const settings = useKb((s) => s.settings);
  const saveSettings = useKb((s) => s.saveSettings);
  const connections = useKb((s) => s.connections);
  const saveConnections = useKb((s) => s.saveConnections);
  const addCollection = useKb((s) => s.addCollection);
  const [chunkSize, setChunkSize] = useState(settings.chunkSize);
  const [overlap, setOverlap] = useState(settings.overlap);
  const [strict, setStrict] = useState(settings.strict);
  const [links, setLinks] = useState<ResourceLink[]>(connections);
  const [notice, setNotice] = useState("");
  const [sourceName, setSourceName] = useState("");
  const nameRef = useRef<HTMLInputElement>(null);
  const collections = useKb((s) => s.collections);

  useEffect(() => {
    setChunkSize(settings.chunkSize);
    setOverlap(settings.overlap);
    setStrict(settings.strict);
  }, [settings]);
  useEffect(() => {
    setLinks(connections);
  }, [connections]);

  return (
    <div className="config-page">
      <h1 className="page-h">知识库配置</h1>
      <p className="page-sub">管理数据来源、索引策略与同步计划</p>
      <div className="config-top">
        <section className="card config-sources">
          <div className="config-heading">
            <h2>数据来源列表</h2>
            <button type="button" className="btn" onClick={() => nameRef.current?.focus()}>
              + 新增来源
            </button>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>来源名称</th>
                <th>类型</th>
                <th>状态</th>
                <th>上次同步</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {SOURCES.map((item, i) => (
                <tr key={item.name}>
                  <td>
                    <span className="config-source-name">
                      <i aria-hidden="true" className={`config-icon config-source-${i}`} />
                      {item.name}
                    </span>
                  </td>
                  <td>{item.type}</td>
                  <td>
                    <span
                      className={
                        item.status === "失败"
                          ? "tag red"
                          : item.status === "待配置"
                            ? "tag orange"
                            : "tag blue"
                      }
                    >
                      {item.status}
                    </span>
                  </td>
                  <td>{item.at}</td>
                  <td className="space-x-2 text-sm">
                    <button
                      type="button"
                      className="text-[var(--m-blue)]"
                      disabled
                      title="原型来源，尚未接入远端连接"
                    >
                      编辑
                    </button>
                    <button
                      type="button"
                      className="text-[var(--m-blue)]"
                      disabled
                      title="采集服务未接入"
                    >
                      立即同步
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note config-source-note">
            原型示例，未执行同步；本地新增名称在下方单独管理。
          </p>
        </section>
        <section className="card config-index">
          <div className="config-heading">
            <h2 className="text-sm font-semibold">索引设置</h2>
            <button
              type="button"
              className="config-configure"
              onClick={() => {
                saveSettings({ chunkSize, overlap, strict });
                setNotice("分块参数已保存，并重新切分了已索引文档。");
              }}
            >
              配置
            </button>
          </div>
          <label className="mt-2 block text-sm">
            分块策略
            <select
              className="select mt-1"
              value="按段落切分（推荐）"
              disabled
              title="仅实现本地按段落合并及长段切片"
            >
              <option>按段落切分（推荐）</option>
            </select>
          </label>
          <label className="mt-3 block text-sm config-range" htmlFor="config-chunk">
            最大块长度<output>{chunkSize}</output>
            <input
              className="mt-1 w-full"
              type="range"
              id="config-chunk"
              style={{
                backgroundImage: `linear-gradient(to right,#2f6bff ${((chunkSize - 160) / 360) * 100}%,#e5e7eb ${((chunkSize - 160) / 360) * 100}%)`,
              }}
              min={160}
              max={520}
              step={20}
              value={chunkSize}
              onChange={(e) => setChunkSize(Number(e.target.value))}
            />
          </label>
          <label className="mt-3 block text-sm config-range" htmlFor="config-overlap">
            重叠长度<output>{overlap}</output>
            <input
              className="mt-1 w-full"
              type="range"
              id="config-overlap"
              style={{
                backgroundImage: `linear-gradient(to right,#2f6bff ${(overlap / 120) * 100}%,#e5e7eb ${(overlap / 120) * 100}%)`,
              }}
              min={0}
              max={120}
              step={10}
              value={overlap}
              onChange={(e) => setOverlap(Number(e.target.value))}
            />
          </label>
          <label className="config-switch">
            <span>启用语义去重（未接入）</span>
            <input
              type="checkbox"
              disabled
              aria-label="启用语义去重（未接入）"
              checked={false}
              readOnly
            />
          </label>
          <label className="config-switch">
            <span>自动索引新文档（审核通过后）</span>
            <input
              type="checkbox"
              disabled
              checked
              readOnly
              aria-label="自动索引新文档（审核通过后）"
            />
          </label>
        </section>
      </div>
      <div className="config-bottom">
        <section className="card config-schedule">
          <h2 className="text-sm font-semibold">同步计划</h2>
          {[
            ["每日全量同步", "02:00 执行", "已启用"],
            ["实时增量同步", "Webhook 触发", "已启用"],
            ["每周深度重建索引", "周日 04:00", "已禁用"],
          ].map(([title, desc, state], i) => (
            <div
              key={title}
              className="mt-3 flex items-center justify-between rounded-xl bg-[var(--m-paper)] px-3 py-2"
            >
              <span className="config-schedule-bubble">
                <i aria-hidden="true" className={`config-icon config-schedule-${i}`} />
              </span>
              <span className="config-schedule-title">
                <span className="block text-sm font-medium">{title}</span>
                <span className="text-xs text-[var(--m-sub)]">{desc}</span>
              </span>
              <span className={state === "已禁用" ? "tag" : "tag green"}>{state}</span>
            </div>
          ))}
          <p className="note mt-2">计划时间为原型示例，没有调度器在跑。</p>
        </section>
        <section className="card config-models">
          <div className="config-heading">
            <h2>Embedding 模型</h2>
            <button type="button" disabled title="未接入嵌入服务" className="config-configure">
              配置
            </button>
          </div>
          {[
            ["BGE-large-zh-v1.5", "向量维度 1024，中文语义效果优秀"],
            ["text-embedding-3-small", "向量维度 1536，多语言通用"],
            ["M3E-base", "向量维度 768，轻量快速"],
          ].map(([name, desc], i) => (
            <label key={name} className={`config-model ${i === 0 ? "is-example" : ""}`}>
              <input type="radio" disabled checked={i === 0} readOnly name="example-model" />
              <span>
                {name}
                <small>{desc}</small>
              </span>
            </label>
          ))}
          <p className="note config-model-note">
            原型示例，尚未接通嵌入服务；选择态不代表正在使用该模型。
          </p>
        </section>
      </div>
      <section className="card config-local">
        <h2>本地演示配置（不是远端来源）</h2>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const value = sourceName.trim();
            if (!value) return;
            if (collections.includes(value)) {
              setNotice("本地名称已存在");
              return;
            }
            addCollection(value);
            setSourceName("");
            setNotice("已登记本地知识库名称，未发起同步");
          }}
        >
          <label>
            来源名称
            <input
              ref={nameRef}
              className="field"
              maxLength={120}
              value={sourceName}
              onChange={(e) => setSourceName(e.target.value)}
            />
          </label>
          <button type="submit" className="btn" disabled={!sourceName.trim()}>
            登记本地名称
          </button>
        </form>
        <ul aria-label="本地知识库名称">
          {collections.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
        <label>
          <input type="checkbox" checked={strict} onChange={(e) => setStrict(e.target.checked)} />
          严格引用（随索引参数保存；不代表服务端强制执行）
        </label>
        <h3>连接端点草稿</h3>
        {links.map((link) => (
          <label key={link.id}>
            {link.kind} · {link.label}
            <input
              className="field"
              value={link.endpoint}
              onChange={(event) =>
                setLinks((list) =>
                  list.map((item) =>
                    item.id === link.id ? { ...item, endpoint: event.target.value } : item,
                  ),
                )
              }
            />
          </label>
        ))}
        <button
          className="btn ghost"
          type="button"
          onClick={() => {
            saveConnections(links);
            setNotice("连接配置已记在本地，未发起连接；问答模型不读取这里");
          }}
        >
          保存本地端点
        </button>
      </section>
      {notice ? (
        <p role="status" className="note mt-3">
          {notice}
        </p>
      ) : null}
    </div>
  );
}
