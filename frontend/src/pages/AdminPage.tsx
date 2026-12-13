import { useCallback, useEffect, useState } from "react";
import { ApiError, api, hasToken, saveToken } from "../api";
import { ErrorBox, Loading, fmtStatus } from "../common";
import { EntryBody } from "./EntryPage";
import type { DraftState, EntryItem, EntryPage as EntryPageData, EventListItem, VersionMeta } from "../types";

interface Cooperation {
  id: string;
  name: string;
  level: string | null;
}

interface PartnerLinkItem {
  id: string;
  token: string;
  cooperation_id: string;
  cooperation_name?: string | null;
  audience: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  url: string;
}

function StaffLogin({ onDone }: { onDone: () => void }) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async () => {
    try {
      const body = await api.post<{ token: string }>("/api/auth/staff/login", { pin });
      saveToken("staff", body.token);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <main className="page page-login">
      <h1>活动后台</h1>
      <p className="hint">发布中心、入口与渠道登记需要管理口令。</p>
      <input
        className="input"
        type="password"
        placeholder="管理口令"
        value={pin}
        onChange={(e) => setPin(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && submit()}
      />
      {error && <ErrorBox message={error} />}
      <button className="primary-btn" onClick={submit}>
        登录后台
      </button>
    </main>
  );
}

async function download(path: string, filename: string) {
  const token = localStorage.getItem("evt04.staff") ?? "";
  const resp = await fetch(path, { headers: { "X-Staff-Token": token } });
  if (!resp.ok) throw new Error("导出失败：HTTP " + resp.status);
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function AdminPage() {
  const [ready, setReady] = useState(hasToken("staff"));
  const [events, setEvents] = useState<EventListItem[]>([]);
  const [eventId, setEventId] = useState<string>("");
  const [draft, setDraft] = useState<DraftState | null>(null);
  const [entries, setEntries] = useState<EntryItem[]>([]);
  const [cooperations, setCooperations] = useState<Cooperation[]>([]);
  const [links, setLinks] = useState<PartnerLinkItem[]>([]);
  const [versions, setVersions] = useState<Array<VersionMeta & { id: string; current: boolean; session_count: number }>>([]);
  const [preview, setPreview] = useState<EntryPageData | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ready) return;
    api
      .get<{ items: EventListItem[] }>("/api/public/events")
      .then((payload) => {
        setEvents(payload.items);
        if (payload.items.length && !eventId) setEventId(payload.items[0].id);
      })
      .catch((err: Error) => setError(err.message));
  }, [ready, eventId]);

  const refresh = useCallback(async () => {
    if (!eventId || !ready) return;
    try {
      const [d, e, c, l, v] = await Promise.all([
        api.get<DraftState>("/api/admin/events/" + eventId + "/draft", "staff"),
        api.get<{ entries: EntryItem[] }>("/api/admin/events/" + eventId + "/entries", "staff"),
        api.get<{ items: Cooperation[] }>("/api/admin/events/" + eventId + "/cooperations", "staff"),
        api.get<{ items: PartnerLinkItem[] }>("/api/admin/events/" + eventId + "/partner-links", "staff"),
        api.get<{ items: Array<VersionMeta & { id: string; current: boolean; session_count: number }> }>(
          "/api/admin/events/" + eventId + "/versions",
          "staff",
        ),
      ]);
      setDraft(d);
      setEntries(e.entries);
      setCooperations(c.items);
      setLinks(l.items);
      setVersions(v.items);
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        localStorage.removeItem("evt04.staff");
        setReady(false);
        return;
      }
      setError((err as Error).message);
    }
  }, [eventId, ready]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const validate = async () => {
    try {
      const body = await api.post<{ ok: boolean; conflicts: DraftState["conflicts"]; error?: string }>(
        "/api/admin/events/" + eventId + "/agenda/validate",
        undefined,
        "staff",
      );
      setDraft((prev) => (prev ? { ...prev, conflicts: body.conflicts } : prev));
      setMessage(body.ok ? "校验通过，可以发布。" : "发现 " + body.conflicts.length + " 处冲突，发布将被拒绝。");
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const publish = async () => {
    if (!window.confirm("确认发布当前草稿？发布会生成新版本，并立刻替换各端展示内容。")) return;
    setMessage(null);
    try {
      const body = await api.post<{ ok: boolean; version: VersionMeta; session_count: number }>(
        "/api/admin/events/" + eventId + "/agenda/publish",
        { actor: "活动负责人" },
        "staff",
      );
      setMessage("已发布 " + body.version.label + "（" + body.session_count + " 个环节）。");
      await refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const payload = err.body as { conflicts?: DraftState["conflicts"] };
        setDraft((prev) => (prev ? { ...prev, conflicts: payload.conflicts ?? [] } : prev));
        setMessage("发布被拒绝：" + err.message);
      } else {
        setError((err as Error).message);
      }
    }
  };

  const replaceEntry = async (entry: EntryItem) => {
    const label = window.prompt("新的群名称", entry.label + "（新群）");
    if (!label) return;
    const assetId = window.prompt("新的二维码素材 ID", entry.qr.asset_id ?? "qr-group-new");
    if (!assetId) return;
    try {
      await api.post("/api/admin/entries/" + entry.id + "/replace", {
        label,
        qr_asset_id: assetId,
        qr_asset_version: String(Number(entry.qr.version ?? "1") + 1),
        open_method: "qr_code",
        actor: "运营",
      }, "staff");
      setMessage("入口已替换：" + label);
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const disableEntry = async (entry: EntryItem) => {
    if (!window.confirm("停用后该入口立即从公开页消失，确定？")) return;
    try {
      await api.post("/api/admin/entries/" + entry.id + "/disable", undefined, "staff");
      setMessage("已停用：" + entry.label);
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const previewEntry = async (entry: EntryItem | null) => {
    try {
      const query = entry ? "?entry_id=" + entry.id : "";
      const data = await api.get<EntryPageData>("/api/admin/events/" + eventId + "/entry-preview" + query, "staff");
      setPreview(data);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const createLink = async (cooperationId: string) => {
    try {
      const body = await api.post<{ token: string }>("/api/admin/events/" + eventId + "/partner-links", {
        cooperation_id: cooperationId,
        ttl_hours: 72,
      }, "staff");
      setMessage("已签发定向链接：/partner/" + body.token);
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const revokeLink = async (link: PartnerLinkItem) => {
    if (!window.confirm("撤回后该链接立即失效，确定？")) return;
    await api.post("/api/admin/partner-links/" + link.id + "/revoke", undefined, "staff");
    setMessage("已撤回链接");
    await refresh();
  };

  if (!ready) return <StaffLogin onDone={() => setReady(true)} />;
  if (error) return <ErrorBox message={error} />;
  if (!draft) return <Loading />;

  return (
    <main className="page page-admin">
      <header className="hero">
        <p className="eyebrow">活动后台 · 发布中心</p>
        <h1>{draft.event.name}</h1>
        <label className="field">
          切换活动
          <select value={eventId} onChange={(e) => setEventId(e.target.value)}>
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.name}（{ev.code}）
              </option>
            ))}
          </select>
        </label>
      </header>

      {message && <p className="notice">{message}</p>}

      <section className="panel">
        <div className="panel-head">
          <h2>发布版本</h2>
          <span className={draft.dirty ? "badge badge-warn" : "badge"}>
            {draft.dirty ? "有未发布改动" : "草稿与线上一致"}
          </span>
        </div>
        <p className="hint">
          当前线上：
          {draft.published_version
            ? draft.published_version.label + "（" + draft.published_version.published_at_local + "）"
            : "尚未发布"}
        </p>
        <ol className="changes">
          {draft.changes.map((c) => (
            <li key={c.session_id + c.kind}>
              <span className={"tag " + c.kind}>{c.kind === "added" ? "新增" : c.kind === "removed" ? "删除" : "调整"}</span>
              {c.title}
              {c.details && <em>{c.details.join("；")}</em>}
            </li>
          ))}
          {draft.changes.length === 0 && <li className="hint">没有草稿改动。</li>}
        </ol>
        <div className="btn-row">
          <button className="secondary-btn" onClick={validate}>
            校验议程
          </button>
          <button className="primary-btn" onClick={publish}>
            发布新版本
          </button>
          <button
            className="link-btn"
            onClick={() => download("/api/admin/events/" + eventId + "/export?format=xlsx", "agenda-v" + (draft.published_version?.no ?? 0) + ".xlsx")}
          >
            导出 xlsx（当前版本）
          </button>
          <button
            className="link-btn"
            onClick={() => download("/api/admin/events/" + eventId + "/export?format=pdf", "agenda-v" + (draft.published_version?.no ?? 0) + ".pdf")}
          >
            导出 PDF（当前版本）
          </button>
        </div>
        {draft.conflicts.length > 0 && (
          <div className="conflicts">
            <h3>冲突清单（{draft.conflicts.length}）</h3>
            <ul>
              {draft.conflicts.map((c, idx) => (
                <li key={idx}>
                  <strong>{c.severity === "error" ? "必须修复" : "提醒"}</strong>
                  {c.message}
                  <em>{c.window.date_label} {c.window.start}–{c.window.end}</em>
                </li>
              ))}
            </ul>
          </div>
        )}
        {draft.validator_error && <p className="error">校验服务不可用：{draft.validator_error}</p>}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>版本历史</h2>
          <span className="hint">{versions.length} 个版本</span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>版本</th>
              <th>发布时间</th>
              <th>环节数</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.id}>
                <td>{v.label}</td>
                <td>{v.published_at_local}</td>
                <td>{v.session_count}</td>
                <td>{v.current ? "线上" : "历史"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>参与入口</h2>
          <span className="hint">过期 / 停用自动从公开页隐藏</span>
        </div>
        <ul className="list">
          {entries.map((entry) => (
            <li key={entry.id}>
              <div>
                <strong>{entry.label}</strong>
                <span className="hint">
                  {entry.active ? "在期" : entry.enabled ? "已过期" : "已停用"} · 素材 {entry.qr.asset_id} v{entry.qr.version}
                  {entry.expired_at ? " · 截至 " + entry.expired_at : ""}
                </span>
              </div>
              <div className="row-actions">
                <button className="link-btn" onClick={() => void previewEntry(entry)}>
                  预览
                </button>
                <button className="link-btn" onClick={() => void replaceEntry(entry)}>
                  替换
                </button>
                {entry.enabled && (
                  <button className="link-btn danger" onClick={() => void disableEntry(entry)}>
                    停用
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
        <button className="secondary-btn" onClick={() => void previewEntry(null)}>
          预览手机入口页
        </button>
      </section>

      {preview && (
        <section className="panel preview-panel">
          <div className="panel-head">
            <h2>手机预览（375 宽）</h2>
            <button className="link-btn" onClick={() => setPreview(null)}>
              关闭
            </button>
          </div>
          <div className="phone-frame">
            <div className="phone-page">
              <EntryBody data={preview} />
            </div>
          </div>
        </section>
      )}

      <section className="panel">
        <div className="panel-head">
          <h2>合作方定向链接</h2>
          <span className="hint">先校验链接再返回内容</span>
        </div>
        <div className="btn-row">
          {cooperations.map((c) => (
            <button key={c.id} className="secondary-btn" onClick={() => void createLink(c.id)}>
              为 {c.name} 签发链接
            </button>
          ))}
        </div>
        <ul className="list">
          {links.map((l) => (
            <li key={l.id}>
              <div>
                <strong>{l.audience ?? l.cooperation_name ?? l.cooperation_id}</strong>
                <span className="hint">
                  {l.revoked_at ? "已撤回" : "有效至 " + (l.expires_at ?? "—")} · {l.url}
                </span>
              </div>
              <div className="row-actions">
                <a className="link-btn" href={l.url} target="_blank" rel="noreferrer">
                  打开
                </a>
                {!l.revoked_at && (
                  <button className="link-btn danger" onClick={() => void revokeLink(l)}>
                    撤回
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>草稿环节</h2>
          <span className="hint">共 {draft.draft_sessions.length} 条</span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>日期</th>
              <th>时间</th>
              <th>场区</th>
              <th>环节</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            {draft.draft_sessions.map((s) => (
              <tr key={s.id}>
                <td>{s.date_label}</td>
                <td>{new Date(s.start_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}</td>
                <td>{s.area.name}</td>
                <td>{s.title}</td>
                <td>{fmtStatus(s.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <footer className="foot">后台操作均写入审计日志；发布是唯一对外生效的动作。</footer>
    </main>
  );
}
