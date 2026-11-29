---
doc_id: KB-LIFE-001
title: Life Insurance — Product Guide
product_line: life
doc_type: product_guide
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Life Insurance — Product Overview

The synthetic USSA Life Insurance product pays a death benefit to named beneficiaries when the insured person dies while the policy is in force. It is a demonstration product for the USSA Insurance Operations Assistant and all terms are invented. Two policy types are offered: term life, which covers a fixed period, and whole life, which covers the insured for life and builds cash value. The applicant must select term or whole life; an application with no selection fails product eligibility (S04) and is routed to human review, never auto-declined. Life underwriting in this demonstration covers documentation, face amount and evidence requirements only.

## Term Life

Life Insurance term life in this synthetic product provides a death benefit for a fixed term of 10, 20 or 30 years. If the insured dies during the term, the beneficiaries receive the face amount. If the term ends while the insured is alive, coverage ends with no payout unless a renewal or conversion option is exercised. Term life is simpler and typically lower in premium than whole life. Synthetic face amounts range from $50,000 to $2,000,000. Term life is the only type eligible for the synthetic fast-track path.

## Whole Life

Life Insurance whole life in this synthetic product provides lifetime coverage with level premiums and a cash value component that grows on a tax-deferred basis in this illustration. The policyholder may borrow against the cash value, and unpaid loans reduce the death benefit. Whole life premiums are higher than term premiums for the same face amount. Whole life applications are not eligible for the synthetic fast-track path and proceed through the full scenario workflow. All details are illustrative, not an actual product offer.

## Face Amount and Beneficiaries

The face amount is the death benefit stated on the Life Insurance policy. In this synthetic product, face amounts above $1,000,000 are referred to a human underwriter, and also require an attending_physician_statement document request, which is a documentation requirement only. Every policy must name at least one beneficiary, and beneficiary shares must sum to 100%; otherwise the coverage selection is flagged inconsistent under scenario S08. Beneficiaries may be primary or contingent. Beneficiary designations can be changed by the policyholder.

## Optional Riders

Life Insurance in this synthetic product offers optional riders for demonstration. A waiver of premium rider waives premiums if the insured becomes totally disabled under defined conditions. An accidental death rider pays an additional benefit if death results from an accident. A child term rider provides small term coverage for the insured's children. A conversion rider allows term coverage to be converted to whole life without new evidence within a stated period. Each rider adds a synthetic premium and is listed on the policy schedule.

## What Is Not Covered

Life Insurance in this synthetic product typically excludes death by suicide within the first two years of the policy, and death arising from fraud or material misrepresentation on the application discovered during the contestability period. Riders carry their own exclusions, such as accidental death not applying to death during illegal activity. These exclusions are illustrative. A human claims examiner decides whether any real claim is payable; the assistant does not make coverage decisions.

## Fast-Track Eligibility Summary

A Life Insurance application may qualify for the synthetic fast-track path (scenario S01) when all required fields and documents are present and legible, with no contradictions or potential duplicates, consistent coverage selections and complete prior-loss or prior-coverage disclosure. In addition, the policy must be term life only, the face amount must be $250,000 or less, and the policy must not replace an existing policy. Other applications continue through the scenarios, which is never an adverse finding.
