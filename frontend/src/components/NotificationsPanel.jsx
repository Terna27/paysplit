import { api } from "../api";
import { shortDate } from "../format";
import { CloseIcon } from "./Icons";

// What the bell opens: my latest notifications (salary received, split done, transfers, KYC...)
export default function NotificationsPanel({ data, onClose, onChanged }) {
  const items = data?.items || [];

  async function markAll() {
    await Promise.allSettled(items.filter(n => !n.read).map(n => api(`/api/notifications/${n.id}/read`, { method: "POST" })));
    onChanged();
  }

  async function markOne(n) {
    if (n.read) return;
    await api(`/api/notifications/${n.id}/read`, { method: "POST" }).catch(() => {});
    onChanged();
  }

  return (
    <div className="notif-panel">
      <div className="pc-head">
        <strong>Notifications</strong>
        {data?.unreadCount > 0 && <button type="button" className="link small" onClick={markAll}>Mark visible as read</button>}
        <button type="button" className="icon-close" onClick={onClose} aria-label="Close"><CloseIcon /></button>
      </div>
      {items.length === 0 ? (
        <p className="muted state-box">No notifications yet. We'll tell you when your salary arrives and is split.</p>
      ) : (
        <ul className="notif-list">
          {items.map((n) => (
            <li key={n.id} className={n.read ? "" : "unread"}>
              <button type="button" onClick={() => markOne(n)}>
                <span className="notif-dot" aria-hidden="true" />
                <span>
                  <strong>{n.title}</strong>
                  {n.body && <small>{n.body}</small>}
                  <small className="muted">{shortDate(n.createdAt)}</small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
