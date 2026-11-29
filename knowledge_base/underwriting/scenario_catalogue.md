---
doc_id: KB-UW-002
title: Underwriting Scenario Catalogue (S01–S16)
product_line: all
doc_type: underwriting_guide
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## S01 Fast-track eligibility gate

In the synthetic underwriting workflow, S01 Fast-track eligibility gate decides whether a clean, low-complexity application can finish immediately. Inputs: completeness of fields and documents, legibility, identity and ownership consistency, contradiction and duplicate flags, coverage consistency, referral triggers, territory, and product-specific limits. Outcomes: PASS ends the workflow and the remaining 15 scenarios are recorded as SKIPPED_EARLY_TERMINATION. Otherwise S01 records FAIL, which only means not eligible for fast track and is never adverse; the file continues to S02.

## S02 Application completeness

In the synthetic underwriting workflow, S02 Application completeness checks that every required application field for the product is filled in. Inputs: the product's required field list, such as applicant name, date of birth, location, exposure, coverage selections and signature. Outcomes: PASS when all required fields are present; PENDING_EVIDENCE when one or more are missing, with the missing fields listed. Missing fields are never an adverse finding. The workflow continues so that every gap is collected in one pass.

## S03 Applicant identity consistency

In the synthetic underwriting workflow, S03 Applicant identity consistency compares the applicant's name and date of birth with the identity document (drivers_license for auto, identity_document for other products). Outcomes: PASS when they match; PENDING_EVIDENCE when no identity document has been supplied; REFER when the name or date of birth differs. Differences in letter case and punctuation are ignored. A mismatch is a matter for human verification, not a finding of wrongdoing.

## S04 Product eligibility and selection

In the synthetic underwriting workflow, S04 Product eligibility and selection checks the exposure against synthetic product eligibility rules: landlord properties over 4 units are ineligible, commercial-use vehicles are ineligible for personal auto, and life applications must select term or whole life. Outcomes: PASS or FAIL. A FAIL jumps to S15, so S05 to S14 are recorded as NOT_REACHED, and the file goes to human decline review. It is never an automatic decline.

## S05 Territory and jurisdiction information

In the synthetic underwriting workflow, S05 Territory and jurisdiction information checks that location data is present and within the synthetic operating territory. Inputs: state and postal code, plus garaging postal code for auto. Outcomes: PASS when present and supported; PENDING_EVIDENCE when location details are missing; REFER when the state is outside the synthetic operating territory. Location is used only for administrative routing, never as a proxy for protected attributes.

## S06 Insured asset or exposure information

In the synthetic underwriting workflow, S06 Insured asset or exposure information confirms that the insured object is adequately described: vehicle VIN, year, make, model, value and use for auto; address and building details for homeowners and landlord; rental address for renters; plan type and face amount for life. Outcomes: PASS when complete and plausible; PENDING_EVIDENCE when details are missing; REFER when a value is implausible, such as an invalid VIN. Authority thresholds are applied later, at S15.

## S07 Ownership and insurable-interest evidence

In the synthetic underwriting workflow, S07 Ownership and insurable-interest evidence checks for supporting evidence: vehicle_registration, property deed or purchase agreement, lease_agreement, or for life the signed_application_form. Outcomes: PASS when the evidence names the applicant; PENDING_EVIDENCE when it is missing; REFER when the named owner, tenant or signer differs from the applicant. Insurable interest is a general industry concept applied here illustratively.

## S08 Coverage selection consistency

In the synthetic underwriting workflow, S08 Coverage selection consistency checks that coverage choices fit together: auto collision requires comprehensive and liability limits of at least 25/50/25; homeowners personal property must not exceed dwelling coverage; renters liability must be at least $100,000; landlord loss-of-rents requires a rental lease sample; life beneficiary shares must total 100% and each beneficiary needs a relationship. Outcomes: PASS, or PENDING_EVIDENCE so the applicant or agent can clarify.

## S09 Prior insurance disclosure

In the synthetic underwriting workflow, S09 Prior insurance disclosure checks that previous-insurance information has been provided: whether there was prior insurance (and months of continuous cover for auto), or the number of existing policies for life. Outcomes: PASS when disclosure is complete; PENDING_EVIDENCE when it is missing. Having no prior insurance or a short history is not adverse; it only affects auto fast-track eligibility.

## S10 Prior loss and claims disclosure

In the synthetic underwriting workflow, S10 Prior loss and claims disclosure checks that claims history has been declared: 3 years for auto, 5 years for property products. Outcomes: PASS when disclosed; PENDING_EVIDENCE when not supplied; NOT_APPLICABLE for life. S10 checks completeness only; claim-count referral thresholds are applied at S15. Disclosed claims are facts for human review, not automatic penalties.

## S11 Risk information completeness

In the synthetic underwriting workflow, S11 Risk information completeness confirms product-specific risk fields are present: annual mileage and years licensed for auto; protection class, smoke detectors and primary residence for homeowners; smoke detectors and deadbolts for renters; tenant screening and smoke detectors for landlord; questionnaire completion and occupation for life. Outcomes: PASS or PENDING_EVIDENCE. No protected attributes are used.

## S12 Supporting document validation

In the synthetic underwriting workflow, S12 Supporting document validation checks that every required document is present and readable. Inputs: the product's required document list and each document's readability score. Outcomes: PASS when all are present and legible; PENDING_EVIDENCE when documents are missing or unreadable. Conflicts between document content and the application are detected at S14, not here.

## S13 Duplicate application detection

In the synthetic underwriting workflow, S13 Duplicate application detection looks for another application of the same product line for the same applicant or insured asset. Inputs: applicant name, date of birth, address, and VIN or property address. Outcomes: PASS when none is found; REFER for an exact or potential duplicate, so a human can decide whether to merge, withdraw or proceed. A potential duplicate is a flag, not an accusation. Any duplicate also blocks fast track.

## S14 Cross-field contradiction detection

In the synthetic underwriting workflow, S14 Cross-field contradiction detection compares application values with readable submitted documents, for example VIN and model year against the registration, roof age against the inspection report, address against the lease or deed, and face amount against the signed form. Outcomes: PASS when no conflict is found; REFER when any exists. Contradictions are referred for review and are not treated as findings of misrepresentation.

## S15 Referral and authority routing

In the synthetic underwriting workflow, S15 Referral and authority routing applies authority triggers: auto vehicle value above $100,000 or 3 or more claims in 3 years; homeowners dwelling above $1,000,000 or roof age above 25 years; renters personal property above $75,000; landlord 3 to 4 units or 3 or more claims; life face amount above $1,000,000. It also refers files with earlier referrals or adverse findings. Outcomes: PASS or REFER.

## S16 Final underwriting file readiness

In the synthetic underwriting workflow, S16 Final underwriting file readiness states whether the file is ready for a human underwriter. Inputs: earlier outcomes. Outcomes: PENDING_EVIDENCE when any evidence is outstanding; REFER when any referral is open; otherwise PASS. S16 never makes a decision. If the workflow ended early at S01, S16 is recorded as SKIPPED_EARLY_TERMINATION.

