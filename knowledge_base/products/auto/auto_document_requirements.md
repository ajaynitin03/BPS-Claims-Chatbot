---
doc_id: KB-AUTO-002
title: Personal Auto Insurance — Document Requirements
product_line: auto
doc_type: document_requirements
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Auto Underwriting Documents

For the synthetic Personal Auto Insurance product, two documents are required with every application: drivers_license and vehicle_registration. The drivers_license supports the Applicant identity consistency scenario (S03), confirming that name and date of birth match the application. The vehicle_registration supports the Ownership and insurable-interest scenario (S07) and Cross-field contradiction detection (S14), confirming the vehicle identification number, make, model and registered owner. If either document is missing, the Personal Auto Insurance file is marked PENDING_EVIDENCE; a missing document is not an adverse finding.

## Legibility Expectations for Auto Documents

A Personal Auto Insurance document is considered legible in this demonstration when all key fields can be read without guessing. For a drivers_license this includes the full name, license number, date of birth and expiry date. For a vehicle_registration this includes the VIN, plate number, registered owner and expiry date. Cropped images, glare over key fields, and expired documents are treated as not legible or not valid, and the applicant is asked to resubmit within the synthetic 14-day follow-up window. A human underwriter makes the final judgement on borderline images.

## Auto Claim Documents

For Personal Auto Insurance claims, required documents depend on the claim type. An auto_collision claim requires a fnol_report, a repair_estimate and a photos_description. A police_report is also required if there are injuries or another party is involved. An auto_theft claim requires a fnol_report and a police_report. Comprehensive and glass claims normally follow the collision pattern without a police report unless theft or vandalism is alleged. The assistant lists missing items for the adjuster; it does not decide coverage.

## Auto Document Quick Reference

| Context | Required documents | Conditional |
|---|---|---|
| Underwriting | drivers_license, vehicle_registration | none |
| Claim: auto_collision | fnol_report, repair_estimate, photos_description | police_report if injuries or other party |
| Claim: auto_theft | fnol_report, police_report | none |

This table applies to the synthetic Personal Auto Insurance product only. All requirements are invented for demonstration and do not represent actual USSA rules.
