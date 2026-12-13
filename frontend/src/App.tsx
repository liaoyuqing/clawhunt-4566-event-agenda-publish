import { useEffect, useState } from "react";
import AdminPage from "./pages/AdminPage";
import EntryPage from "./pages/EntryPage";
import ExecPage from "./pages/ExecPage";
import MobileHome from "./pages/MobileHome";
import PartnerPage from "./pages/PartnerPage";
import PublicPage from "./pages/PublicPage";
import { api } from "./api";
import type { EventListItem } from "./types";

function IndexPage() {
  const [items, setItems] = useState<EventListItem[] | null>(null);
  useEffect(() => {
    api.get<{ items: EventListItem[] }>("/api/public/events").then((p) => setItems(p.items)).catch(() => setItems([]));
  }, []);
  if (!items) return <p className="hint">加载中…</p>;
  return (
    <main className="page">
      <header className="hero">
        <p className="eyebrow">EVT-04 · 议程发布与多端视图</p>
        <h1>线下活动议程</h1>
        <p className="meta sub">选择活动进入参与者公开页；工作人员请走执行表，主办方请进后台。</p>
      </header>
      <ul className="list">
        {items.map((ev) => (
          <li key={ev.id}>
            <div>
              <strong>{ev.name}</strong>
              <span className="hint">
                {ev.range_label ?? ev.start_date} · {ev.published_version ? ev.published_version.label : "未发布"}
              </span>
            </div>
            <div className="row-actions">
              <a className="link-btn" href={"/p/" + ev.id}>公开页</a>
              <a className="link-btn" href={"/m/" + ev.id}>手机首页</a>
              <a className="link-btn" href={"/entry/" + ev.id}>入口页</a>
            </div>
          </li>
        ))}
        {items.length === 0 && <li className="hint">还没有活动，先运行 scripts/seed_demo.py。</li>}
      </ul>
      <p className="btn-row">
        <a className="link-btn" href="/exec">现场执行表</a>
        <a className="link-btn" href="/admin">活动后台</a>
      </p>
    </main>
  );
}

function NoEvent({ kind }: { kind: string }) {
  return (
    <main className="page">
      <h1>{kind}页面缺少活动</h1>
      <p className="hint">请从首页选择活动，或使用带活动 ID 的链接，例如 /p/&lt;活动ID&gt;。</p>
      <a className="link-btn" href="/">回到首页</a>
    </main>
  );
}

export default function App() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const parts = path.split("/").filter(Boolean);

  if (path === "/admin") return <AdminPage />;
  if (path === "/exec") return <ExecPage eventId={new URLSearchParams(window.location.search).get("event") ?? ""} />;
  if (parts.length >= 2) {
    const [kind, id] = parts;
    if (kind === "p") return <PublicPage eventId={id} />;
    if (kind === "m") return <MobileHome eventId={id} />;
    if (kind === "entry") return <EntryPage eventId={id} />;
    if (kind === "exec") return <ExecPage eventId={id} />;
    if (kind === "partner") return <PartnerPage token={id} />;
    return <NoEvent kind={kind} />;
  }
  return <IndexPage />;
}
