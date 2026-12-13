import type { Review } from "../../lib/data/contract";
import { fieldLabel, plainTitle, urgency, type ReviewStatus } from "../../lib/findings";
import { formatDate, t } from "../../lib/i18n";

/** Print-only report (Save as PDF from the browser's print window). */
export default function PrintReport({
  review,
  statuses,
  notes,
}: {
  review: Review;
  statuses: Record<string, ReviewStatus>;
  notes: Record<string, string>;
}) {
  const docTitle = (id: string) =>
    review.documents.find((doc) => doc.id === id)?.title ?? id;
  return (
    <section className="print-report" aria-hidden="true">
      <h1>{t.report.title}</h1>
      {review.kind === "example" && <p className="print-flag">{t.report.exampleNote}</p>}
      {review.mock && <p className="print-flag">{t.prototype.mockResultBanner}</p>}
      <p>{t.report.generated(formatDate(review.generatedAt) ?? review.generatedAt)}</p>

      <h2>{t.report.documents}</h2>
      <ol>
        {review.documents.map((doc) => (
          <li key={doc.id}>
            <strong>{doc.title}</strong> — {formatDate(doc.docDate) ?? t.review.undated}
          </li>
        ))}
      </ol>

      <h2>{t.report.differences(review.findings.length)}</h2>
      {review.findings.length === 0 && <p>{t.review.noDifferencesBody}</p>}
      {review.findings.map((finding, index) => (
        <article key={finding.id}>
          <h3>
            {index + 1}. {plainTitle(finding)} — {urgency(finding.severity).label}
          </h3>
          <table>
            <tbody>
              {[finding.a, finding.b].map((source, i) => (
                <tr key={i}>
                  <th scope="row">{docTitle(source.docId)}</th>
                  <td>
                    {fieldLabel(finding)}: “{source.value || t.review.noValue}”
                    {!source.box && ` (${t.review.noLocation})`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <strong>{t.report.explanation}:</strong> {finding.explanation}
          </p>
          {finding.recommendedAction && (
            <p>
              <strong>{t.report.nextStep}:</strong> {finding.recommendedAction}
            </p>
          )}
          {finding.followUpQuestion && (
            <p>
              <strong>{t.report.question}:</strong> {finding.followUpQuestion}
            </p>
          )}
          <p>
            <strong>{t.report.yourStatus}:</strong>{" "}
            {t.review.status[statuses[finding.id] ?? "open"]}
          </p>
          {notes[finding.id]?.trim() && (
            <p>
              <strong>{t.report.yourNote}:</strong> {notes[finding.id]}
            </p>
          )}
        </article>
      ))}

      {review.matches.length > 0 && (
        <>
          <h2>{t.review.matchesHeading(review.matches.length)}</h2>
          <ul>
            {review.matches.map((match) => (
              <li key={match.id}>
                {plainTitle(match)}: “{match.a.value}” · “{match.b.value}”
              </li>
            ))}
          </ul>
        </>
      )}
      <p>{t.report.footer}</p>
    </section>
  );
}
