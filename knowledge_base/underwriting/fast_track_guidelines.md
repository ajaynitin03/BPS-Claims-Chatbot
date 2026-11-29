---
doc_id: KB-UW-003
title: Fast-Track Guidelines
product_line: all
doc_type: underwriting_guide
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Fast-Track Common Requirements

In the synthetic underwriting workflow, scenario S01 (Fast-track eligibility gate) requires the following for all product lines: all required fields present, all required documents present and legible, no contradictions, no potential duplicates, consistent coverage selections, and complete prior-loss disclosure. Product-specific thresholds are added on top. If every condition is met, S01 is PASS, the workflow ends and the remaining 15 scenarios are recorded as SKIPPED_EARLY_TERMINATION. If any condition is not met, S01 records FAIL, meaning only "not eligible for fast track", and the file continues to S02. All thresholds are invented for demonstration.

## Auto Fast-Track Thresholds

For synthetic Personal Auto Insurance, fast track requires, in addition to the common requirements: vehicle value of $60,000 or less; continuous prior insurance of at least 12 months; zero at-fault claims in the last 3 years; and personal, not commercial, use. A vehicle at $75,000, for example, simply goes through the normal scenarios and is not penalised. A vehicle above $100,000 or 3 or more claims in 3 years is referred under S15. Commercial-use vehicles are ineligible for the product under S04.

## Homeowners Fast-Track Thresholds

For synthetic Homeowners Insurance, fast track requires, in addition to the common requirements: dwelling coverage of $750,000 or less; roof age of 15 years or less; and zero claims in the last 5 years. A home with dwelling coverage of $900,000 or a 20-year-old roof is not fast-track eligible but is not adversely affected; it continues through the full workflow. Dwelling coverage above $1,000,000 or roof age above 25 years is referred to a human underwriter under S15.

## Renters and Landlord Fast-Track Thresholds

For synthetic Renters Insurance, fast track requires personal property coverage of $40,000 or less and zero claims in the last 5 years, in addition to the common requirements. For synthetic Landlord Insurance, fast track requires at most 2 units, dwelling coverage of $600,000 or less and zero claims in the last 5 years. Renters personal property above $75,000 is referred under S15. Landlord properties with 3 to 4 units, or 3 or more claims, are referred. Landlord properties above 4 units are ineligible under S04.

## Life Fast-Track Thresholds

For synthetic Life Insurance, fast track requires, in addition to the common requirements: term life only; face amount of $250,000 or less; and the policy is not replacing an existing policy. Whole life, larger face amounts and replacement applications continue through the normal workflow. A face amount above $1,000,000 is referred under S15 and also triggers an attending_physician_statement document request, which is documentation only. Life underwriting in this demonstration defines no medical criteria.

## Interpreting a Fast-Track Result

In the synthetic underwriting workflow, a fast-track PASS means the file looks clean and low in complexity; it still goes to a human underwriter for the final decision. A fast-track FAIL only means that at least one fast-track condition was not met, such as a missing document or a vehicle value above the threshold. It is never an adverse finding and never leads to a decline. The assistant should explain which conditions were met and which were not, in plain language.
