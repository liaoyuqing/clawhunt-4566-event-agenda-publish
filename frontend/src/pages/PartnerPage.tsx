import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Guests, Loading, VersionBadge, kindLabel } from "../common";
import type { PartnerSummary } from "../types";

export default function PartnerPage({ token }: { token: string }) {
  const [data, setData] = useState<PartnerSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<PartnerSummary>("/api/partner/" + token)
      .then(setData)
      .catch(() => setError("链接无效、已撤回或已过期。"));
  }, [token]);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <Loading />;

  return (
    <main className="page page-partner">
      <header className="hero">
        <p className="eyebrow">合作方专属摘要 · 请勿转发</p>
        <h1>{data.cooperation.name}</h1>
        <p className="meta sub">
          {data.event.name} · {data.audience ?? "定向发送"}
        </p>
        <div className="row-between">
          <VersionBadge version={data.version} />
          <span className="hint">链接有效至 {data.expires_at ?? "按约定"}</span>
        </div>
      </header>
      <section className="day-block">
        <h2>本方相关环节（{data.session_count}）</h2>
        {data.sessions.map((s) => (
          <article className="session-card" key={s.id}>
            <div className="session-time">
              <strong>
                {s.date} {s.time_label}
              </strong>
              <span className="area">{s.area.name}</span>
            </div>
            <h3>{s.title}</h3>
            <p className="kind">{kindLabel(s.kind)}</p>
            {s.topic && <p className="topic">{s.topic}</p>}
            <Guests guests={s.guests} />
          </article>
        ))}
        {data.session_count === 0 && <p className="empty">暂无与贵方相关的公开环节。</p>}
      </section>
      <footer className="foot">该摘要只包含贵方参与或关联的环节，不代表活动完整议程。</footer>
    </main>
  );
}
