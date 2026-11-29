---
doc_id: KB-RENT-002
title: Renters Insurance — Document Requirements
product_line: renters
doc_type: document_requirements
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Renters Underwriting Documents

For the synthetic Renters Insurance product, two documents are required with each application: identity_document and lease_agreement. The identity_document supports the Applicant identity consistency scenario (S03) and confirms the applicant's name and date of birth. The lease_agreement supports Cross-field contradiction detection (S14) and the Ownership and insurable-interest scenario (S07), showing the rental address, the tenant name and the lease term. A missing document leads to PENDING_EVIDENCE, which is not an adverse finding.

## Renters Document Legibility and Validity

For Renters Insurance in this demonstration, a lease_agreement is accepted as legible when the tenant name, rental address, lease start and end dates and signatures can be read. A reviewer should treat an expired lease as needing renewal evidence (the prototype does not check lease end dates automatically), and the applicant is asked for the renewed lease or a month-to-month confirmation within the synthetic 14-day follow-up window. An identity_document must show name, date of birth and expiry. A tenant name that does not match the application is a contradiction and leads to REFER for human review.

## Renters Claim Documents

For Renters Insurance claims, a renters_theft claim requires a fnol_report, a police_report and a property_inventory. For other personal property losses such as fire or water damage, the fnol_report and a property_inventory are the key items, and photos or receipts may be requested. For additional living expenses (ALE), receipts for hotel and extra living costs are needed. The assistant lists missing documents and summarises the file; the human adjuster decides coverage and payment.

## Renters Document Quick Reference

| Context | Required documents |
|---|---|
| Underwriting | identity_document, lease_agreement |
| Claim: renters_theft | fnol_report, police_report, property_inventory |

This table applies to the synthetic Renters Insurance product only. Requirements are invented for demonstration and do not represent actual USSA rules.
