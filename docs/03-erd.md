# 03 — Data Model

## Entity relationship diagram

Solid lines are foreign keys inside one service schema. Dashed lines are **logical references across services**: same value, no database constraint (see [schema per service](01-architecture.md#database-schema-per-service)).

<!-- diagram: diagrams/03-erd.mmd -->
```mermaid
erDiagram
  users ||--o{ user_devices : "registers"
  users ||--o{ refresh_tokens : "owns"
  user_devices ||--o{ refresh_tokens : "bound to"
  users |o--o{ otp_verifications : "receives"
  users ||..o| user_kyc : "verified by"
  users ||..o{ loans : "applies for"
  loans ||--o{ loan_status_histories : "tracks"
  loans ||..o{ installments : "scheduled as"
  loans ||..o{ payments : "disbursed and repaid by"
  installments |o--o{ payments : "settled by"
  users ||..o{ notifications : "gets"

  users {
    uuid id PK
    varchar full_name
    varchar email UK
    varchar phone_number UK
    bytea nik_encrypted
    char nik_hash UK
    date date_of_birth
    text address
    varchar occupation
    bigint monthly_income
    varchar password_hash
    varchar consent_version
    timestamptz consented_at
    varchar status
    timestamptz phone_verified_at
    timestamptz email_verified_at
    int failed_login_count
    timestamptz locked_until
    timestamptz created_at
    timestamptz updated_at
  }

  user_devices {
    uuid id PK
    uuid user_id FK
    varchar device_id
    varchar platform
    varchar device_name
    boolean biometric_enabled
    text device_public_key
    varchar push_token
    timestamptz last_login_at
    timestamptz created_at
    timestamptz updated_at
  }

  refresh_tokens {
    uuid id PK
    uuid user_id FK
    uuid user_device_id FK
    uuid family_id
    char token_hash UK
    timestamptz expires_at
    timestamptz revoked_at
    uuid replaced_by_id FK
    timestamptz created_at
  }

  otp_verifications {
    uuid id PK
    uuid user_id FK
    varchar identifier
    varchar channel
    varchar purpose
    char code_hash
    int attempt_count
    varchar status
    timestamptz expires_at
    timestamptz verified_at
    timestamptz created_at
  }

  user_kyc {
    uuid id PK
    uuid user_id UK "logical ref to users"
    varchar ktp_object_key
    varchar selfie_object_key
    varchar status
    boolean ocr_nik_match
    boolean dukcapil_match
    boolean liveness_passed
    numeric face_match_score
    varchar rejection_reason
    int attempt_count
    timestamptz submitted_at
    timestamptz verified_at
    timestamptz created_at
    timestamptz updated_at
  }

  loans {
    uuid id PK
    uuid user_id "logical ref to users"
    bigint amount
    int tenor_months
    varchar purpose
    numeric monthly_interest_rate
    bigint admin_fee
    bigint monthly_installment
    bigint total_repayment
    varchar status
    int credit_score
    varchar decision_reason
    varchar decided_by
    varchar bank_code
    bytea bank_account_number_encrypted
    varchar bank_account_name
    uuid idempotency_key
    varchar terms_version
    timestamptz terms_accepted_at
    timestamptz decided_at
    timestamptz disbursed_at
    timestamptz paid_off_at
    timestamptz created_at
    timestamptz updated_at
  }

  loan_status_histories {
    uuid id PK
    uuid loan_id FK
    varchar from_status
    varchar to_status
    varchar reason
    varchar changed_by
    uuid event_id
    timestamptz created_at
  }

  installments {
    uuid id PK
    uuid loan_id "logical ref to loans"
    uuid user_id "logical ref to users"
    int sequence_no
    date due_date
    bigint principal_amount
    bigint interest_amount
    bigint total_amount
    varchar status
    timestamptz paid_at
    timestamptz created_at
    timestamptz updated_at
  }

  payments {
    uuid id PK
    uuid loan_id "logical ref to loans"
    uuid installment_id FK
    uuid user_id "logical ref to users"
    varchar type
    varchar method
    varchar bank_code
    varchar va_number
    bigint amount
    varchar status
    varchar gateway_reference UK
    uuid idempotency_key
    jsonb callback_payload
    timestamptz expires_at
    timestamptz paid_at
    timestamptz created_at
    timestamptz updated_at
  }

  notifications {
    uuid id PK
    uuid user_id "logical ref to users"
    uuid event_id
    varchar type
    varchar channel
    varchar title
    text body
    jsonb data
    varchar status
    varchar provider_reference
    timestamptz sent_at
    timestamptz read_at
    timestamptz created_at
  }

  outbox_events {
    uuid id PK
    varchar aggregate_type
    uuid aggregate_id
    varchar topic
    varchar partition_key
    jsonb payload
    timestamptz created_at
    timestamptz published_at
  }

  processed_events {
    uuid event_id PK
    varchar consumer_group PK
    varchar topic
    timestamptz processed_at
  }
```

## Table ownership

| Schema | Tables |
|---|---|
| `auth` | `users`, `user_devices`, `refresh_tokens`, `otp_verifications` |
| `kyc` | `user_kyc` |
| `loan` | `loans`, `loan_status_histories` |
| `billing` | `installments`, `payments` |
| `notification` | `notifications` |
| `scoring` | no business tables |

`outbox_events` exists in every schema that publishes events, and `processed_events` in every schema that consumes them.

## Loan status

<!-- diagram: diagrams/03-loan-status.mmd -->
```mermaid
stateDiagram-v2
  [*] --> SUBMITTED : POST /loans
  SUBMITTED --> APPROVED : loan.approved
  SUBMITTED --> REJECTED : loan.rejected
  SUBMITTED --> IN_REVIEW : loan.review_required
  IN_REVIEW --> APPROVED : admin approves (loan.approved)
  IN_REVIEW --> REJECTED : admin rejects (loan.rejected)
  APPROVED --> DISBURSED : loan.disbursed
  APPROVED --> REJECTED : disbursement cannot be completed (loan.rejected)
  DISBURSED --> PAID_OFF : payment.received, fully paid
  REJECTED --> [*]
  PAID_OFF --> [*]
```

| Status | Meaning | Blocks a new loan |
|---|---|---|
| `SUBMITTED` | Received, waiting for scoring | Yes |
| `IN_REVIEW` | Waiting for an admin decision | Yes |
| `APPROVED` | Accepted, disbursement in progress | Yes |
| `DISBURSED` | Money sent, being repaid | Yes |
| `REJECTED` | Declined, or approved but impossible to disburse | No |
| `PAID_OFF` | Fully repaid | No |

`APPROVED` to `REJECTED` happens only when disbursement keeps failing after retries: an admin closes the application through `scoring-svc`, which publishes `loan.rejected`.

Every transition is a conditional update (`... WHERE id = $1 AND status = $2`) and writes one `loan_status_histories` row in the same transaction. A transition that is not in the diagram is refused.

## Key constraints

### One active loan per user

```sql
CREATE UNIQUE INDEX uq_loans_one_active ON loans(user_id) WHERE status NOT IN ('REJECTED','PAID_OFF');
```

The application checks eligibility first to give a clear message. The index is what guarantees the rule when two requests arrive at the same time: the second insert fails and is returned as `LOAN_ACTIVE_EXISTS`.

### Loan limits

```sql
ALTER TABLE loans
  ADD CONSTRAINT ck_loans_amount CHECK (amount BETWEEN 1000000 AND 12000000),
  ADD CONSTRAINT ck_loans_tenor  CHECK (tenor_months BETWEEN 1 AND 12),
  ADD CONSTRAINT ck_loans_status CHECK (status IN
    ('SUBMITTED','IN_REVIEW','APPROVED','REJECTED','DISBURSED','PAID_OFF'));
```

These are hard limits. Configuration may narrow them; widening them needs a migration.

### Other unique constraints and indexes

```sql
CREATE UNIQUE INDEX uq_users_email        ON users (lower(email));
CREATE UNIQUE INDEX uq_users_phone        ON users (phone_number);
CREATE UNIQUE INDEX uq_users_nik          ON users (nik_hash);
CREATE UNIQUE INDEX uq_user_devices       ON user_devices (user_id, device_id);
CREATE UNIQUE INDEX uq_biometric_device   ON user_devices (device_id) WHERE biometric_enabled;
CREATE UNIQUE INDEX uq_loans_idempotency  ON loans (user_id, idempotency_key);
CREATE UNIQUE INDEX uq_installments_seq   ON installments (loan_id, sequence_no);
CREATE UNIQUE INDEX uq_payments_idem      ON payments (user_id, idempotency_key);
CREATE UNIQUE INDEX uq_payments_pending   ON payments (installment_id)
  WHERE type = 'REPAYMENT' AND status = 'PENDING';
CREATE UNIQUE INDEX uq_payments_disburse  ON payments (loan_id)
  WHERE type = 'DISBURSEMENT' AND status IN ('PENDING','SUCCESS');
CREATE UNIQUE INDEX uq_notifications_once ON notifications (event_id, user_id, channel);
CREATE INDEX ix_installments_due          ON installments (due_date) WHERE status <> 'PAID';
CREATE INDEX ix_outbox_unpublished        ON outbox_events (created_at) WHERE published_at IS NULL;
```

## Data dictionary

Conventions: primary keys are UUIDv7. Money is `bigint` in whole Rupiah. Times are `timestamptz` in UTC; due dates are calendar dates in Asia/Jakarta. Status columns are `varchar(30)` with a `CHECK` constraint.

### users

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `full_name` | varchar(150) | Name as on KTP |
| `email` | varchar(254) | Unique, case-insensitive |
| `phone_number` | varchar(16) | Unique, E.164 (`+62…`) |
| `nik_encrypted` | bytea | NIK, AES-256-GCM |
| `nik_hash` | char(64) | HMAC-SHA256 of NIK, for uniqueness and lookup |
| `date_of_birth` | date | Must give age 18 or more |
| `address` | text | Domicile address |
| `occupation` | varchar(100) | Used for scoring |
| `monthly_income` | bigint | Used for scoring |
| `password_hash` | varchar(255) | Argon2id. Null until registration is completed |
| `status` | varchar(30) | `PENDING_REGISTRATION`, `ACTIVE`, `SUSPENDED` |
| `consent_version`, `consented_at` | varchar(20), timestamptz | Privacy consent given at registration (UU PDP) |
| `phone_verified_at`, `email_verified_at` | timestamptz | Set by OTP verification |
| `failed_login_count` | int | Reset on successful login |
| `locked_until` | timestamptz | Set for 15 minutes after 5 failed logins |
| `created_at`, `updated_at` | timestamptz | Audit |

### user_devices

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | FK `users.id` |
| `device_id` | varchar(64) | Identifier generated by the app at install |
| `platform` | varchar(10) | `ANDROID`, `IOS` |
| `device_name` | varchar(100) | Shown in security messages |
| `biometric_enabled` | boolean | Biometric login enrolled on this device |
| `device_public_key` | text | PEM public key; null when biometric is off |
| `push_token` | varchar(255) | FCM registration token |
| `last_login_at`, `created_at`, `updated_at` | timestamptz | Audit |

### refresh_tokens

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | FK `users.id` |
| `user_device_id` | uuid | FK `user_devices.id`; the token works only from this device |
| `family_id` | uuid | All tokens rotated from one login |
| `token_hash` | char(64) | SHA-256 of the opaque token |
| `expires_at` | timestamptz | 30 days after issue |
| `revoked_at` | timestamptz | Set on logout, rotation, reuse detection or password reset |
| `replaced_by_id` | uuid | FK to the rotated successor |
| `created_at` | timestamptz | Issue time |

### otp_verifications

Audit record of every OTP. The live code and attempt counter are in Redis with a 5-minute TTL.

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key, returned to the app as `otp_id` |
| `user_id` | uuid | FK `users.id`; null if the identifier matches no account |
| `identifier` | varchar(254) | Phone number or email |
| `channel` | varchar(10) | `SMS`, `WHATSAPP`, `EMAIL` |
| `purpose` | varchar(20) | `REGISTRATION`, `PASSWORD_RESET` |
| `code_hash` | char(64) | HMAC of the 6-digit code |
| `attempt_count` | int | At most 5 |
| `status` | varchar(30) | `PENDING`, `VERIFIED`, `EXPIRED`, `FAILED` |
| `expires_at`, `verified_at`, `created_at` | timestamptz | Lifetime |

### user_kyc

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | One row per user |
| `ktp_object_key`, `selfie_object_key` | varchar(255) | Object storage keys, never public URLs |
| `status` | varchar(30) | `DRAFT` (one document), `SUBMITTED`, `VERIFIED`, `REJECTED`. The API reports `NOT_SUBMITTED` when there is no row |
| `ocr_nik_match` | boolean | NIK read from the KTP equals the registered NIK |
| `dukcapil_match` | boolean | Identity confirmed by Dukcapil |
| `liveness_passed` | boolean | Selfie is from a live person |
| `face_match_score` | numeric(5,2) | Selfie against KTP photo, 0–100 |
| `rejection_reason` | varchar(50) | `KTP_UNREADABLE`, `DATA_MISMATCH`, `FACE_MISMATCH`, `LIVENESS_FAILED` |
| `attempt_count` | int | Submissions; after 3 rejections an admin reviews |
| `submitted_at`, `verified_at`, `created_at`, `updated_at` | timestamptz | Audit |

### loans

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | Borrower |
| `amount` | bigint | Principal |
| `tenor_months` | int | 1–12 |
| `purpose` | varchar(30) | `EDUCATION`, `HEALTH`, `BUSINESS`, `HOUSEHOLD`, `OTHER` |
| `monthly_interest_rate` | numeric(6,5) | Snapshot, for example `0.02000` |
| `admin_fee` | bigint | Snapshot, deducted at disbursement |
| `monthly_installment` | bigint | Regular installment amount |
| `total_repayment` | bigint | Sum of all installments |
| `status` | varchar(30) | See [loan status](#loan-status) |
| `credit_score` | int | From scoring |
| `decision_reason` | varchar(100) | Internal reason code |
| `decided_by` | varchar(50) | `SYSTEM` or admin ID |
| `bank_code` | varchar(10) | Disbursement bank |
| `bank_account_number_encrypted` | bytea | AES-256-GCM |
| `bank_account_name` | varchar(150) | Must match the borrower's name |
| `idempotency_key` | uuid | From the `Idempotency-Key` header |
| `terms_version`, `terms_accepted_at` | varchar(20), timestamptz | Consent evidence |
| `decided_at`, `disbursed_at`, `paid_off_at`, `created_at`, `updated_at` | timestamptz | Lifecycle |

### loan_status_histories

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `loan_id` | uuid | FK `loans.id` |
| `from_status` | varchar(30) | Null for the first row |
| `to_status` | varchar(30) | New status |
| `reason` | varchar(100) | Why |
| `changed_by` | varchar(50) | `SYSTEM`, user ID or admin ID |
| `event_id` | uuid | Event that caused the change, if any |
| `created_at` | timestamptz | When |

### installments

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `loan_id`, `user_id` | uuid | Loan and borrower |
| `sequence_no` | int | 1 to tenor |
| `due_date` | date | Set from the approval date, re-anchored to the disbursement date |
| `principal_amount`, `interest_amount`, `total_amount` | bigint | `total = principal + interest` |
| `status` | varchar(30) | `SCHEDULED` (not yet due), `DUE` (within 3 days), `OVERDUE`, `PAID`, `CANCELLED` |
| `paid_at`, `created_at`, `updated_at` | timestamptz | Lifecycle |

An installment is payable and counted as debt only when its loan has been disbursed.

A daily `billing-svc` job (00:05 Asia/Jakarta) moves installments from `SCHEDULED` to `DUE` and `OVERDUE`, and writes `installment.due` to the outbox 3 days before and on the due date.

### payments

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `loan_id` | uuid | Loan |
| `installment_id` | uuid | FK `installments.id`; null for a disbursement |
| `user_id` | uuid | Borrower |
| `type` | varchar(20) | `DISBURSEMENT`, `REPAYMENT` |
| `method` | varchar(20) | `VIRTUAL_ACCOUNT`, `BANK_TRANSFER` |
| `bank_code` | varchar(10) | VA bank or destination bank |
| `va_number` | varchar(30) | Repayment only |
| `amount` | bigint | Money moved |
| `status` | varchar(30) | `PENDING`, `SUCCESS`, `FAILED`, `EXPIRED` |
| `gateway_reference` | varchar(100) | Unique ID at the gateway; makes webhooks idempotent |
| `idempotency_key` | uuid | From the request; null for a disbursement |
| `callback_payload` | jsonb | Last gateway callback, for reconciliation |
| `expires_at`, `paid_at`, `created_at`, `updated_at` | timestamptz | Lifecycle |

### notifications

One row per recipient, event and channel. The in-app inbox lists the `IN_APP` rows.

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | Recipient |
| `event_id` | uuid | Source event |
| `type` | varchar(30) | Source topic, for example `loan.approved` |
| `channel` | varchar(10) | `IN_APP`, `PUSH`, `EMAIL`, `SMS`, `WHATSAPP` |
| `title`, `body` | varchar(150), text | Rendered message |
| `data` | jsonb | Deep-link data such as `loan_id` |
| `status` | varchar(30) | `PENDING`, `SENT`, `FAILED` |
| `provider_reference` | varchar(100) | ID at the provider |
| `sent_at`, `read_at`, `created_at` | timestamptz | Lifecycle |

### outbox_events

| Column | Type | Description |
|---|---|---|
| `id` | uuid | Primary key, used as `event_id` |
| `aggregate_type` | varchar(30) | `user`, `kyc`, `loan`, `installment`, `payment` |
| `aggregate_id` | uuid | Changed entity |
| `topic` | varchar(100) | Kafka topic |
| `partition_key` | varchar(64) | `loan_id` or `user_id` |
| `payload` | jsonb | Event envelope |
| `created_at` | timestamptz | Written with the business change |
| `published_at` | timestamptz | Null until the relay publishes it |

### processed_events

| Column | Type | Description |
|---|---|---|
| `event_id` | uuid | Part of the primary key |
| `consumer_group` | varchar(50) | Part of the primary key |
| `topic` | varchar(100) | Source topic |
| `processed_at` | timestamptz | When |
