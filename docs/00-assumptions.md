# 00 — Assumptions

The brief leaves several points open. The values below are **examples for this design**; product, risk and compliance own the real ones. Everything marked *configurable* is read from service configuration, not hard-coded.

## Product

| # | Topic | Assumption | Configurable |
|---|---|---|---|
| A-01 | Currency | Indonesian Rupiah only, stored as whole Rupiah (integer) | No |
| A-02 | Loan amount | Rp 1,000,000 to Rp 12,000,000, in multiples of Rp 100,000 | Yes, within the hard limits in the database |
| A-03 | Tenor | 1 to 12 months, monthly installments | Yes, within the hard limits |
| A-04 | Interest | Flat 2% of the principal per month | Yes. The rate is copied onto each loan at submission |
| A-05 | Admin fee | 3% of the principal, deducted from the disbursed amount. Installments are computed on the full principal | Yes |
| A-06 | Rounding | Principal and interest are whole Rupiah. The last installment absorbs the principal remainder | No |
| A-07 | Due dates | Monthly on the disbursement day-of-month, clamped to month end, time zone Asia/Jakarta | No |
| A-08 | Late fee | None in this version | — |
| A-09 | One loan at a time | A loan blocks new applications until it is `REJECTED` or `PAID_OFF` | No |
| A-10 | Limit | Rp 12,000,000 is the limit per loan. With A-09 it is also the limit per user | Yes |

### Cost check against regulation

With the example values (A-04, A-05), interest plus admin fee per 30-day month of tenor works out to:

| Tenor | Total cost on principal | Per day |
|---|---|---|
| 1 month | 5% | 0.167% |
| 2 months | 7% | 0.117% |
| 3 months | 9% | 0.100% |
| 12 months | 27% | 0.075% |

OJK caps the daily economic benefit that a lender may charge on consumer funding. **The cap in force has not been verified for this design.** If it is 0.1% per day, the admin fee for tenors of 1 and 2 months must be lowered. Compliance must confirm the cap and the way it is calculated before any of these values is used.

## Users and verification

| # | Topic | Assumption |
|---|---|---|
| A-11 | Eligibility | Indonesian citizen with an e-KTP, at least 18 years old |
| A-12 | Identity | One account per NIK, per email and per phone number. Phone numbers are Indonesian (`+62`) |
| A-13 | KYC | e-KYC provider performs KTP OCR, Dukcapil data check, liveness check and selfie-to-KTP face match |
| A-14 | KYC timing | Verification is asynchronous and normally finishes within minutes. The user can finish registration while it runs |
| A-15 | Incomplete registration | Purged after 24 hours, including uploaded documents. Until then the same phone and email resume it |

## Process and integrations

| # | Topic | Assumption |
|---|---|---|
| A-16 | Approval | Automatic, by the Scoring Service using internal rules and a credit bureau |
| A-17 | Manual review | Borderline scores, or a credit bureau that stays unreachable, move the loan to `IN_REVIEW` for an admin decision, expected within 1 working day |
| A-18 | Disbursement | Transfer to a bank account in the user's own name through the payment gateway |
| A-19 | Repayment | Virtual account from the payment gateway, one installment per payment, exact amount, oldest unpaid installment first |
| A-20 | "Phone number" notification | SMS or WhatsApp. Push notification and an in-app inbox are sent as well |
| A-21 | Rejection | The user is notified of rejections too, and may apply again. A cooling-off period can be added as a scoring rule |
| A-22 | Regulation | The lender operates under OJK supervision (LPBBTI) and UU PDP (Law 27/2022). Rates, fees, data retention and consent wording need compliance sign-off |

## Out of scope

- Admin back-office UI. Only the backend actions it needs (manual decision, KYC review) are mentioned.
- Collection and dunning after an installment is overdue.
- Early settlement with interest rebate, partial payments, loan restructuring.
- Accounting, general ledger and regulatory reporting.
- iOS and Android store release process.
