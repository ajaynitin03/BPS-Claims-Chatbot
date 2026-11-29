---
doc_id: KB-UW-001
title: Underwriting Workflow Overview
product_line: all
doc_type: underwriting_guide
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## The 16-Scenario Synthetic Underwriting Workflow

The synthetic USSA underwriting workflow evaluates every application against 16 illustrative scenarios, S01 to S16, applied across auto, homeowners, renters, landlord and life products. Each scenario examines one aspect of the application file, such as completeness, identity consistency, document validity or referral routing. The scenarios are run in order and each produces an outcome. The workflow is a demonstration construct for the USSA Insurance Operations Assistant; the scenario list, thresholds and outcomes are invented and do not describe real USSA underwriting. The full list is in the scenario catalogue document.

## Scenario Outcomes

Each scenario in the synthetic underwriting workflow ends with one of a small set of outcomes. PASS means the checks were satisfied. FAIL means a check was not satisfied. REFER means the file needs human underwriter review. PENDING_EVIDENCE means information or a document is missing and has been requested. NOT_APPLICABLE means the scenario does not apply to the product. SKIPPED_EARLY_TERMINATION means the scenario was not run because fast track ended the workflow. NOT_REACHED means a configured routing transition bypassed the scenario. An ERROR outcome would mark a rule that could not be evaluated and sends the file to human review. These outcomes are descriptive and are not decisions.

## Fast-Track Early Termination

In the synthetic underwriting workflow, scenario S01 (Fast-track eligibility gate) runs first. If S01 is PASS, the workflow ends immediately and the remaining 15 scenarios are recorded as SKIPPED_EARLY_TERMINATION. If S01 is not met, the file continues to S02. An S01 outcome of FAIL only means "not eligible for fast track" and is never an adverse finding about the applicant. The file simply receives the full set of checks. The fast-track thresholds are listed in the fast-track guidelines document.

## Missing Evidence Is Not an Adverse Finding

In the synthetic underwriting workflow, a missing field or missing document produces PENDING_EVIDENCE, not FAIL. Missing information means the file cannot yet be assessed on that point; it says nothing negative about the applicant. The assistant lists what is missing and drafts a request to the applicant or agent, following the evidence and pending SOP. A synthetic 14-day follow-up window applies. Only after human review can unresolved evidence affect the handling of the file, and any such handling is a human decision.

## FAIL Never Auto-Declines

In the synthetic underwriting workflow, a FAIL outcome never produces an automatic decline. A FAIL, for example on Product eligibility and selection (S04), routes the file to human decline review, where a human underwriter examines the facts, considers whether a different product or corrected information would resolve the issue, and records a reason code. The assistant never declines an applicant, never issues or cancels a policy and never sets a price. Declines in this demonstration are human decisions only.

## Human Underwriters Make All Decisions

In the synthetic underwriting workflow, the USSA Insurance Operations Assistant only organises, checks and summarises. It does not approve, decline, price or bind coverage. Every decision, including approval, referral outcome, decline and override, is made and recorded by a human underwriter acting within their authority. The assistant's outputs are advisory. The workflow does not use protected attributes such as race, religion, national origin, sex, marital status, disability or credit-based proxies in any scenario. This is a demonstration safeguard.
