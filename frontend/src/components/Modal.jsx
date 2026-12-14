import { useEffect, useRef } from "react";
import Logo from "./Logo";

// An accessible pop-up: Escape closes it, clicking outside closes it,
// and the cursor starts in the first field.
export default function Modal({ title, subtitle, onClose, children, showLogo = true, wide = false, showClose = true, className = "", top = null }) {
  const boxRef = useRef(null);
  const closeRef = useRef(onClose);

  // Always call the latest onClose
  useEffect(() => {
    closeRef.current = onClose;
  });

  // Escape key closes the pop-up
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") closeRef.current(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  // Focus the first field once, when the pop-up opens
  useEffect(() => {
    const first = boxRef.current?.querySelector("input") || boxRef.current?.querySelector(".btn-primary");
    first?.focus();
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal${wide ? " modal-wide" : ""} ${className}`} role="dialog" aria-modal="true" aria-labelledby="modal-title" ref={boxRef}>
        {showClose && <button type="button" className="modal-close" onClick={onClose} aria-label="Close">×</button>}
        {top}
        {showLogo && <div className="modal-logo"><Logo size={34} color="#0f172a" /></div>}
        <h2 id="modal-title">{title}</h2>
        {subtitle && <p className="modal-subtitle">{subtitle}</p>}
        {children}
      </div>
    </div>
  );
}
