import { normalize, type Upload, type ApiResponse } from "./api";
export const demoUploads: Upload[] = [
  {
    id: "demo1",
    url: "/demo/korean.svg",
    title: "Korean intake record",
    date: "1984-03-15",
    filename: "synthetic-korean-record.svg",
  },
  {
    id: "demo2",
    url: "/demo/english.svg",
    title: "Overseas adoption summary",
    date: "1984-06-01",
    filename: "synthetic-english-record.svg",
  },
];
const birth = { x: 0.12, y: 0.38, w: 0.76, h: 0.07 };
const family = { x: 0.12, y: 0.56, w: 0.76, h: 0.1 };
export function demoResult() {
  const data: ApiResponse = {
    documents: demoUploads.map((u, i) => ({
      doc_id: `doc_${i + 1}`,
      title: u.title,
      doc_date: u.date,
      entities: {},
      ocr_blocks: [
        {
          block_id: 0,
          text: i ? "Child: Kim Min-soo" : "아동 성명: 김민수",
          bbox: { x: 0.12, y: 0.29, w: 0.76, h: 0.06 },
        },
        {
          block_id: 1,
          text: i ? "Date of birth: May 1, 1984" : "생년월일: 1984년 3월 12일",
          bbox: birth,
        },
        {
          block_id: 2,
          text: i
            ? "Parents recorded as unknown."
            : "친생모: 확인됨 (가상 인물)",
          bbox: family,
        },
      ],
    })),
    report: {
      timeline: demoUploads.map((u, i) => ({
        doc_id: `doc_${i + 1}`,
        title: u.title,
        date: u.date,
      })),
      discrepancy_count: 2,
      discrepancies: [
        {
          field: "DOB",
          category: "DOB_ALTERATION",
          explanation:
            "The recorded birth dates differ. Review both source passages and any supporting records.",
          source_a: { doc_id: "doc_1", value: "March 12, 1984", bbox: birth },
          source_b: { doc_id: "doc_2", value: "May 1, 1984", bbox: birth },
        },
        {
          field: "ORIGIN_STATUS",
          category: "POTENTIAL_ORPHAN_CREATION",
          explanation:
            "The Korean record identifies a birth mother; the later English record lists parents as unknown. These descriptions require further review.",
          source_a: {
            doc_id: "doc_1",
            value: "Birth mother identified",
            bbox: family,
          },
          source_b: {
            doc_id: "doc_2",
            value: "Parents recorded as unknown",
            bbox: family,
          },
        },
      ],
    },
  };
  return normalize(data, demoUploads, true);
}
