---
doc_id: KB-UW-004
title: Referral and Authority Guidelines
product_line: all
doc_type: sop
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Referral Triggers by Product

In the synthetic underwriting workflow, scenario S15 (Referral and authority routing) returns REFER when any of these triggers applies. Auto: vehicle value above $100,000, or 3 or more claims in 3 years. Homeowners: dwelling coverage above $1,000,000, or roof age above 25 years. Renters: personal property coverage above $75,000. Landlord: 3 to 4 units, or 3 or more claims. Life: face amount above $1,000,000, which also requires an attending_physician_statement document request (documentation only). Any identity mismatch or cross-field contradiction, on any product, also results in REFER. All thresholds are invented.

## What REFER Means

In the synthetic underwriting workflow, REFER means a human underwriter must review the file before it can progress. It does not mean the application is declined, and it is not an adverse finding. The assistant prepares a referral summary containing the trigger, the relevant facts, the outcomes of the scenarios and any open evidence requests. It does not recommend approval or decline. The human underwriter may approve, request more information, amend terms, or route the file to decline review. These decisions rest with humans.

## Human Review Procedure

In the synthetic underwriting SOP, a human underwriter handling a referral follows these steps. First, read the assistant summary and verify the trigger against source documents. Second, check whether any missing evidence should be requested under the evidence and pending SOP. Third, decide the outcome within personal authority, or escalate to a more senior underwriter if the file exceeds it. Fourth, record the decision with a reason code and a brief rationale. Fifth, communicate the outcome to the agent or applicant. The assistant does not communicate decisions.

## Reason Codes

In the synthetic underwriting SOP, human underwriters record one or more reason codes with each decision. Examples: R01 value above authority threshold, R02 claims history reached referral level, R03 identity mismatch needs verification, R04 cross-field contradiction, R05 product ineligible for this synthetic product, R06 potential duplicate, R07 documentation outstanding, R08 face amount above authority threshold. Reason codes must be based on documented facts about the risk. Protected attributes such as race, religion, national origin, sex, marital status or disability, and credit-based proxies, must never be used as reasons.

## Decline Review

In the synthetic underwriting SOP, a FAIL outcome, for example on product eligibility (S04), routes the file to human decline review. The assistant never declines automatically. In decline review, the underwriter checks the facts, considers whether a different product, corrected data or additional evidence could resolve the issue, and documents the reason code. Where appropriate, the applicant is offered alternatives. A decline decision, if made, is recorded by a named human and is subject to the four-eyes principle described below.

## Four-Eyes Principle for Overrides

In the synthetic underwriting SOP, two kinds of action require the four-eyes principle: every decline, and any override that approves a file whose latest result is an adverse finding or outstanding evidence. One underwriter proposes the action with a written reason. A second, different person with level 3 authority approves or rejects it before it takes effect. The application enforces this: the proposer cannot approve their own request, and a pending request expires if the file's data or documents change. Both identities, the time and the reason are recorded in the audit trail. The assistant cannot propose or approve.

## Authority Levels

In the synthetic underwriting SOP, three illustrative authority levels apply, and the application enforces them from the governance configuration. Level 1 underwriters may approve fast-track files and files ready for an underwriter, and may propose declines and overrides. Level 2 underwriters may also approve files referred for human review. Level 3 supervisors act as the second approver for declines and overrides, and can reopen a decided file. Processors have no approval authority; they prepare files and request evidence. These levels are invented for demonstration and are not real USSA delegated authorities.
