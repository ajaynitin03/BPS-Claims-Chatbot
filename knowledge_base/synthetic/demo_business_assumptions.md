---
doc_id: KB-ASSUME-001
title: Demo Business Assumptions
product_line: all
doc_type: assumptions
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Purpose and Scope of the Demo

This document lists the assumptions behind the synthetic USSA Insurance Operations Assistant knowledge base. USSA is a placeholder organisation name. The knowledge base exists only to demonstrate how an assistant could retrieve and explain insurance operations content with citations. Nothing in it is real USSA policy, underwriting guidance, pricing or claims practice. Any resemblance to real products is incidental. The demo covers five product lines: auto, homeowners, renters, landlord and life.

## Threshold Assumptions

All numeric thresholds in the synthetic knowledge base are invented. Fast-track limits include auto vehicle value of $60,000, 12 months continuous prior insurance and 3-year claims look-back; homeowners dwelling of $750,000 and roof age of 15 years; renters personal property of $40,000; landlord 2 units and $600,000 dwelling; and life face amount of $250,000. Referral triggers include auto vehicle value above $100,000, homeowners dwelling above $1,000,000 and roof age above 25 years, renters personal property above $75,000, and life face amount above $1,000,000. No real actuarial or risk basis supports these numbers.

## Scenario Assumptions

The 16 underwriting scenarios S01 to S16 are illustrative. They do not describe a real USSA underwriting system. The outcome labels PASS, FAIL, REFER, PENDING_EVIDENCE, NOT_APPLICABLE, SKIPPED_EARLY_TERMINATION and NOT_REACHED are invented for the demonstration. It is assumed that a fast-track PASS ends the workflow and that a FAIL never causes an automatic decline but routes to human decline review. Missing evidence is assumed never to be an adverse finding.

## Human Decision Assumptions

The demonstration assumes human underwriters, adjusters and claims examiners make every decision on applications and claims. The assistant only retrieves, summarises, checks for completeness and drafts communications. The four-eyes principle for overrides, the authority levels, the reason codes and the 14-day evidence follow-up window are invented. Claims timelines, such as acknowledgement within 1 business day and a 14-day theft waiting period, are also invented.

## Data and Fairness Assumptions

All people, organisations, addresses, phone numbers and documents in demo data are fictional. The knowledge base does not use protected attributes, such as race, religion, national origin, sex, marital status or disability, or credit-based proxies, as underwriting criteria. Location information is used only for administrative routing. Life underwriting in the demo covers documentation, face amount and evidence requirements only, with no medical underwriting criteria.

## Technical and Integration Assumptions

The demonstration has no real integrations with policy administration, claims, billing, document management, identity verification or external data providers. Documents are assumed to arrive as already-classified synthetic files with extracted fields. The assistant is assumed to cite knowledge base documents by doc_id and version, and to prefer approved and current versions over superseded ones. For example, Renters Insurance product guide version 1.1, with personal property options up to $75,000, supersedes version 1.0, which allowed up to $50,000.

## Product Assumptions

Products are simplified. Auto is personal-use only. Homeowners covers owner-occupied single-family homes. Renters covers tenants' belongings, liability and ALE. Landlord covers up to 4 units. Life offers term and whole life. Coverage options, deductibles, endorsements and exclusions are illustrative. No premiums, rates or quotes are provided. Legal and regulatory requirements, which vary by jurisdiction, are not modelled.

## Public Reference Assumptions

The knowledge base includes one public-reference document summarising widely known, general insurance concepts such as actual cash value, deductibles and insurable interest. It is labelled as general industry concept, not USSA-specific, and is not legal or professional advice. Its content may differ from how any real insurer or jurisdiction handles the same concepts.

## Controls Described but Not Enforced

The application enforces the synthetic authority levels, two-person approval of declines and overrides, and tracks the 14-day evidence window with a day-7 reminder state. It does not send letters or reminders: evidence requests are drafts produced by a mock adapter. Document checks cover readability, an expiry date field and forms marked unsigned; page completeness, handwritten signatures and lease end dates are not checked automatically. These items need business confirmation before real use.
