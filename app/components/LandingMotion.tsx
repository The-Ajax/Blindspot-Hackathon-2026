"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Files,
  Languages,
  ScanText,
  CalendarDays,
  BookOpen,
  Pause,
  Play,
} from "lucide-react";

/** Content remains readable before hydration and when JavaScript is disabled. */
export function ScrollReveal({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = root.current;
    if (!element || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          element.classList.add("revealed");
          observer.disconnect();
        }
      },
      { threshold: 0.08 },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={root} className="scroll-reveal">
      {children}
    </div>
  );
}

const marks = [
  { Icon: Languages, label: "Korean + English" },
  { Icon: Files, label: "Original records" },
  { Icon: ScanText, label: "Source passages" },
  { Icon: CalendarDays, label: "Document timeline" },
  { Icon: BookOpen, label: "Your story, in context" },
];

export function RecordRibbon() {
  const [paused, setPaused] = useState(false);
  return (
    <section className="record-ribbon" aria-label="The Discretion features">
      <div className="landing-container ribbon-heading">
        <p>A little clarity, at every step.</p>
        <button
          type="button"
          onClick={() => setPaused(!paused)}
          aria-pressed={paused}
          aria-label={
            paused ? "Resume feature animation" : "Pause feature animation"
          }
        >
          {paused ? <Play size={14} /> : <Pause size={14} />}
          <span>{paused ? "Resume" : "Pause"}</span>
        </button>
      </div>
      <div className="ribbon-window">
        <div className={`ribbon-track${paused ? " is-paused" : ""}`}>
          {[0, 1].map((copy) => (
            <div
              className="ribbon-group"
              key={copy}
              aria-hidden={copy === 1 ? true : undefined}
            >
              {marks.map(({ Icon, label }) => (
                <span className="ribbon-mark" key={label}>
                  <Icon size={26} strokeWidth={1.4} />
                  <span>{label}</span>
                </span>
              ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
