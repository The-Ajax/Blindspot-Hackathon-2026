import type { Finding } from "./data/contract";
import { t } from "./i18n";

export type ReviewStatus = "open" | "later" | "done";

/** Backend severities from most to least urgent (backend/app/schemas.py). */
const SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "REDACTED", "LOW", "INFO"];

export function urgency(severity: string) {
  const label = t.findings.urgency[severity] ?? t.findings.urgencyFallback;
  const rank = SEVERITY_ORDER.indexOf(severity);
  /** CSS tone key; unknown severities are shown as needing a check. */
  const tone =
    severity === "CRITICAL"
      ? "first"
      : severity === "HIGH"
        ? "important"
        : severity === "REDACTED"
          ? "hidden"
          : rank === -1
            ? "important"
            : "minor";
  return { label, tone, raw: severity };
}

export function fieldLabel(finding: Pick<Finding, "factKey" | "field">) {
  return (
    t.findings.fields[finding.factKey] ??
    t.findings.fields[finding.field] ??
    finding.field.replace(/_/g, " ").toLowerCase()
  );
}

/** Annotation title: the detail that differs, in two or three words. */
export function shortTitle(finding: Finding) {
  return t.findings.titles[finding.pattern] ?? capitalize(fieldLabel(finding));
}

/** One plain sentence describing the difference; backend wording as a fallback. */
export function describe(finding: Finding) {
  return t.findings.descriptions[finding.pattern] ?? firstSentence(finding.explanation);
}

function capitalize(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A short neutral heading; falls back to the backend title for new patterns. */
export function plainTitle(finding: Finding) {
  const template = t.findings.patterns[finding.pattern];
  if (!template) return finding.title;
  return template.replace("{field}", fieldLabel(finding));
}

/**
 * First sentence of the backend explanation, verbatim. Avoids splitting on
 * abbreviations such as "vs." and initials.
 */
export function firstSentence(text: string): string {
  const match = /^(.+?[.!?])(?:\s+)(?=[“"(A-Z0-9가-힣])/su.exec(text);
  if (!match) return text;
  const candidate = match[1];
  if (/\b(vs|e\.g|i\.e|no|St|Mr|Mrs|Dr)\.$/i.test(candidate)) {
    const rest = text.slice(candidate.length).trimStart();
    const next = firstSentence(rest);
    return next === rest ? text : `${candidate} ${next}`;
  }
  return candidate;
}

export function hasLocation(finding: Finding) {
  return Boolean(finding.a.box || finding.b.box);
}
