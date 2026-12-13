import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { ErrorBox, Guests, Loading, VersionBadge, kindLabel } from "../common";
import type { AgendaSession, PublicAgenda } from "../types";

export default function PublicPage({ eventId }: { eventId: string }) {
  const [data, setData] = useState<PublicAgenda | null>(null);
  const [date, setDate] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const query = date ? "?date=" + date : "";
    api
      .get<PublicAgenda>("/api/public/events/" + eventId + "/agenda" + query)
      .then((payload) => {
        if (alive) {
          setData(payload);
          setError(null);
        }
      })
      .catch((err: Error) => alive && setError(err.message));
    return () => {
      alive = false;
    };
  }, [eventId, date]);

  const grouped = useMemo(() => {
    if (!data) return [] as Array<[string, AgendaSession[]]>;
    if (data.date) return [[data.date, data.sessions]] as Array<[string, AgendaSession[]]>;
    const map = new Map<string, AgendaSession[]>();
    for (const s of data.sessions) {
      const list = map.get(s.date) ?? [];
      list.push(s);
      map.set(s.date, list);
    }
    return Array.from(map.entries());
  }, [data]);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <Loading />;

  const dayLabel = (key: string) => data.days.find((d) => d.date === key);

  return (
    <main className="page page-public">
      <header className="hero">
        <p className="eyebrow">活动议程 · 参与者公开页</p>
        <h1>{data.event.name}</h1>
        <p className="meta">
          {data.event.range_label ?? data.event.start_date} · {data.event.venue_name}
        </p>
        <p className="meta sub">{data.event.address}</p>
        <div className="row-between">
          <VersionBadge version={data.version} />
          <a className="link" href={"/m/" + eventId}>
            手机首页
          </a>
        </div>
      </header>

      {data.version === null ? (
        <p className="empty">议程尚未发布，请稍后刷新。</p>
      ) : (
        <>
          <nav className="day-tabs" aria-label="按日期筛选">
            <button className={date === null ? "tab active" : "tab"} onClick={() => setDate(null)}>
              总议程
            </button>
            {data.days.map((d) => (
              <button
                key={d.date}
                className={date === d.date ? "tab active" : "tab"}
                onClick={() => setDate(d.date)}
              >
                {d.label} {d.weekday}
                <em>{d.session_count}</em>
              </button>
            ))}
          </nav>

          {grouped.map(([key, sessions]) => (
            <section key={key} className="day-block">
              <h2>
                {dayLabel(key)?.label ?? key}
                <span>{dayLabel(key)?.weekday}</span>
              </h2>
              {sessions.map((s) => (
                <article className="session-card" key={s.id}>
                  <div className="session-time">
                    <strong>{s.time_label}</strong>
                    <span className="area">{s.area.name}</span>
                  </div>
                  <h3>{s.title}</h3>
                  <p className="kind">{kindLabel(s.kind)}</p>
                  {s.topic && <p className="topic">{s.topic}</p>}
                  <Guests guests={s.guests} />
                </article>
              ))}
              {sessions.length === 0 && <p className="empty">这一天暂无公开议程。</p>}
            </section>
          ))}
        </>
      )}
      <footer className="foot">公开页只展示已确认且可公开的嘉宾；现场安排以执行表为准。</footer>
    </main>
  );
}
