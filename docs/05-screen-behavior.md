# 05 — Screen Behavior

Screen IDs and navigation: [02 — Screen Flow](02-screen-flow.md). Endpoints and error codes: [04 — API Design](04-api-design.md).

## Rules for every screen

| Topic | Behavior |
|---|---|
| Loading | Skeleton for page content; spinner inside the pressed button, which is disabled to prevent double taps |
| Offline | Banner "No internet connection". Cached data stays visible with its "last updated" time. Actions that send data are disabled. Reload automatically on reconnect |
| Session expired | On `401 UNAUTHORIZED` call `POST /auth/refresh` once and repeat the request. If that fails, clear tokens and go to SCR-10, then return to the same screen after login |
| Server error | `500`/`503`: "Something went wrong" with **Retry**, showing the `request_id` |
| Rate limited | `429`: disable the action and count down from `Retry-After` |
| Validation | Check on leaving a field and on submit. Server `details[]` are shown under the matching field |
| Money | Format `Rp 1.000.000`; numeric keypad |
| Sensitive data | NIK and account numbers masked after entry. Screenshots blocked on SCR-03, 06, 07, 14, 17 and 20 (Android), content hidden in the app switcher |
| Deep links | A tapped push notification opens the target screen after login |

"Initial / Empty" below means what the screen shows before, or without, data.

## SCR-01 Splash

| Item | Detail |
|---|---|
| Purpose | Start-up checks and routing |
| Components | Logo, progress indicator |
| States | **Loading:** reads secure storage, device biometric capability and the minimum app version (remote config). **Error:** unreadable secure storage clears it and treats the app as new. **Offline:** routes anyway; SCR-10 shows the offline banner |
| Actions | Automatic: first launch → SCR-02, otherwise → SCR-10 |
| Business rules | An outdated app version or a rooted/jailbroken device shows a blocking message |

## SCR-02 Onboarding

| Item | Detail |
|---|---|
| Purpose | Explain the product before registration |
| Components | 3 slides (limit up to Rp 12.000.000, tenor 1–12 months, fees), **Register**, **I have an account**, links to terms and privacy policy |
| States | **Initial:** first slide. No loading, empty or error state |
| Actions | Register → SCR-03. I have an account → SCR-10 |
| Business rules | Interest and admin fee are stated plainly. Shown only until the user leaves it once |

## SCR-03 Register: Personal Data

| Item | Detail |
|---|---|
| Purpose | Collect identity and contact data |
| Fields | See table below |
| States | **Initial:** empty form (edit mode: pre-filled from `GET /me`, email and phone locked). **Loading:** button spinner. **Success:** next screen. **Error:** field errors; `ACCOUNT_EXISTS` offers **Login** and **Forgot password**. **Offline:** submit disabled, input kept |
| Actions | **Continue** → `POST /auth/register` → `POST /auth/otp/send` (SMS) → SCR-04. Edit mode: `PATCH /me` → SCR-06 |
| Business rules | **Continue** enabled only when all fields are valid and consent is ticked. Form input survives leaving the app, but is not kept in plain storage. Edit mode is reached after a `DATA_MISMATCH` rejection. **Change number** or **Change email** opens the form with only that field editable: `PATCH /me` → `POST /auth/otp/send` → back to SCR-04 or SCR-05 (possible only before any document is uploaded) |

| Field | Validation |
|---|---|
| Full name | Required, 3–150 characters, letters, spaces, `.` `'` `-` |
| NIK | Required, exactly 16 digits |
| Date of birth | Required, date picker, age 18 or more |
| Address | Required, 10–255 characters |
| Occupation | Required, list |
| Monthly income | Required, whole Rupiah, above 0 |
| Email | Required, valid format, max 254 |
| Phone number | Required, `+62` prefix fixed, then `8` and 7–11 digits; a leading `0` is removed |
| Consent | Required checkbox: terms and privacy policy (`consent_version`) |

## SCR-04 Phone OTP Verification

| Item | Detail |
|---|---|
| Purpose | Prove ownership of the phone number |
| Components | Masked phone number, 6-digit input with auto-read on Android, resend with countdown, **Send by WhatsApp**, **Change number** |
| Validation | Exactly 6 digits |
| States | **Initial:** countdown running. **Loading:** verifying. **Success:** check mark, then SCR-05. **Error:** `OTP_INVALID` shows attempts left; `OTP_EXPIRED` and `OTP_MAX_ATTEMPTS` clear the input and ask for a new code. **Offline:** verify and resend disabled, countdown continues |
| Actions | 6th digit → `POST /auth/otp/verify` → `POST /auth/otp/send` (EMAIL) → SCR-05. Resend → `POST /auth/otp/send` |
| Business rules | Resend enabled after **60 seconds**. At most **5 attempts** per code. Code valid 5 minutes. **Change number** opens SCR-03 for that field only |

## SCR-05 Email Verification

| Item | Detail |
|---|---|
| Purpose | Prove ownership of the email |
| Components | Masked email, 6-digit input, resend with countdown, **Open email app**, **Change email** |
| Validation | Exactly 6 digits |
| States | Same as SCR-04 |
| Actions | `POST /auth/otp/verify` → SCR-06. Resend → `POST /auth/otp/send` (EMAIL) |
| Business rules | Same limits as SCR-04. A hint to check the spam folder appears after the first resend |

## SCR-06 Upload KTP

| Item | Detail |
|---|---|
| Purpose | Capture the KTP photo |
| Components | Camera with card frame, tips (no glare, all corners visible), preview, **Retake**, **Use photo** |
| Validation | Camera only (no gallery). JPEG or PNG, at most 5 MB, at least 1000 × 600 px; compressed on device; blur and glare check |
| States | **Initial:** camera. **Empty:** camera permission denied, with **Open settings**. **Loading:** upload progress. **Success:** SCR-07. **Error:** `FILE_TOO_LARGE`, `UNSUPPORTED_FILE_TYPE`, poor quality → retake; network failure → **Retry** with the same photo; `KYC_ATTEMPTS_EXCEEDED` → SCR-09. **Offline:** upload disabled |
| Actions | **Use photo** → `POST /kyc/documents` (`type=KTP`) → SCR-07 |
| Business rules | The photo is not saved to the gallery and is deleted from the app cache after upload. If the registration token has expired, the app returns to SCR-03 to resume |

## SCR-07 Selfie

| Item | Detail |
|---|---|
| Purpose | Capture a live selfie for the face match |
| Components | Front camera with face oval, liveness prompt (blink, turn head), preview, **Retake**, **Use photo** |
| Validation | Camera only. One face, inside the oval, enough light. JPEG or PNG, at most 5 MB, at least 600 × 600 px |
| States | As SCR-06, plus **Error:** no face or liveness prompt not followed |
| Actions | **Use photo** → `POST /kyc/documents` (`type=SELFIE`) → SCR-08 (signed in, or re-submission after rejection: → SCR-09) |
| Business rules | The capture button enables only when a face is detected. Back returns to SCR-06 |

## SCR-08 Create Password

| Item | Detail |
|---|---|
| Purpose | Set the password |
| Fields | **Password:** 8–72 characters with at least one letter and one digit. **Confirm password:** must match |
| Components | Show/hide toggle, live checklist of the rules |
| States | **Initial:** empty. **Loading:** button spinner. **Success:** SCR-09. **Error:** field errors; `401`/`403` → back to SCR-03 to resume. **Offline:** submit disabled |
| Actions | **Create account** → `POST /auth/password` → SCR-09 |
| Business rules | Back does not return to the camera screens |

## SCR-09 KYC Status

| Item | Detail |
|---|---|
| Purpose | Show verification progress and result |
| Components | Status illustration and text, rejection reason, attempts left, primary button |
| States | **Empty:** `NOT_SUBMITTED` or `DRAFT` → **Upload documents**. **Loading:** skeleton. **In progress:** `SUBMITTED`, "usually a few minutes". **Success:** `VERIFIED`. **Error:** `REJECTED` with reason; with no attempts left, "Under review by our team" and no upload button. **Offline:** last known status |
| Actions | Open and pull to refresh → `GET /kyc/status`. **Continue** → SCR-10 (signed out) or SCR-12 (signed in). **Fix and resubmit** → SCR-06, or SCR-03 in edit mode for `DATA_MISMATCH` |
| Business rules | Updated by push (`kyc.verified`, `kyc.rejected`); fallback polling of `GET /kyc/status` every 5 s for 1 minute, then every 30 s while visible. The user does not have to wait on this screen |

## SCR-10 Login

| Item | Detail |
|---|---|
| Purpose | Authenticate with password or biometric |
| Fields | **Email or phone:** valid email or `+62` number. **Password:** required |
| Components | **Login**, biometric button, **Forgot password**, **Register** |
| States | **Initial:** biometric prompt opens automatically when available, else password form. **Loading:** button spinner. **Success:** SCR-12. **Error:** `INVALID_CREDENTIALS` (does not say which part is wrong); `ACCOUNT_LOCKED` with remaining time; `BIOMETRIC_VERIFICATION_FAILED` switches to the password form. **Offline:** login disabled |
| Actions | Password: `POST /auth/login`. Biometric: `POST /auth/biometric/challenge` → sign → `POST /auth/biometric/login`. After either: `POST /devices/push-token` → SCR-12 |
| Business rules | The biometric option shows **only if the device supports it and the user enabled it**. After **3 failures** (or cancel) fall back to password. If enrolled biometrics changed on the device, the key is invalid: explain, use password, offer to enable again. After the first password login on a capable device, offer to enable biometric once. A registration that is still incomplete cannot log in |

## SCR-11 Forgot Password

| Item | Detail |
|---|---|
| Purpose | Reset the password |
| Fields | Step 1: email or phone. Step 2: 6-digit OTP. Step 3: new password and confirmation (rules as SCR-08) |
| States | **Initial:** step 1. **Loading:** button spinner. **Success:** "Password changed", then SCR-10. **Error:** OTP errors as SCR-04; expired reset token restarts. **Offline:** disabled |
| Actions | `POST /auth/password/forgot` → `POST /auth/otp/verify` → `POST /auth/password/reset` |
| Business rules | Step 1 always says "If the account exists, a code was sent". Resend 60 s, 5 attempts. Reset signs out all devices and removes biometric login |

## SCR-12 Home / Dashboard

| Item | Detail |
|---|---|
| Purpose | Debt, this month's bill and application status at a glance |
| Components | Greeting, bell with unread badge, **outstanding amount** card, **this month's bill** card with due date and **Pay**, latest application status card, **Apply for a loan**, banner, bottom tabs (Home, History, Profile) |
| States | **Loading:** skeleton cards. **Empty:** no loan yet, "You have no loan" with the apply button. **Success:** cards filled. **Error:** retry per card. **Offline:** cached values with timestamp, Pay and Apply disabled |
| Actions | Open and pull to refresh → `GET /me/summary` and `GET /notifications`. Apply → SCR-13. Pay → SCR-17 (`next_due.installment_id`). Loan card → SCR-15 or SCR-16. Bell → SCR-19 |
| Business rules | See table below |

| Situation | Apply button | Banner | Cards |
|---|---|---|---|
| KYC not `VERIFIED` | Disabled | "Verify your identity to apply" → SCR-09 | No debt cards |
| Latest loan `SUBMITTED` or `IN_REVIEW` | Disabled | "Your application is being processed" → SCR-15 | Application status |
| Latest loan `APPROVED` | Disabled | "Approved, sending your money" → SCR-15 | Application status |
| Latest loan `DISBURSED` | Disabled | "Pay off your current loan to apply again" → SCR-16 | Debt and bill |
| Overdue installment | Disabled | Red "Your payment is overdue" → SCR-17 | Debt and overdue amount |
| Latest loan `REJECTED` or `PAID_OFF`, or none | Enabled | Result of the last application, dismissable | Empty state |

A loan is overdue when `next_due.due_date` is before today (Asia/Jakarta). `current_month_bill` of 0 with a `next_due` shows "No bill this month, next due on …".

## SCR-13 Apply Loan and Simulation

| Item | Detail |
|---|---|
| Purpose | Choose amount and tenor and see the cost |
| Fields | **Amount:** slider and input, Rp 1.000.000–12.000.000, **multiple of Rp 100.000**. **Tenor:** 1–12 months. **Purpose:** list |
| Components | Live simulation card: monthly installment, total repayment, total interest, admin fee, **amount you receive**; expandable schedule |
| States | **Initial:** Rp 1.000.000, 6 months. **Loading:** limits skeleton; small spinner on the simulation card, old values dimmed. **Success:** simulation shown. **Error:** out-of-range input shows the limit under the field and hides the simulation. **Offline:** last simulation, **Continue** disabled |
| Actions | Open → `GET /loans/eligibility`. Change → `POST /loans/simulate`. **Continue** → SCR-14 |
| Business rules | Simulation updates **in real time** (300 ms debounce; only the latest response is used). Limits come from the eligibility response, not from the app. If `eligible` is false, controls are disabled and the reason is shown with a link to SCR-09 or SCR-15 |

## SCR-14 Confirmation and Terms

| Item | Detail |
|---|---|
| Purpose | Review, give the disbursement account and consent |
| Fields | **Bank:** list, required. **Account number:** 6–20 digits, must be in the user's own name. **Terms:** checkbox, enabled after the document is opened |
| Components | Summary of SCR-13, total repayment, first due estimate, **Submit application** |
| States | **Initial:** bank pre-selected from the last application if any; the account number is typed again. **Loading:** "Submitting", back disabled. **Success:** SCR-15. **Error:** `BANK_ACCOUNT_INVALID` under the account field; `LOAN_ACTIVE_EXISTS` → message, then SCR-15; `KYC_NOT_VERIFIED` → SCR-09; `AMOUNT_EXCEEDED`, `AMOUNT_INVALID`, `TENOR_INVALID` → SCR-13. **Offline:** submit disabled |
| Actions | **Submit** → `POST /loans` with `Idempotency-Key` → `202` → SCR-15 |
| Business rules | One `Idempotency-Key` per application, **reused on retry** after a timeout so no second loan is created. A new key only when the user changes the input. The terms version shown is the one sent |

## SCR-15 Application Status

| Item | Detail |
|---|---|
| Purpose | Show whether the application is processing, accepted or declined |
| Components | Status illustration, timeline (submitted, decision, disbursed), amount and tenor, primary button |
| States | **Processing:** `SUBMITTED`, `IN_REVIEW` ("may take up to 1 working day"). **Accepted:** `APPROVED` ("sending your money"), `DISBURSED` ("money sent"). **Declined:** `REJECTED`, neutral wording, may apply again. **Loading:** skeleton. **Error:** retry. **Offline:** last known status |
| Actions | Open → `GET /loans/{id}`. **View schedule** → SCR-16. **Back to home** → SCR-12 |
| Business rules | Updated by **FCM push**; **fallback polling `GET /loans/{id}`** every 5 s for 1 minute, then every 30 s, stopping at `DISBURSED` or `REJECTED` or when the screen is hidden. The user is told they can leave; the result also arrives by email and SMS/WhatsApp. Internal credit reasons are not shown |

## SCR-16 Loan Detail and Schedule

| Item | Detail |
|---|---|
| Purpose | Loan terms and installment list |
| Components | Summary (amount, tenor, rate, admin fee, account, status, progress paid), list of installments with number, due date, amount, status chip, **Pay** |
| States | **Loading:** skeleton. **Empty:** schedule not ready yet or loan rejected. **Success:** list. **Error:** retry; `NOT_FOUND` → SCR-12. **Offline:** cached |
| Actions | `GET /loans/{id}` and `GET /loans/{id}/installments`. **Pay** → SCR-17 |
| Business rules | **Pay** only on the oldest unpaid installment of a `DISBURSED` loan. `OVERDUE` in red, `PAID` with payment date, `CANCELLED` hidden. `PAID_OFF` shows a paid-off badge and **Apply again** → SCR-13 |

## SCR-17 Pay Bill

| Item | Detail |
|---|---|
| Purpose | Pay one installment by virtual account |
| Fields | **Bank:** required list |
| Components | Amount (not editable), due date, VA number with **Copy**, expiry countdown, how-to-pay steps, **I have paid** |
| States | **Initial:** choose bank. **Loading:** creating the account. **Waiting:** VA shown, `PENDING`. **Success:** `SUCCESS` receipt. **Error:** `EXPIRED`/`FAILED` → **Create new number**; `INSTALLMENT_NOT_PAYABLE` → refresh and SCR-16; `503` → retry. **Offline:** a VA already loaded stays readable and copyable |
| Actions | Choose bank → `POST /installments/{id}/payments` with `Idempotency-Key`. **I have paid** and polling every 10 s → `GET /payments/{id}`. Done → SCR-16 |
| Business rules | The app never marks a payment as paid itself; only the server status counts. Choosing the same bank again returns the same pending VA. A push (`payment.received`) also completes it |

## SCR-18 History

| Item | Detail |
|---|---|
| Purpose | All past and current applications |
| Components | List: date, amount, tenor, status chip; infinite scroll |
| States | **Loading:** skeleton rows. **Empty:** "No loans yet" with **Apply**. **Success:** list. **Error:** retry, footer retry for a failed next page. **Offline:** cached first page |
| Actions | `GET /loans?page=…`. Tap: `SUBMITTED`/`IN_REVIEW`/`REJECTED` → SCR-15, otherwise → SCR-16 |
| Business rules | Newest first. **Apply** follows the same eligibility rules as SCR-12 |

## SCR-19 Notifications

| Item | Detail |
|---|---|
| Purpose | In-app inbox |
| Components | List with title, body, time, unread dot |
| States | **Loading:** skeleton. **Empty:** "No notifications". **Success:** list. **Error:** retry. **Offline:** cached |
| Actions | `GET /notifications`. Tap → `PATCH /notifications/{id}/read` → target: `kyc.*` SCR-09; `loan.*` SCR-15; `installment.due` and `payment.received` SCR-16; other types only mark as read |
| Business rules | Bodies carry no NIK or account number. A target that no longer exists opens SCR-12 |

## SCR-20 Profile

| Item | Detail |
|---|---|
| Purpose | Account data, biometric setting, logout |
| Components | Name, masked NIK, email, phone, KYC badge, **Biometric login** switch, links to terms and privacy, app version, **Logout** |
| States | **Loading:** skeleton. **Success:** data shown. **Error:** retry; a failed switch change returns to its previous position. **Offline:** switch and logout of server session unavailable, see rules |
| Actions | `GET /me`. Switch on → ask password → create key pair → `POST /auth/biometric/register`. Switch off → confirm → `DELETE /auth/biometric/{device_id}`. Logout → confirm → `POST /auth/logout` → SCR-10 |
| Business rules | The switch is **hidden** on devices without biometric hardware, and disabled with a hint if none is enrolled in the OS. Logout keeps biometric enrolment so the next login can use it. Logout while offline clears local tokens at once and revokes them on the server when back online |
