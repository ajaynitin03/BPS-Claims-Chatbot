---
doc_id: KB-LAND-002
title: Landlord Insurance — Document Requirements
product_line: landlord
doc_type: document_requirements
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Landlord Underwriting Documents

For the synthetic Landlord Insurance product, three documents are required with each application: identity_document, property_deed_or_purchase_agreement and rental_lease_sample. The identity_document supports the Applicant identity consistency scenario (S03). The property_deed_or_purchase_agreement supports the Ownership and insurable-interest scenario (S07), showing that the applicant owns the rental property. The rental_lease_sample supports Cross-field contradiction detection (S14), showing the property address and tenancy terms, and it is also required whenever loss-of-rents coverage is selected.

## Landlord Document Legibility and Validity

For Landlord Insurance in this demonstration, a property_deed_or_purchase_agreement must show the owner name and property address, and these must match the application. A rental_lease_sample must show the landlord name, rent amount, property address and lease term; tenant personal details may be redacted. An identity_document must show name, date of birth and expiry. A mismatch between the deed owner and the applicant is a contradiction and leads to REFER. A missing document leads to PENDING_EVIDENCE, which is not an adverse finding.

## Landlord Claim Documents

For Landlord Insurance claims, a landlord_tenant_damage claim requires a fnol_report, a lease_agreement, an inspection_report and a contractor_estimate. The inspection_report, ideally a move-in and move-out comparison, helps show the condition of the unit before and after the tenancy. For loss of rents claims, the lease_agreement showing the rent amount and records of the period the unit was uninhabitable are used. The assistant lists missing documents; the human adjuster decides coverage and payment.

## Landlord Document Quick Reference

| Context | Required documents |
|---|---|
| Underwriting | identity_document, property_deed_or_purchase_agreement, rental_lease_sample |
| Underwriting (if loss of rents selected) | rental_lease_sample (must be present) |
| Claim: landlord_tenant_damage | fnol_report, lease_agreement, inspection_report, contractor_estimate |

This table applies to the synthetic Landlord Insurance product only. Requirements are invented for demonstration and do not represent actual USSA rules.
