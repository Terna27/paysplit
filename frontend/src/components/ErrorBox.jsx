// A section that failed to load: message + "Try again"
export default function ErrorBox({ error, onRetry }) {
  return (
    <div className="state-box" role="alert">
      <p>{error?.messages?.join(" ") || "Couldn't load this section."}</p>
      {onRetry && <button type="button" className="btn-outline" onClick={onRetry}>Try again</button>}
    </div>
  );
}
