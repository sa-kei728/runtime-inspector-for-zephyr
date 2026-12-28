// The heading of a kind of metrics, with a mark that shows its explanation (docs/features/F22-metric-hints.md).
// A mouse over the heading shows it, and so do the keyboard and a press on the mark.

import { useEffect, useId, useRef, useState, type PointerEvent } from "react";
import { useText } from "./language.tsx";

export type MetricKind = "cpu" | "heap" | "slab" | "stats" | "net";

export function HintedHeading({ kind }: { kind: MetricKind }) {
  const t = useText();
  const [isOpen, setOpen] = useState(false);
  const area = useRef<HTMLDivElement>(null);
  // What pressed the mark, and whether the explanation was open then: the focus that comes with a press opens it.
  const press = useRef({ pointer: "", wasOpen: false });
  const id = useId();
  const title = t.sources[kind];
  const { what, watch, columns } = t.about[kind];

  useEffect(() => {
    if (!isOpen) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    // Not every press: a finger that scrolls the page must leave the explanation open.
    const elsewhere = (event: Event) => {
      if (!area.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", escape);
    document.addEventListener("click", elsewhere);
    return () => {
      document.removeEventListener("keydown", escape);
      document.removeEventListener("click", elsewhere);
    };
  }, [isOpen]);

  // A finger or a pen also "enters", just before it presses. Only a mouse hovers.
  const hover = (open: boolean) => (event: PointerEvent) => {
    if (event.pointerType === "mouse") setOpen(open);
  };

  return (
    <div className="hint">
      <div
        className="hint-target"
        ref={area}
        onPointerEnter={hover(true)}
        onPointerLeave={hover(false)}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
        }}
      >
        <h2>{title}</h2>
        <button
          type="button"
          className="hint-mark"
          aria-label={t.hint(title)}
          aria-expanded={isOpen}
          aria-describedby={isOpen ? id : undefined}
          onFocus={() => setOpen(true)}
          onPointerDown={(event) => {
            press.current = { pointer: event.pointerType, wasOpen: isOpen };
          }}
          onClick={(event) => {
            const { pointer, wasOpen } = press.current;
            if (event.detail === 0) setOpen(!isOpen); // by the keyboard
            else setOpen(pointer === "mouse" || !wasOpen);
          }}
        >
          ?
        </button>
        {isOpen && (
          // It can take the focus, so that a press on it does not close it.
          <div role="tooltip" id={id} className="hint-text" tabIndex={-1}>
            <p>{what}</p>
            <p>{watch}</p>
            <p>{columns}</p>
          </div>
        )}
      </div>
    </div>
  );
}
