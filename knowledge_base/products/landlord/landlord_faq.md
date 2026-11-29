---
doc_id: KB-LAND-003
title: Landlord Insurance — FAQ
product_line: landlord
doc_type: faq
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## What does Landlord Insurance cover?

The synthetic Landlord Insurance product covers the rental building against perils such as fire, wind, hail and sudden water damage, offers loss of rents coverage while a unit is uninhabitable after a covered loss, and provides landlord liability protection. It does not cover tenants' belongings or tenant liability. A human adjuster decides whether a specific loss is covered. This is synthetic demonstration content, not a real USSA policy.

## How many units can I insure?

In the synthetic Landlord Insurance product, properties with up to 4 units are eligible. Properties with 1 or 2 units may qualify for fast track, and 3 to 4 units are referred to a human underwriter. Properties with more than 4 units are ineligible for this product; the file records a FAIL on product eligibility (S04), which routes to human decline review and is never an automatic decline. These limits are invented for demonstration.

## What makes a Landlord application eligible for fast track?

For synthetic Landlord Insurance, fast track requires complete fields and legible documents, no contradictions or duplicates, consistent coverage and complete prior-loss disclosure. It also requires at most 2 units, dwelling coverage of $600,000 or less and zero claims in the last 5 years. Applications that do not meet fast track continue through the remaining scenarios. Not qualifying is never an adverse finding on the applicant.

## When is a Landlord application referred?

In the synthetic Landlord Insurance workflow, scenario S15 refers a file to a human underwriter when the property has 3 to 4 units or when there are 3 or more claims. Any identity mismatch or contradiction, such as a deed owner that differs from the applicant, also leads to referral. A referral is not a decline; a human underwriter reviews the file and makes the decision.

## Which documents do I need to apply?

For synthetic Landlord Insurance you need an identity_document, a property_deed_or_purchase_agreement and a rental_lease_sample. The deed or purchase agreement confirms you own the property, and the lease sample shows the rent and terms. If any document is missing or hard to read, the file is marked PENDING_EVIDENCE and a synthetic 14-day follow-up window applies. Missing evidence is not an adverse finding.

## Why does loss of rents coverage need a lease sample?

In the synthetic Landlord Insurance product, loss of rents coverage reimburses income based on the rent shown in the lease. Without a rental_lease_sample, the rent amount cannot be verified, so the coverage selection is flagged as inconsistent under scenario S08 and the file is marked PENDING_EVIDENCE. Providing the lease sample resolves the flag. This rule is an invented demonstration rule.

## Does Landlord Insurance cover damage caused by my tenant?

It may cover some tenant-caused damage in the synthetic Landlord Insurance product, such as vandalism or malicious damage if the endorsement is selected, but not ordinary wear and tear or neglect. For a claim, you need a fnol_report, the lease_agreement, an inspection_report and a contractor_estimate. A human adjuster decides coverage. Security deposits may be applied first to reduce the loss; this is a general concept, not USSA-specific.

## Does Landlord Insurance cover unpaid rent?

No. In the synthetic Landlord Insurance product, loss of rents covers only rent lost while the unit is uninhabitable because of a covered loss, for up to 12 months. Rent lost through tenant non-payment, eviction proceedings or voluntary vacancy is not covered. Landlords should handle non-payment through their lease and legal remedies. This answer is demonstration content only.

## Does my tenant need their own insurance?

Yes, generally. Landlord Insurance protects the landlord's building and liability, not the tenant's belongings or the tenant's liability. In the synthetic USSA product set, tenants would buy Renters Insurance for their own protection. Landlords may require renters coverage in the lease. This is a general industry concept, not USSA-specific, and is presented here for demonstration.
