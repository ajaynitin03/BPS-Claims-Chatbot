---
doc_id: KB-UW-005
title: Evidence Requests and Pending Evidence SOP
product_line: all
doc_type: sop
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## When Evidence Is Pending

In the synthetic underwriting SOP, a scenario returns PENDING_EVIDENCE when a required field, document or disclosure is missing or unreadable. PENDING_EVIDENCE means the point cannot yet be assessed; it is not an adverse finding and does not reflect negatively on the applicant. The file remains open while a request is outstanding. Scenarios whose checks depend on the missing item cannot reach PASS until it is supplied, but other scenarios continue to be evaluated where possible.

## How to Request Missing Information

In the synthetic underwriting SOP, an evidence request should be clear, specific and polite. List each missing item by name, for example drivers_license or property_inspection_report, explain why it is needed in one sentence, state how to submit it, and state the follow-up date. Avoid technical scenario codes in applicant-facing text. Do not ask for information outside the product's required document list, and never request information about protected attributes. The assistant may draft the request, but a human reviews it before sending.

## The 14-Day Follow-Up Window

Prototype status: the application records each request and shows it as on track, reminder due or overdue. It drafts the letter but never sends it or a reminder.

In the synthetic underwriting SOP, the follow-up window is 14 calendar days from the date the evidence request is sent. A reminder is suggested at day 7. If the evidence arrives, the file is re-evaluated. If it has not arrived by day 14, the file is flagged for a human underwriter, who decides whether to extend the window, contact the applicant by another channel, or close the file as incomplete. Closure for incompleteness is a human action and is not a finding about the risk. The 14-day period is invented for the demonstration.

## What Counts as a Legible Document

Prototype status: the application checks readability, an expiry date field and a form marked as unsigned. Page completeness, handwritten signatures and other validity points need human checking.

In the synthetic underwriting SOP, a document is legible when all key fields for its type can be read without guessing, the entire page is visible, and it is current. Examples: an identity document shows name, date of birth and expiry; a lease shows tenant, address, term and signatures. Cropped edges, glare, blur, missing pages, expired documents and unsigned forms are treated as not legible or not valid. Redaction of unrelated personal data, such as tenant details on a rental lease sample, is acceptable.

## Handling Received Evidence

In the synthetic underwriting SOP, when new evidence is received, the whole workflow is re-run as a new run, and earlier runs are kept unchanged for audit. Outcomes that were PENDING_EVIDENCE are updated to PASS or, if new information conflicts with the application, to REFER. The assistant records what changed and when. Any new contradictions are referred to a human underwriter for review. They are never treated as proof of misrepresentation.

## Record Keeping

In the synthetic underwriting SOP, every evidence request is logged with date sent, items requested, channel, reminder date, response date and the person who sent it. The log supports audit and helps the human underwriter assess file readiness under scenario S16. Personal data in demonstration logs is always fictional. The assistant must not store or reproduce real personal data in the demo environment.
