import { useCallback, useEffect, useMemo, useState } from "react";
import { api, hasToken, saveToken } from "../api";
import { ErrorBox, Loading, VersionBadge, fmtStatus, kindLabel } from "../common";
import type { ExecAgenda } from "../types";

function Login({ onDone }: { onDone: () => void }) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async () => {
    try {
      const body = await api.post<{ token: string }>("/api/auth/exec/login", { pin });
      saveToken("exec", body.token);
      setError(null);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <main className="page page-login">
      <h1>现场执行表</h1>
      <p className="hint">该页面面向现场工作人员，需要现场口令。口令由活动负责人发放。</p>
      <input
        className="input"
        type="password"
        inputMode="numeric"
        placeholder="请输入现场口令"
        value={pin}
        onChange={(e) => setPin(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && submit()}
      />
      {error && <ErrorBox message={error} />}
      <button className="primary-btn" onClick={submit}>
        进入执行表
      </button>
    </main>
  );
}

export default function ExecPage({ eventId }: { eventId: string }) {
  const [ready, setReady] = useState(hasToken("exec"));
  const [data, setData] = useState<ExecAgenda | null>(null);
  const [date, setDate] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const focus = useMemo(() => new URLSearchParams(window.location.search).get("focus"), []);
  const requestedDate = useMemo(() => new URLSearchParams(window.location.search).get("date"), []);

  const load = useCallback(() => {
    if (!ready) return;
    const params = new URLSearchParams();
    const d = date ?? requestedDate;
    if (d) params.set("date", d);
    if (focus) params.set("focus", focus);
    api
      .get<ExecAgenda>("/api/exec/events/" + eventId + "/agenda?" + params.toString(), "exec")
      .then((payload) => {
        setData(payload);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [eventId, date, focus, requestedDate, ready]);

  useEffect(load, [load]);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setInterval(load, 60000);
    return () => window.clearInterval(timer);
  }, [load, ready]);

  useEffect(() => {
    if (!data || !focus) return;
    const el = document.getElementById("session-" + focus);
    el?.scrollIntoView({ block: "center" });
    el?.classList.add("focused");
  }, [data, focus]);

  if (!ready) return <Login onDone={() => setReady(true)} />;
  if (error) {
    return (
      <main className="page page-exec">
        <ErrorBox message={error} />
        <button
          className="secondary-btn"
          onClick={() => {
            localStorage.removeItem("evt04.exec");
            setReady(false);
          }}
        >
          重新输入口令
        </button>
      </main>
    );
  }
  if (!data) return <Loading />;

  return (
    <main className="page page-exec">
      <header className="hero hero-exec">
        <p className="eyebrow">现场执行表 · 工作人员</p>
        <h1>{data.event.name}</h1>
        <p className="meta">
          {data.date_label} · {data.event.venue_name}
        </p>
        <div className="row-between">
          <VersionBadge version={data.version} />
          <span className="hint">每 60 秒自动刷新</span>
        </div>
      </header>

      <nav className="day-tabs">
        {data.days.map((d) => (
          <button
            key={d.date}
            className={data.date === d.date ? "tab active" : "tab"}
            onClick={() => setDate(d.date)}
          >
            {d.label} {d.weekday}
          </button>
        ))}
      </nav>

      {data.sessions.map((s) => (
        <article
          id={"session-" + s.id}
          key={s.id}
          className={
            "exec-card" + (s.is_current ? " current" : "") + (s.is_next ? " next" : "")
          }
        >
          <div className="exec-head">
            <strong>{s.time_label}</strong>
            <span className="area">{s.area.name}</span>
            {s.is_current && <span className="flag now">进行中</span>}
            {s.is_next && <span className="flag nextflag">下一场</span>}
            {s.status !== "confirmed" && <span className="flag warn">{fmtStatus(s.status)}</span>}
          </div>
          <h3>{s.title}</h3>
          <p className="kind">
            {kindLabel(s.kind)}
            {!s.is_public && " · 不对公开页展示"}
          </p>
          {s.topic && <p className="topic">{s.topic}</p>}
          <dl className="exec-fields">
            <div>
              <dt>主持</dt>
              <dd>{s.host_text ?? "—"}</dd>
            </div>
            <div>
              <dt>负责人</dt>
              <dd>{s.owner_name ?? "—"}</dd>
            </div>
            <div>
              <dt>设备提醒</dt>
              <dd>{s.equipment_notes ?? "—"}</dd>
            </div>
            <div>
              <dt>准备事项</dt>
              <dd>{s.prep_notes ?? "—"}</dd>
            </div>
          </dl>
          {s.deep_link && (
            <a className="link" href={s.deep_link}>
              定位到本环节
            </a>
          )}
        </article>
      ))}
      <footer className="foot">仅限现场工作人员使用；对外版本请用公开页或合作方摘要。</footer>
    </main>
  );
}
