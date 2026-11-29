---
doc_id: KB-GLOS-001
title: Insurance Operations Glossary
product_line: all
doc_type: glossary
source_type: synthetic
version: "1.0"
effective_date: 2026-10-01
status: approved
synthetic: true
---
> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## Policy and Coverage Terms

### Premium
In the synthetic USSA glossary, the premium is the amount a policyholder pays for insurance coverage, usually monthly, quarterly or annually. In this demonstration the assistant does not calculate or quote premiums. The premium depends on the product, coverage selections and risk information, and is shown on the declarations page of a policy. Paying the premium on time keeps the policy in force.

### Deductible
In the synthetic USSA glossary, the deductible is the amount the policyholder pays toward a covered loss before the insurer pays the rest. For example, with a $500 deductible and a $3,000 covered loss, the insurer pays $2,500. Deductibles can be flat amounts or percentages. This is a general industry concept, not USSA-specific, used here to support the synthetic demonstration products.

### Limit
In the synthetic USSA glossary, a limit is the maximum amount the insurer will pay for a covered loss under a particular coverage. Limits may apply per person, per accident, per item or per policy period. For example, a synthetic Renters Insurance personal property limit may be up to $75,000 in version 1.1. Choosing a limit that is too low may leave the policyholder underinsured.

### Declarations Page
In the synthetic USSA glossary, the declarations page is the summary document at the front of a policy. It lists the named insured, the insured property or vehicle, the policy period, the coverages, the limits, the deductibles and the premium. It is often the first place to look to confirm what coverage is in force. This is a general industry concept, not USSA-specific.

### Endorsement
In the synthetic USSA glossary, an endorsement, sometimes called a rider, is an addition or change to a policy that adds, removes or modifies coverage. Examples are rental reimbursement on a Personal Auto Insurance policy or water backup on a Homeowners Insurance policy. Endorsements are listed on the declarations page, and usually change the premium.

### Exclusion
In the synthetic USSA glossary, an exclusion is a provision that removes coverage for a specified cause, type of loss or circumstance. Examples include flood, wear and tear, and intentional acts. Exclusions in this demonstration are illustrative. A human adjuster decides whether an exclusion applies to a specific claim, and the assistant does not make that judgement.

### Named Insured
In the synthetic USSA glossary, the named insured is the person or persons identified on the declarations page as the policy owner. The named insured has rights and responsibilities under the policy, such as paying premium and reporting claims. Other people, such as resident family members or listed drivers, may also be covered as insureds under the policy terms.

### Actual Cash Value (ACV)
In the synthetic USSA glossary, actual cash value is the replacement cost of an item minus depreciation for age and condition. It is a settlement basis that results in a lower payout than replacement cost for older items. This is a general industry concept, not USSA-specific. The synthetic Renters Insurance product defaults to ACV unless a replacement cost endorsement is selected.

### Replacement Cost
In the synthetic USSA glossary, replacement cost is the amount needed to repair or replace damaged property with similar new materials, without a deduction for depreciation. It is a settlement basis that typically costs more in premium than ACV. This is a general industry concept, not USSA-specific, and is offered as an option in the synthetic Homeowners Insurance product.

## Underwriting Terms

### Underwriting
In the synthetic USSA glossary, underwriting is the process of assessing an application to decide whether and on what terms to offer coverage. In this demonstration the assistant checks completeness, consistency and evidence, but human underwriters make all decisions. Underwriting uses documented risk information only, never protected attributes such as race, religion or sex, or credit-based proxies.

### Fast Track
In the synthetic USSA glossary, fast track is the shortcut path under scenario S01 for clean, low-complexity applications that meet all fast-track thresholds. A fast-track PASS ends the automated workflow, with the remaining 15 scenarios recorded as SKIPPED_EARLY_TERMINATION. Not qualifying for fast track is never an adverse finding; the file simply continues through the normal scenarios.

### Referral
In the synthetic USSA glossary, a referral is the routing of an application to a human underwriter for review because a trigger applies, such as a vehicle value above $100,000 or an identity mismatch. REFER is an outcome label and not a decline. The human underwriter decides what happens next.

### PENDING_EVIDENCE
In the synthetic USSA glossary, PENDING_EVIDENCE is the outcome used when a field, document or disclosure is missing or unreadable. It signals that the scenario cannot yet be assessed. It is not an adverse finding. A synthetic 14-day follow-up window applies to evidence requests.

### Reason Code
In the synthetic USSA glossary, a reason code is a short code that a human underwriter records with a decision, such as R01 value above authority threshold. Reason codes must rest on documented facts about the risk and must never refer to protected attributes. They support audit and clear communication.

### Four-Eyes Principle
In the synthetic USSA glossary, the four-eyes principle requires two independent people to approve certain actions, such as overriding a referral trigger. One proposes with a written reason, and a second reviews and approves. The two must be different people, and both are recorded. The assistant cannot act as either person. The demonstration application enforces this for every decline and for overrides of adverse or outstanding-evidence results.

### Insurable Interest
In the synthetic USSA glossary, insurable interest means the policyholder would suffer a real financial loss if the insured item were damaged or lost, such as an owner of a house or vehicle. This is a general industry concept, not USSA-specific. Scenario S07 collects evidence of insurable interest, such as a deed or registration.

### Contradiction
In the synthetic USSA glossary, a contradiction is a pair of statements or documents in a file that cannot both be true, such as a stated zero claims and a disclosed claim. Scenario S14 detects them. A contradiction leads to REFER for human review. It is not a finding of misrepresentation.

### Potential Duplicate
In the synthetic USSA glossary, a potential duplicate is an application that appears to match another existing or in-flight application for the same applicant and exposure. Scenario S13 flags it for human review so the underwriter can decide whether to merge or proceed. A potential duplicate prevents fast track.

## Claims Terms

### First Notice of Loss (FNOL)
In the synthetic USSA glossary, FNOL is the first report to the insurer that a loss has occurred. The FNOL report records who, what, when and where, and starts the claims process. The assistant may help structure it. A human adjuster takes over from assignment onward.

### Adjuster
In the synthetic USSA glossary, an adjuster is the human claims professional who investigates a claim, applies the policy terms and decides coverage and payment amount. In this demonstration, the assistant supports adjusters by triaging and summarising, but never replaces them. Life claims are handled by a claims examiner.

### Claims Examiner
In the synthetic USSA glossary, a claims examiner is the human professional who reviews life insurance claims, confirms policy status and beneficiary entitlement, and decides whether and how much to pay. The assistant may list documents and summarise but does not decide.

### Mitigation
In the synthetic USSA glossary, mitigation is the policyholder's duty to take reasonable steps to prevent further damage after a loss, such as stopping a leak or tarping a roof. Reasonable costs are normally retained as receipts. This is a general industry concept, not USSA-specific.

### Additional Living Expenses (ALE)
In the synthetic USSA glossary, ALE, also called loss of use, pays reasonable extra living costs such as a hotel when a home or rental unit cannot be lived in after a covered loss. In the synthetic Renters Insurance product it is capped at 20% of the personal property limit.

### Loss of Rents
In the synthetic USSA glossary, loss of rents is landlord coverage that reimburses rental income lost while a unit is uninhabitable due to a covered loss, up to 12 months in this demonstration. It requires a rental lease sample at underwriting and does not cover non-payment or eviction.

### Subrogation
In the synthetic USSA glossary, subrogation is the insurer's right, after paying a claim, to recover the cost from a party that was responsible for the loss. It is handled by human staff. This is a general industry concept, not USSA-specific.

### Contestability Period
In the synthetic USSA glossary, the contestability period is an initial window of a life policy, commonly two years, during which the insurer may review a claim more closely for material misstatements on the application. This is a general industry concept, not USSA-specific, and decisions rest with a human claims examiner.

## Product-Specific Terms

### Liability Coverage
In the synthetic USSA glossary, liability coverage pays for injury or damage the policyholder is legally responsible for causing to others, plus defence costs. It is a third-party coverage. In synthetic Personal Auto Insurance the minimum limit is 25/50/25. It does not pay for the policyholder's own property.

### Collision Coverage
In the synthetic USSA glossary, collision coverage pays to repair or replace the insured vehicle after impact with another vehicle or object, or rollover, less the deductible. In the synthetic Personal Auto Insurance product, collision requires comprehensive coverage to also be selected.

### Comprehensive Coverage
In the synthetic USSA glossary, comprehensive coverage pays for non-collision damage to the insured vehicle, such as theft, vandalism, fire, falling objects, animal strikes and glass breakage, less the deductible. It must be selected whenever collision is selected in the synthetic Personal Auto Insurance product.

### Dwelling Coverage
In the synthetic USSA glossary, dwelling coverage pays to repair or rebuild the insured home or rental building after a covered loss. The limit should reflect rebuilding cost rather than market value. It appears in the Homeowners Insurance and Landlord Insurance products.

### Face Amount
In the synthetic USSA glossary, the face amount is the death benefit stated on a life insurance policy and paid to beneficiaries when the insured dies. In the synthetic Life Insurance product, a face amount above $1,000,000 is referred and triggers an attending_physician_statement document request.

### Beneficiary
In the synthetic USSA glossary, a beneficiary is the person or entity named to receive the death benefit of a life insurance policy. Shares among beneficiaries must sum to 100% in the synthetic Life Insurance product. Beneficiaries may be primary or contingent.

### Term Life and Whole Life
In the synthetic USSA glossary, term life covers a fixed period, such as 10, 20 or 30 years, and pays only if death occurs in that period. Whole life covers the insured for life and builds cash value. The synthetic Life Insurance product requires the applicant to select one of the two.
