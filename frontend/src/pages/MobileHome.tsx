import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Loading, VersionBadge } from "../common";
import type { PublicAgenda } from "../types";

export default function MobileHome({ eventId }: { eventId: string }) {
  const [data, setData] = useState<PublicAgenda | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<PublicAgenda>("/api/public/events/" + eventId + "/agenda")
      .then(setData)
      .catch((err: Error) => setError(err.message));
  }, [eventId]);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <Loading />;

  const today = data.days.find((d) => d.session_count > 0) ?? data.days[0];
  const firstName = data.event.name;

  return (
    <main className="page page-home">
      <header className="hero hero-home">
        <p className="eyebrow">参会服务</p>
        <h1>{firstName}</h1>
        <p className="meta">
          {data.event.range_label ?? data.event.start_date} · {data.event.venue_name}
        </p>
        <p className="meta sub">{data.event.address}</p>
        <VersionBadge version={data.version} />
      </header>

      <div className="home-actions">
        <a className="action primary" href={"/p/" + eventId}>
          <strong>查看完整议程</strong>
          <span>
            {data.days.map((d) => d.label).join(" / ")} · 共 {data.session_count} 个环节
          </span>
        </a>
        <a className="action" href={"/entry/" + eventId}>
          <strong>加入参会者群</strong>
          <span>报名方式、到场提示与入群二维码</span>
        </a>
        <a className="action" href={"/exec/" + eventId}>
          <strong>现场执行表</strong>
          <span>主持人、负责人、设备提醒（需现场口令）</span>
        </a>
      </div>

      {today && (
        <section className="day-block">
          <h2>
            {today.label}
            <span>{today.weekday}</span>
          </h2>
          <p className="hint">
            本日 {today.session_count} 个环节，按时间顺序排列；点「查看完整议程」可切换日期。
          </p>
        </section>
      )}
      <footer className="foot">遇到问题请联系现场负责人；执行表为工作人员版本，请勿外传。</footer>
    </main>
  );
}
