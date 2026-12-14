import { useId } from "react";

// PaySplit mark (the brand logo): a rounded octagon "split" by a thin diagonal gap,
// with the split line poking out of the shape at both ends.
const OCTAGON = "M8.61 3.99 Q9.60 3.00 11.00 3.00 L21.00 3.00 Q22.40 3.00 23.39 3.99 L28.01 8.61 Q29.00 9.60 29.00 11.00 L29.00 21.00 Q29.00 22.40 28.01 23.39 L23.39 28.01 Q22.40 29.00 21.00 29.00 L11.00 29.00 Q9.60 29.00 8.61 28.01 L3.99 23.39 Q3.00 22.40 3.00 21.00 L3.00 11.00 Q3.00 9.60 3.99 8.61Z";

export default function Logo({ size = 28, color = "#33a7f5" }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        {/* cuts a thin diagonal gap through the shape */}
        <mask id={`${id}-gap`}>
          <rect width="32" height="32" fill="#fff" />
          <line x1="3" y1="29" x2="29" y2="3" stroke="#000" strokeWidth="2.2" />
        </mask>
        {/* shows the line only OUTSIDE the shape */}
        <mask id={`${id}-outside`}>
          <rect width="32" height="32" fill="#fff" />
          <path d={OCTAGON} fill="#000" />
        </mask>
      </defs>
      <path d={OCTAGON} fill={color} mask={`url(#${id}-gap)`} />
      <line x1="3" y1="29" x2="29" y2="3" stroke={color} strokeWidth="1.5" strokeLinecap="round" mask={`url(#${id}-outside)`} />
    </svg>
  );
}
