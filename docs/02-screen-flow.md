# 02 — Screen Flow

Behavior of each screen is described in [05 — Screen Behavior](05-screen-behavior.md). Data is in [03 — Data Model](03-erd.md).

## Account and login

<!-- diagram: diagrams/02-flow-account.mmd -->
```mermaid
flowchart TD
  s01["SCR-01 Splash"] --> session{"Stored session or<br/>biometric enrolment?"}
  session -->|no, first launch| s02["SCR-02 Onboarding"]
  session -->|yes, or app seen before| s10["SCR-10 Login"]
  s02 -->|Register| s03["SCR-03 Register: Personal Data"]
  s02 -->|I have an account| s10

  s03 --> s04["SCR-04 Phone OTP Verification"]
  s04 --> s05["SCR-05 Email Verification"]
  s05 --> s06["SCR-06 Upload KTP"]
  s06 --> s07["SCR-07 Selfie"]
  s07 --> s08["SCR-08 Create Password"]
  s07 -->|resubmission after rejection| s09
  s08 --> s09["SCR-09 KYC Status"]

  s09 --> kyc{"KYC status"}
  kyc -->|NOT_SUBMITTED or DRAFT| s06
  kyc -->|SUBMITTED, verification running| s10
  kyc -->|VERIFIED| s10
  kyc -->|REJECTED, photo problem| s06
  kyc -->|REJECTED, data mismatch| edit["SCR-03 in edit mode"]
  edit --> s06

  s10 --> bio{"Biometric supported<br/>and enabled?"}
  bio -->|yes| biologin["Biometric prompt"]
  bio -->|no| pwd["Password form"]
  biologin -->|3 failures or cancel| pwd
  biologin -->|success| s12["SCR-12 Home / Dashboard"]
  pwd -->|success| s12
  s10 -->|Forgot password| s11["SCR-11 Forgot Password"]
  s11 -->|password reset| s10
```

## Main application

<!-- diagram: diagrams/02-flow-main.mmd -->
```mermaid
flowchart TD
  s12["SCR-12 Home / Dashboard"]

  s12 -->|Apply for a loan| kyc{"KYC verified?"}
  kyc -->|no| s09["SCR-09 KYC Status"]
  kyc -->|yes| active{"Active loan?"}
  active -->|yes, button disabled| s15["SCR-15 Application Status"]
  active -->|no| s13["SCR-13 Apply Loan and Simulation"]
  s13 --> s14["SCR-14 Confirmation and Terms"]
  s14 -->|Submit| s15

  s15 --> result{"Loan status"}
  result -->|SUBMITTED or IN_REVIEW: Processing| s15
  result -->|APPROVED, DISBURSED or PAID_OFF: Accepted| s16["SCR-16 Loan Detail and Schedule"]
  result -->|REJECTED: Declined| s12

  s12 -->|Current loan| s16
  s12 -->|This month's bill| s17["SCR-17 Pay Bill"]
  s16 -->|Pay installment| s17
  s17 -->|payment settled| s16

  s12 -->|History tab| s18["SCR-18 History"]
  s18 -->|select loan| s16
  s12 -->|Bell icon| s19["SCR-19 Notifications"]
  s19 -->|loan decision| s15
  s19 -->|due reminder or payment| s16
  s19 -->|KYC result| s09

  s12 -->|Profile tab| s20["SCR-20 Profile"]
  s20 -->|Enable or disable biometric| s20
  s20 -->|Logout| s10["SCR-10 Login"]
```

## Conditional branches

| Condition | Checked on | Behavior |
|---|---|---|
| KYC not `VERIFIED` | SCR-12, SCR-13 | "Apply" disabled with a banner; link to SCR-09 |
| Active loan (any status except `REJECTED`, `PAID_OFF`) | SCR-12, SCR-13 | "Apply" disabled with a banner; link to SCR-15 or SCR-16 |
| Biometric not supported or not enrolled on the device | SCR-10, SCR-20 | Password only; the biometric option is hidden |
| Biometric fails 3 times or is cancelled | SCR-10 | Fall back to the password form |
| Session expired (refresh fails) | Any signed-in screen | Go to SCR-10, then return to the previous screen |
| Offline | Any screen | Offline banner; cached data is read-only, submit and pay are disabled |
| Registration interrupted | SCR-03 | Entering the same phone and email within 24 hours resumes it; OTPs are verified again |

## Screen list

| ID | Screen | Access | Purpose |
|---|---|---|---|
| SCR-01 | Splash | Public | Start-up checks and routing |
| SCR-02 | Onboarding | Public | Explain the product |
| SCR-03 | Register: Personal Data | Public | Collect identity and contact data |
| SCR-04 | Phone OTP Verification | Registration | Prove ownership of the phone number |
| SCR-05 | Email Verification | Registration | Prove ownership of the email |
| SCR-06 | Upload KTP | Registration | Capture the KTP photo |
| SCR-07 | Selfie | Registration | Capture a live selfie |
| SCR-08 | Create Password | Registration | Set the password |
| SCR-09 | KYC Status | Registration or signed in | Show verification progress and result |
| SCR-10 | Login | Public | Password or biometric login |
| SCR-11 | Forgot Password | Public | Reset the password with an OTP |
| SCR-12 | Home / Dashboard | Signed in | Outstanding debt, this month's bill, application status |
| SCR-13 | Apply Loan and Simulation | Signed in | Choose amount and tenor, see installments |
| SCR-14 | Confirmation and Terms | Signed in | Review, give the bank account, accept terms |
| SCR-15 | Application Status | Signed in | Processing, accepted or declined |
| SCR-16 | Loan Detail and Schedule | Signed in | Loan terms and installment list |
| SCR-17 | Pay Bill | Signed in | Pay one installment by virtual account |
| SCR-18 | History | Signed in | Past and current loans |
| SCR-19 | Notifications | Signed in | In-app inbox |
| SCR-20 | Profile | Signed in | Account data, biometric setting, logout |

"Registration" access means the screen uses the short-lived registration token described in [04 — API Design](04-api-design.md#tokens).
