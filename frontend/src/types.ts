export interface VersionMeta {
  no: number;
  label: string;
  published_at: string;
  published_at_local: string;
  published_by: string | null;
}

export interface Guest {
  name: string;
  title: string | null;
  org: string | null;
}

export interface AgendaSession {
  id: string;
  date: string;
  start_at: string;
  end_at: string;
  time_label: string;
  area: { id: string; name: string };
  title: string;
  topic: string | null;
  kind: string;
  guests: Guest[];
  is_public?: boolean;
  // 仅执行表
  status?: string;
  host_text?: string | null;
  owner_name?: string | null;
  equipment_notes?: string | null;
  prep_notes?: string | null;
  is_current?: boolean;
  is_next?: boolean;
  deep_link?: string;
}

export interface DayOption {
  date: string;
  label: string;
  weekday: string;
  session_count: number;
}

export interface EventBrief {
  id: string;
  code: string;
  name: string;
  theme: string | null;
  address: string | null;
  venue_name: string | null;
  start_date: string;
  end_date: string;
  timezone: string;
  range_label?: string;
}

export interface PublicAgenda {
  event: EventBrief;
  version: VersionMeta | null;
  timezone: string;
  date: string | null;
  days: DayOption[];
  sessions: AgendaSession[];
  session_count: number;
}

export interface ExecAgenda extends PublicAgenda {
  date_label: string;
  current_session_id: string | null;
  next_session_id: string | null;
  focus_session_id: string | null;
  server_now: string;
  exec_link: string;
}

export interface EntryItem {
  id: string;
  channel_type: string;
  label: string;
  open_method: string;
  qr: { asset_id: string | null; version: string | null; url: string | null };
  enabled: boolean;
  expired_at: string | null;
  active: boolean;
  sort_order: number;
}

export interface EntryEventFields {
  id: string;
  name: string;
  theme: string | null;
  range_label: string;
  time_label: string;
  timezone: string;
  venue_name: string | null;
  address: string | null;
  registration_method: string | null;
  audience: string | null;
  arrival_tips: string | null;
}

export interface EntryPage {
  event: EntryEventFields;
  entries: EntryItem[];
  preview: boolean;
  today: string;
}

export interface PartnerSummary {
  cooperation: { id: string; name: string; level: string | null };
  audience: string | null;
  expires_at: string | null;
  event: EventBrief;
  version: VersionMeta;
  timezone: string;
  sessions: AgendaSession[];
  session_count: number;
}

export interface DraftChange {
  kind: "added" | "edited" | "removed";
  session_id: string;
  title: string;
  details?: string[];
}

export interface Conflict {
  type: string;
  severity: string;
  session_ids: string[];
  titles: string[];
  window: { date: string; date_label: string; start: string; end: string };
  message: string;
  area?: { id: string; name: string };
}

export interface DraftSession {
  id: string;
  date: string;
  date_label: string;
  start_at: string;
  end_at: string;
  area: { id: string; name: string };
  title: string;
  status: string;
  is_public: boolean;
}

export interface DraftState {
  event: { id: string; name: string; timezone: string; start_date: string; end_date: string };
  published_version: VersionMeta | null;
  dirty: boolean;
  changes: DraftChange[];
  conflicts: Conflict[];
  validator_error: string | null;
  draft_sessions: DraftSession[];
}

export interface EventListItem extends EventBrief {
  published_version: VersionMeta | null;
}
