---
doc_id: KB-HOME-002
title: Homeowners Insurance — Document Requirements
product_line: homeowners
doc_type: document_requirements
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Homeowners Underwriting Documents

For the synthetic Homeowners Insurance product, three documents are required with each application: identity_document, property_deed_or_purchase_agreement and property_inspection_report. The identity_document supports the Applicant identity consistency scenario (S03). The property_deed_or_purchase_agreement supports the Ownership and insurable-interest scenario (S07), showing that the applicant owns or is buying the home. The property_inspection_report supports Cross-field contradiction detection (S14), documenting roof age, construction and condition.

## Homeowners Document Legibility and Validity

For Homeowners Insurance in this demonstration, a document is accepted as legible when the key fields can be read clearly. The identity_document must show name, date of birth and expiry. The property_deed_or_purchase_agreement must show the owner name and property address matching the application. The property_inspection_report must show the inspection date, roof age or condition and the inspector name. A name or address that does not match the application is treated as a contradiction and leads to a REFER outcome. A missing document leads to PENDING_EVIDENCE, which is not an adverse finding.

## Homeowners Claim Documents

For Homeowners Insurance claims, the synthetic required documents for property_water, property_wind and property_fire claims are a fnol_report, a contractor_estimate and a photos_description. Proof of ownership and receipts for damaged contents may be requested by the adjuster where relevant. In water damage claims the claimant should also describe what mitigation steps were taken, such as shutting off the water supply. The assistant lists missing items and summarises the file; the human adjuster decides coverage and payment.

## Homeowners Document Quick Reference

| Context | Required documents |
|---|---|
| Underwriting | identity_document, property_deed_or_purchase_agreement, property_inspection_report |
| Claim: property_water | fnol_report, contractor_estimate, photos_description |
| Claim: property_wind | fnol_report, contractor_estimate, photos_description |
| Claim: property_fire | fnol_report, contractor_estimate, photos_description |

This table applies to the synthetic Homeowners Insurance product and is invented for demonstration purposes only.
