---
doc_id: KB-LIFE-002
title: Life Insurance — Document Requirements
product_line: life
doc_type: document_requirements
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Life Underwriting Documents

For the synthetic Life Insurance product, two documents are required with each application: identity_document and signed_application_form. The identity_document supports the Applicant identity consistency scenario (S03). The signed_application_form supports the Ownership and insurable-interest scenario (S07) and Cross-field contradiction detection (S14), and confirms the applicant's selections, face amount and beneficiary designations. When the face amount is above $1,000,000, an attending_physician_statement is also requested. This is a documentation requirement only; this demonstration does not define any medical underwriting criteria.

## Life Document Legibility and Validity

For Life Insurance in this demonstration, a signed_application_form is accepted when all required sections are completed, the signature and date are present, and the beneficiary shares add up to 100%. An identity_document must show name, date of birth and expiry. An attending_physician_statement, when requested, must be a complete, dated document from the treating practitioner. Documents that are cropped, unsigned or incomplete are treated as not legible or not valid, and the applicant is given a synthetic 14-day window to resubmit. Missing evidence is not an adverse finding.

## Life Claim Documents

For Life Insurance claims, a life_death claim requires a claimant_statement, a death_certificate and a beneficiary_identity_document. The policy number is also needed to locate the policy. The death certificate should be a certified copy. The beneficiary_identity_document confirms that the claimant matches the named beneficiary. The assistant lists missing items and summarises the file; a human claims examiner decides whether the claim is payable and the amount.

## Life Document Quick Reference

| Context | Required documents |
|---|---|
| Underwriting | identity_document, signed_application_form |
| Underwriting (face amount > $1,000,000) | plus attending_physician_statement |
| Claim: life_death | claimant_statement, death_certificate, beneficiary_identity_document |

This table applies to the synthetic Life Insurance product only. Requirements are invented for demonstration and do not represent actual USSA rules.
