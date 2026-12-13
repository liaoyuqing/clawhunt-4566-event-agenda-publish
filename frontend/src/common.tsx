import type { AgendaSession, VersionMeta } from "./types";

export const KIND_LABELS: Record<string, string> = {
  opening: "开幕",
  keynote: "主题演讲",
  panel: "圆桌",
  workshop: "工作坊",
  case: "案例",
  partner: "合作方",
  forum: "分论坛",
  tech: "技术",
  signing: "签约",
  closing: "闭幕",
  talk: "分享",
};

export function kindLabel(kind: string): string {
  return KIND_LABELS[kind] ?? kind;
}

export function VersionBadge({ version }: { version: VersionMeta | null }) {
  if (!version) return <span className="badge badge-warn">尚未发布</span>;
  return (
    <span className="badge" title={"发布于 " + version.published_at_local}>
      {version.label} · {version.published_at_local}
    </span>
  );
}

export function Guests({ guests }: { guests: AgendaSession["guests"] }) {
  if (!guests.length) return null;
  return (
    <p className="guests">
      {guests.map((g) => (
        <span key={g.name + (g.org ?? "")} className="guest">
          {g.name}
          {(g.title || g.org) && (
            <em>{[g.title, g.org].filter(Boolean).join(" · ")}</em>
          )}
        </span>
      ))}
    </p>
  );
}

export function Loading({ text = "加载中…" }: { text?: string }) {
  return <p className="hint">{text}</p>;
}

export function ErrorBox({ message }: { message: string }) {
  return <p className="error">{message}</p>;
}

export function fmtStatus(status?: string): string {
  if (status === "tentative") return "待确认";
  if (status === "confirmed") return "已确认";
  if (status === "cancelled") return "已取消";
  return status ?? "";
}
