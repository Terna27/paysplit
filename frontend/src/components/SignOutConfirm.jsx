// "Sign out of Paysplit?" (Figma). Cancel keeps you where you are.
// The admin area reuses it with its own wording: signing out of ADMIN only takes you back to your own dashboard.
export default function SignOutConfirm({
  onCancel,
  onConfirm,
  title = "Sign out of Paysplit?",
  text = "If you sign out, you'll need to sign in again to access your account.",
  confirmLabel = "Sign out",
}) {
  return (
    <div className="signout">
      <strong>{title}</strong>
      <p className="muted small">{text}</p>
      <div className="pc-actions">
        <button type="button" className="btn-outline" onClick={onCancel}>Cancel</button>
        <button type="button" className="btn-primary" onClick={onConfirm}>{confirmLabel}</button>
      </div>
    </div>
  );
}
