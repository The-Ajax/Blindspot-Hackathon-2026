/**
 * English interface text. Every visible string lives here so a Korean
 * translation can be added as `ko.ts` with the same shape (`Messages`).
 * Keep sentences short, in plain language and in the second person.
 */
export const en = {
  locale: "en-US",
  brand: "The\u00a0Discretion",
  version: "v1.0.0",
  skipToContent: "Skip to main content",
  nav: {
    label: "Main",
    home: "Home",
    compare: "Compare documents",
    review: "Review",
    about: "About",
    homeLabel: "The\u00a0Discretion home",
  },

  landing: {
    pageTitle: "The\u00a0Discretion — See where your adoption records disagree",
    title: "See where your adoption records disagree.",
    lead: "Korean and English records about the same child often differ in names, dates and family details. The\u00a0Discretion reads them side by side and marks each difference on the page it comes from.",
    getStarted: "Get started",
    tryExample: "Try an example",
    exampleNote: "The example uses made-up records. No documents are needed.",
    preview: {
      label: "Example: a difference marked on two made-up records",
      koreanTitle: "아동 입소 기록",
      koreanDate: "문서 작성일: 1984년 3월 15일",
      koreanRows: [
        ["아동 성명", "김민수"],
        ["생년월일", "1984년 3월 12일"],
        ["출생지", "서울특별시"],
      ],
      englishTitle: "Overseas adoption summary",
      englishDate: "Prepared June 1, 1984",
      englishRows: [
        ["Name", "Kim Min-su"],
        ["Date of birth", "May 1, 1984"],
        ["Place of birth", "Seoul"],
      ],
      noteTitle: "The birth dates are different",
      noteBody: "March 12, 1984 in the Korean record. May 1, 1984 in the English one.",
      noteUrgency: "Important",
    },
    howHeading: "How it works",
    steps: [
      {
        title: "Add pictures of your records",
        body: "Photograph or scan each page. Give it a name, and the date it was written if you know it.",
      },
      {
        title: "The\u00a0Discretion compares them",
        body: "It reads the text and matches names, dates, places and family details, allowing for different spellings of Korean names.",
      },
      {
        title: "Review each difference in context",
        body: "Every difference is highlighted on the original page. Mark what you have read, add notes and save a report.",
      },
    ],
    honestHeading: "What a difference can and cannot tell you",
    canHeading: "The\u00a0Discretion shows you",
    can: [
      "Where two records give different names, dates, places or family details",
      "The exact passage on each page, so you can read it in context",
      "Which details were blacked out or left out of a record",
    ],
    cannotHeading: "It does not",
    cannot: [
      "Decide which record is correct",
      "Prove that anyone made a mistake or did something wrong",
      "Keep your documents after you close the page",
    ],
    closingHeading: "Start with a made-up example",
    closingBody: "See how a review works before you add your own records.",
    footerNote: "For adoptees and families reading Korean and English adoption records.",
  },

  start: {
    pageTitle: "Compare documents — The\u00a0Discretion",
    title: "Compare documents",
    lead: "Add a picture of each record, and The\u00a0Discretion will show where names, dates, places and family details differ.",
    reviewOpen: "You have a review open:",
    optional: "optional",
    choose: "Choose pictures",
    dropHere: "or drag them here",
    addAnotherHint: "Another page or record. Drag pictures here or click to choose.",
    replace: "Replace",
    replaceLabel: (name: string) => `Replace the picture for ${name}`,
    selectionHint: "You can choose several pictures at once.",
    examplesLead: "Made-up cases. No personal documents needed.",
    rowLabel: (n: number) => (n === 1 ? "First record" : n === 2 ? "Second record" : `Record ${n}`),
    slotHint: (n: number) =>
      n === 1
        ? "For example, the Korean intake card"
        : "For example, the English adoption summary",
    backToReview: "Back to your review",
    notVerdict:
      "A difference is a reason to look closer. It does not show which record is correct.",
    stepAdd: "Add documents",
    stepReview: "Review differences",
    stepLabel: (n: number, total: number) => `Step ${n} of ${total}`,
  },

  prototype: {
    mockResultBanner:
      "This is a recorded sample result, shown because no comparison service is connected. It is not an analysis of the documents you added.",
    controlsHeading: "Test controls",
    controlsHelp:
      "Choose what the next comparison should show. These controls appear only when no comparison service is connected.",
    scenarioLabel: "When I press Compare, show",
    scenarios: {
      result: "A result with differences",
      "no-differences": "A result with no differences",
      "ocr-unavailable": "Service cannot read pictures",
      unreachable: "Service not responding",
      "unreadable-image": "A picture the service cannot open",
      "invalid-response": "Results The\u00a0Discretion cannot read",
    } as Record<string, string>,
  },

  service: {
    checking: "Checking the comparison service…",
    notConfigured:
      "Comparing your own documents is not set up on this computer. You can still open an example.",
    unreachable:
      "The comparison service is not responding. You can still add documents and try again later, or open an example.",
    cannotReadScans:
      "The comparison service is running, but it cannot read pictures of documents yet. Text reading has not been installed. You can open an example while this is set up.",
    ready: "The comparison service is ready.",
  },

  upload: {
    heading: "Add documents",
    help: "One picture for each page. You can choose several pictures at once.",
    chooseButton: "Choose pictures from this computer",
    dropHint: "You can also drag pictures onto this area.",
    addAnother: "Add another record",
    rules: (maxFiles: number, maxMb: number) =>
      `PNG, JPEG, TIFF or WEBP pictures. One page per picture. Up to ${maxFiles} pictures, ${maxMb} MB each.`,
    count: (n: number) =>
      n === 0
        ? "No documents added yet."
        : n === 1
          ? "1 document added. Add at least one more to compare."
          : `${n} documents added. You can compare now.`,
    nameLabel: "Document name",
    namePlaceholder: "For example: Korean intake card…",
    dateLabel: "Date on the document",
    dateHint: "Optional. Leave blank if you are not sure.",
    moreAboutDocument: "More about this document (optional)",
    kindLabel: "Kind of record",
    kinds: {
      OTHER: "Other or not sure",
      FAMILY_REGISTRY: "Family registry (호적등본)",
      AGENCY_INTAKE: "Agency intake card",
      CERTIFICATE_OF_ADOPTION: "Certificate of adoption",
      CHILD_STUDY_REPORT: "Child study report",
    } as Record<string, string>,
    remove: (name: string) => `Remove ${name}`,
    removeLabel: "Remove",
    previewUnavailable:
      "This browser cannot show a preview of TIFF pictures. The file is still added and can be compared.",
    thumbnailAlt: (name: string) => `Preview of ${name}`,
    compare: "Compare these documents",
    comparing: "Comparing…",
    sendNotice:
      "Your pictures will be sent to the comparison service set up for this computer. The\u00a0Discretion does not save them.",
    errors: {
      type: (name: string) =>
        `“${name}” is not a supported picture. Use PNG, JPEG, TIFF or WEBP. For a PDF, save each page as a picture first.`,
      size: (name: string, maxMb: number) =>
        `“${name}” is larger than ${maxMb} MB. Try a smaller scan or picture.`,
      tooMany: (max: number) =>
        `You can compare up to ${max} pictures at a time. Some pictures were not added.`,
      needTwo: "Add at least two documents to compare.",
      needName: "Give each document a name.",
      badDate: "Enter a complete date, or leave the date blank.",
      summary: (n: number) =>
        n === 1 ? "1 thing needs your attention:" : `${n} things need your attention:`,
    },
  },

  examples: {
    heading: "Or try an example",
    lead: "Open a made-up case to see how a review works. No personal documents are needed.",
    open: (title: string) => `Open example: ${title}`,
    offlineTitle: "Realistic fictional document pair",
    offlineSubtitle: "Rendered from synthetic training data; works without the comparison service.",
    loading: "Opening the example…",
    documents: (n: number) => `${n} documents`,
    madeUp: "Made-up example",
    banner:
      "This is a made-up example. The people and records in it are fictional.",
    missingPictures:
      "The pictures for this example are not available, so the page is drawn from its text.",
  },

  comparing: {
    heading: "Comparing your documents…",
    steps: [
      "Reading the text on each page",
      "Matching names, dates, places and family details",
      "Preparing the differences for you to review",
    ],
    note: "This can take a minute. Please keep this page open.",
    cancel: "Stop and go back to my documents",
  },

  errors: {
    title: "The comparison did not finish",
    keepSafe: "Your documents are still here. Nothing was lost.",
    tryAgain: "Try again",
    backToDocuments: "Back to my documents",
    openExample: "Open an example instead",
    helperDetails: "Details for the person helping you",
    kinds: {
      "not-configured":
        "Comparing documents is not set up on this computer, so your documents were not compared.",
      unreachable:
        "The\u00a0Discretion could not reach the comparison service. Check that it is running, then try again.",
      "ocr-unavailable":
        "The comparison service cannot read pictures of documents yet, so your documents were not compared. Text reading needs to be installed on the service.",
      "file-type": "One of the files is not a supported picture.",
      "file-too-large": "One of the files is too large.",
      "file-count": "The number of documents is not accepted. Compare between 2 and 8 pictures.",
      "unreadable-image":
        "One of the pictures could not be opened. It may be damaged. Try saving it again or choose another picture.",
      "invalid-metadata":
        "The document details could not be sent. Check each document name and date, then try again.",
      "invalid-response":
        "The results came back in a form The\u00a0Discretion cannot read. Nothing is shown, so you are not given wrong results.",
      "not-found": "That example could not be found.",
      server: "The comparison service had a problem. Try again in a moment.",
    } as Record<string, string>,
    fileNamed: (name: string) => `The file involved is “${name}”.`,
  },

  review: {
    pageTitle: "Review differences",
    documentsTab: "Document",
    differencesTab: (n: number) => `Differences (${n})`,
    documentsHeading: "Documents",
    differencesHeading: "Differences to review",
    progress: (done: number, total: number) => `${done} of ${total} reviewed`,
    filterLabel: "Show differences",
    filters: {
      all: "All",
      open: "To review",
      later: "Later",
      done: "Reviewed",
    },
    filterEmpty: "No differences match this choice.",
    differenceOf: (n: number, total: number) => `Difference ${n} of ${total}`,
    status: {
      open: "To review",
      later: "Later",
      done: "Reviewed",
    },
    statusLegend: "Your progress on this difference",
    firstRecord: "First record",
    otherRecord: "Other record",
    noValue: "Not recorded",
    undated: "Date not given",
    showOnPage: (title: string) => `Show on page: ${title}`,
    showOnPageShort: "Show on page",
    openPage: "Open this page",
    shownOnPage: "Shown on the page",
    noLocation: "No exact spot on the page",
    noLocationExplain:
      "The comparison service did not give an exact spot on the page for this. Read the whole page, or the text found on it.",
    fullExplanation: "Read the full explanation",
    nextStepHeading: "What you could do next",
    questionHeading: "A question you could ask the agency",
    copyQuestion: "Copy question",
    copied: "Copied",
    priorityHeading: "How important is this?",
    priorityFromService: (label: string, raw: string) =>
      `The comparison service gave this the priority “${label}” (${raw}). This is a guide to what to read first. It is not a finding of fact.`,
    sourceDetails: "Where this information comes from",
    originalTitle: "Title from the comparison service",
    confidence: (percent: number) =>
      `How sure the comparison service is about this difference: ${percent}%`,
    noteLabel: "Your note (optional)",
    addNote: "Add a note",
    noteSaved: "Your note",
    notePlaceholder: "Write a question or a reminder for yourself…",
    previous: "Previous difference",
    next: "Next difference",
    markAndNext: "Mark reviewed and go to next",
    markDone: "Mark reviewed",
    reviewedUndo: "Reviewed",
    reviewedUndoHint: "Select to mark as not reviewed",
    later: "Come back later",
    moreAbout: "More about this difference",
    explanationHeading: "Explanation from the comparison service",
    sourceMarker: (letter: string) => `Record ${letter}`,
    onPage: "On the page",
    showOnPageHint: "Show on page",
    noLocationShort: "No exact spot. Opens the page.",
    caseLabel: "Comparing",
    reviewNav: "Move between differences",
    aboutComparison: "About this comparison",
    differencesShort: "Differences",
    selectedAnnouncement: (n: number, total: number, title: string) =>
      `Difference ${n} of ${total} selected: ${title}`,
    noDifferencesTitle: "No differences were found",
    noDifferencesBody:
      "The comparison service did not find differences in the details it checks: names, birth dates, birthplaces, family details and case numbers. You may still want to read each record in full.",
    allDoneTitle: (n: number) =>
      n === 1 ? "You have reviewed the difference" : `You have reviewed all ${n} differences`,
    allDoneBody: "You can save a report with your notes, or start a new comparison.",
    matchesHeading: (n: number) => `Things that match (${n})`,
    matchesLead:
      "These details were found to agree, even where they are written differently.",
    timelineHeading: "Documents in date order",
    aboutResultHeading: "About this result",
    summaryFromService: "Summary from the comparison service",
    readingMode: (ocr: string, model: string) =>
      `Text reading: ${ocr}. Matching method: ${model}.`,
    changeDocuments: "Change documents",
    actionsLabel: "Review actions",
    saveReport: "Save or print a report",
    saveReportShort: "Print report",
    startOverShort: "New comparison",
    startOver: "Start a new comparison",
    reviewOf: (title: string) => `Comparing: ${title}`,
    nothingTitle: "There is nothing to review yet",
    nothingBody: "Add documents and compare them to see their differences here.",
    nothingAction: "Add documents",
  },

  /** Plain-language labels for backend codes. Keys are backend values. */
  findings: {
    fields: {
      CHILD_NAME: "Child’s name",
      DOB: "Birth date",
      LOCATION: "Birthplace",
      PARENT_MOTHER: "Birth mother",
      PARENT_FATHER: "Birth father",
      PARENT_PARENTS: "Birth parents",
      ORIGIN_STATUS: "Family background",
      AGENCY_ID: "Agency case number",
      NARRATIVE: "Overall account",
    } as Record<string, string>,
    /** Severity -> understandable urgency label. Order matters (most urgent first). */
    urgency: {
      CRITICAL: "Check this first",
      HIGH: "Important",
      MEDIUM: "Worth checking",
      LOW: "Small difference",
      REDACTED: "Hidden or missing information",
      INFO: "For your information",
    } as Record<string, string>,
    urgencyFallback: "Needs checking",
    /** Annotation titles that differ from the field name, per backend `pattern`. */
    titles: {
      IDENTITY_CONFLICT: "Name and birth date",
      CASE_NUMBER_TYPO: "Agency case number",
      CASE_NUMBER_MISMATCH: "Agency case number",
    } as Record<string, string>,
    /** One plain sentence under each annotation title, per backend `pattern`. */
    descriptions: {
      DOB_SHIFT: "The records give different birth dates.",
      DOB_DRIFT_MINOR: "The birth dates are a few days apart.",
      DOB_DRIFT_AMBIGUOUS: "The birth dates are a few weeks apart.",
      TRANSPOSED_MONTH_DAY: "The month and day look swapped between the records.",
      UNPARSEABLE_DATE: "One birth date could not be read as a date.",
      NAME_SPELLING_ERROR: "The name is spelled differently in the records.",
      NAME_CONFLICT: "The records give different names.",
      IDENTITY_CONFLICT: "Both the name and the birth date differ between the records.",
      LOCATION_CONFLICT: "The records name different places.",
      LOCATION_UNRESOLVED: "A place could not be matched between the records.",
      ORIGIN_STATUS_TRANSITION:
        "One record describes a known family. The other describes an abandoned child.",
      ORIGIN_CONFLICT: "The records describe how the child came into care differently.",
      ORIGIN_WITHHELD: "One record does not say how the child came into care.",
      ML_NARRATIVE_CONFLICT: "The accounts of the family background may not agree.",
      ML_NARRATIVE_ANOMALY: "The overall accounts may not agree.",
      PARENT_BECAME_UNKNOWN: "Named in one record, recorded as unknown in another.",
      BIRTHPLACE_BECAME_UNKNOWN: "Recorded in one record, unknown in another.",
      VALUE_UNKNOWN: "Recorded as unknown in one record.",
      UNKNOWN_IN_BOTH: "Recorded as unknown in every record.",
      FIELD_OMITTED: "Missing from one record.",
      FIELD_REDACTED: "Blacked out in one record.",
      REDACTED_IN_BOTH: "Blacked out in every record.",
      CASE_NUMBER_TYPO: "The case numbers differ by a character or two.",
      CASE_NUMBER_MISMATCH: "The case numbers are different.",
    } as Record<string, string>,
    /** Short, neutral headings per backend `pattern`; {field} is replaced. */
    patterns: {
      DOB_SHIFT: "The birth dates are different",
      DOB_DRIFT_MINOR: "The birth dates differ by a few days",
      DOB_DRIFT_AMBIGUOUS: "The birth dates differ by a few weeks",
      TRANSPOSED_MONTH_DAY: "The birth date’s month and day appear swapped",
      UNPARSEABLE_DATE: "A birth date could not be compared",
      NAME_SPELLING_ERROR: "{field} is spelled differently",
      NAME_CONFLICT: "{field} is different",
      IDENTITY_CONFLICT: "The child’s name and birth date are both different",
      LOCATION_CONFLICT: "The birthplace is different",
      LOCATION_UNRESOLVED: "The birthplace could not be matched",
      ORIGIN_STATUS_TRANSITION:
        "The family background changes from a known family to an abandoned child",
      ORIGIN_CONFLICT: "The family background is described differently",
      ORIGIN_WITHHELD: "How the child came into care is not stated",
      ML_NARRATIVE_CONFLICT: "The family background accounts may not agree",
      ML_NARRATIVE_ANOMALY: "The overall accounts may not agree",
      PARENT_BECAME_UNKNOWN: "{field}: named in one record, “unknown” in a later one",
      BIRTHPLACE_BECAME_UNKNOWN:
        "Birthplace: recorded in one record, “unknown” in a later one",
      VALUE_UNKNOWN: "{field} is marked unknown in one record",
      UNKNOWN_IN_BOTH: "{field} is unknown in every record",
      FIELD_OMITTED: "{field} is missing from one record",
      FIELD_REDACTED: "{field} is blacked out in one record",
      REDACTED_IN_BOTH: "{field} is blacked out in every record",
      CASE_NUMBER_TYPO: "The case numbers differ slightly",
      CASE_NUMBER_MISMATCH: "The case numbers are different",
      DATE_FORMAT_VARIANT: "The birth dates match",
      ROMANIZATION_VARIANT: "{field} matches",
      LOCATION_VARIANT: "The birthplace matches",
      ORIGIN_CONSISTENT: "The family background matches",
      CASE_NUMBER_MATCH: "The case numbers match",
    } as Record<string, string>,
  },

  viewer: {
    regionLabel: (title: string) => `Page: ${title}`,
    chooseDocument: "Choose a document to show",
    inThisDifference: "in this difference",
    smaller: "Smaller",
    larger: "Larger",
    fit: "Fit page",
    zoom: (percent: number) => `Size ${percent}%`,
    highlightLabel: (value: string) => `Highlighted on the page: ${value}`,
    markLabel: (number: number, title: string, value: string) =>
      `Difference ${number}: ${title}. Highlighted text: ${value}`,
    markTitle: (number: number, title: string) => `Difference ${number}: ${title}`,
    redactionLabel: "Blacked out on the original",
    showRedactions: "Mark blacked-out areas",
    pictureAlt: (title: string) => `Picture of ${title}`,
    textLayoutNote:
      "No picture is available for this page. The text the service found is placed where it appears on the page.",
    tiffNote:
      "This browser cannot show TIFF pictures, so the page is drawn from the text the service found.",
    pageText: "Text found on this page",
    pageTextHelp:
      "This text was read by a computer and may contain mistakes. Check it against the picture.",
    noText: "No text was found on this page.",
    lowConfidence: "Some words on this page may have been read wrongly.",
    passageMarker: "This text is linked to the selected difference",
  },

  confirm: {
    discardTitle: "Clear your review?",
    discardBody: (marks: number, notes: number) =>
      `This will remove ${marks === 1 ? "1 mark" : `${marks} marks`} and ${notes === 1 ? "1 note" : `${notes} notes`} you made. They are not saved anywhere else.`,
    discardDocuments: "This will remove the documents you added.",
    keep: "Keep my review",
    discard: "Yes, clear it",
    replaceTitle: "Replace your documents with an example?",
    replaceBody:
      "Opening an example removes the documents you added and any review you made.",
    replaceConfirm: "Yes, open the example",
    replaceKeep: "Keep my documents",
    changeTitle: "Change the documents?",
    changeBody:
      "If you add, remove or edit documents, you will need to compare them again. Your marks and notes on this review will be removed.",
    changeConfirm: "Yes, change documents",
  },

  report: {
    title: "The\u00a0Discretion report",
    exampleNote: "Made-up example. The people and records are fictional.",
    saveHint: "To save a PDF, choose “Save as PDF” in the print window.",
    generated: (date: string) => `Created ${date}`,
    documents: "Documents",
    differences: (n: number) => `Differences to review (${n})`,
    value: "Recorded value",
    yourStatus: "Your progress",
    yourNote: "Your note",
    nextStep: "What you could do next",
    question: "A question you could ask",
    explanation: "Explanation from the comparison service",
    footer:
      "Differences are reasons to look closer. They do not show which record is correct.",
  },

  about: {
    title: "About The\u00a0Discretion",
    lead: "The\u00a0Discretion helps adoptees and families read Korean and English adoption records side by side.",
    whatHeading: "What it checks",
    whatItems: [
      "The child’s name, including different spellings of the same Korean name",
      "Birth date, including dates written in different formats",
      "Birthplace",
      "Birth mother and birth father",
      "How the child came into care (family background)",
      "Agency case numbers, and blacked-out or missing details",
    ],
    howHeading: "How it works",
    howSteps: [
      {
        title: "Bring your records together",
        body: "Add a picture of each page. Give each a name, and the date it was written if you know it.",
      },
      {
        title: "Compare across languages",
        body: "The comparison service reads the text and matches names, dates, places and family details, allowing for spelling differences.",
      },
      {
        title: "Review the original passages",
        body: "Each difference is shown beside the page it comes from. Add notes and save a report for further review.",
      },
    ],
    limitsHeading: "Clear limits",
    limits: [
      "The\u00a0Discretion does not decide which record is true, and does not prove wrongdoing.",
      "Text read by a computer can contain mistakes. Always check the original page.",
      "Use made-up records when demonstrating The\u00a0Discretion in public.",
    ],
    privacyHeading: "Where your documents go",
    privacy: [
      "Pictures stay in this browser window until you clear them or close the page. Nothing is saved in the browser.",
      "When you compare, pictures are sent to the comparison service set up for this computer. The service is designed not to save them to disk.",
      "Your marks and notes are kept only in this window. Save a report if you want to keep them.",
    ],
    start: "Compare documents",
  },
} as const;

export type Messages = typeof en;
