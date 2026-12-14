// A person's round avatar: their profile photo if they uploaded one, otherwise their initials.
// size: "" (34px), "sm", "lg" or "xl", the same sizes as before.
// The name is always written next to the avatar, so the picture itself is decorative (empty alt).
export default function Avatar({ person, size = "" }) {
  const initials = `${person?.firstName?.[0] || ""}${person?.lastName?.[0] || ""}`.toUpperCase();
  const className = `avatar ${size}`.trim();
  if (person?.avatarUrl) return <img className={`${className} avatar-photo`} src={person.avatarUrl} alt="" />;
  return <span className={className} aria-hidden="true">{initials}</span>;
}
