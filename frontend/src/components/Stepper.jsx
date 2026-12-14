import { CheckIcon } from "./Icons";

// The numbered list of steps down the left side (Figma KYC page and Setup Checklist).
// steps: [{ title, text }]; current: index of the step being shown
export default function Stepper({ steps, current, label = "Progress" }) {
  return (
    <ol className="stepper" aria-label={label}>
      {steps.map((s, i) => {
        const state = i < current ? "done" : i === current ? "current" : "todo";
        return (
          <li key={s.title} className={state} aria-current={state === "current" ? "step" : undefined}>
            <span className="step-num" aria-hidden="true">{state === "done" ? <CheckIcon width={14} height={14} /> : i + 1}</span>
            <span>
              <strong>{s.title}</strong>
              {s.text && <small>{s.text}</small>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
