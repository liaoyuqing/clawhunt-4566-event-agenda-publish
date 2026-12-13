import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Loading } from "../common";
import type { EntryPage as EntryPageData } from "../types";

export function EntryBody({ data }: { data: EntryPageData }) {
  const ev = data.event;
  return (
    <>
      <header className="hero">
        <p className="eyebrow">参与者入口页</p>
        <h1>{ev.name}</h1>
        {ev.theme && <p className="meta sub">{ev.theme}</p>}
        <div className="info-grid">
          <div>
            <dt>时间</dt>
            <dd>{ev.time_label}</dd>
          </div>
          <div>
            <dt>地址</dt>
            <dd>
              {ev.venue_name}
              <br />
              {ev.address}
            </dd>
          </div>
          <div>
            <dt>报名方式</dt>
            <dd>{ev.registration_method}</dd>
          </div>
          <div>
            <dt>适用人群</dt>
            <dd>{ev.audience}</dd>
          </div>
          <div className="full">
            <dt>到场提示</dt>
            <dd>{ev.arrival_tips}</dd>
          </div>
        </div>
      </header>

      <section className="entries">
        <h2>加入方式</h2>
        {data.entries.length === 0 && <p className="empty">当前没有可用的入群入口，请联系现场工作人员。</p>}
        {data.entries.map((entry) => (
          <article className="entry-card" key={entry.id}>
            <div className="entry-text">
              <h3>{entry.label}</h3>
              <p className="hint">微信扫码加入 · 入口有效期至 {entry.expired_at ?? "活动结束"}</p>
            </div>
            {entry.qr.url && (
              <a className="qr" href={entry.qr.url} aria-label={entry.label + " 二维码"}>
                <img src={entry.qr.url} alt={entry.label + " 入群二维码"} width={132} height={132} />
              </a>
            )}
          </article>
        ))}
      </section>
    </>
  );
}

export default function EntryPage({ eventId }: { eventId: string }) {
  const [data, setData] = useState<EntryPageData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<EntryPageData>("/api/public/events/" + eventId + "/entry")
      .then(setData)
      .catch((err: Error) => setError(err.message));
  }, [eventId]);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <Loading />;

  return (
    <main className="page page-entry">
      <EntryBody data={data} />
      <footer className="foot">入口页只展示在有效期内的入群方式；过期或停用后自动隐藏。</footer>
    </main>
  );
}
