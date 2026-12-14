import { useRef } from "react";

// Six boxes for a 6-digit email code: typing jumps forward, Backspace jumps back, pasting fills all.
// Used by "Verify email" and "Reset password".
export const CODE_LENGTH = 6;

export default function CodeBoxes({ digits, onChange }) {
  const boxes = useRef([]);

  function setDigit(i, value) {
    const d = value.replace(/\D/g, "").slice(-1);   // keep one digit only
    const next = [...digits];
    next[i] = d;
    onChange(next);
    if (d && i < CODE_LENGTH - 1) boxes.current[i + 1]?.focus();
  }

  function handleKeyDown(i, e) {
    if (e.key === "Backspace" && !digits[i] && i > 0) boxes.current[i - 1]?.focus();
  }

  function handlePaste(e) {
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, CODE_LENGTH);
    if (!pasted) return;
    e.preventDefault();
    onChange(Array.from({ length: CODE_LENGTH }, (_, i) => pasted[i] || ""));
    boxes.current[Math.min(pasted.length, CODE_LENGTH - 1)]?.focus();
  }

  return (
    <div className="otp" onPaste={handlePaste}>
      {digits.map((d, i) => (
        <input
          key={i}
          ref={(el) => (boxes.current[i] = el)}
          value={d}
          onChange={(e) => setDigit(i, e.target.value)}
          onKeyDown={(e) => handleKeyDown(i, e)}
          inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"}
          maxLength={1}
          aria-label={`Digit ${i + 1} of ${CODE_LENGTH}`}
        />
      ))}
    </div>
  );
}

