# 01 — High Level Architecture

## Overview

<!-- diagram: diagrams/01-architecture.mmd -->
```mermaid
flowchart TB
  app["Mobile App (Flutter)"]
  gw["API Gateway<br/>TLS, JWT validation,<br/>rate limit (Redis)"]
  app -->|HTTPS| gw

  subgraph services["Microservices (Go)"]
    auth["auth-svc<br/>Auth & User"]
    kyc["kyc-svc<br/>KYC"]
    loan["loan-svc<br/>Loan"]
    score["scoring-svc<br/>Scoring"]
    bill["billing-svc<br/>Billing"]
    notif["notification-svc<br/>Notification"]
  end

  gw --> auth & kyc & loan & bill & notif

  kafka{{"Kafka (KRaft)<br/>domain events"}}
  auth & kyc & loan & score & bill & notif <--> kafka

  subgraph data["Data layer, used by the services"]
    pg[("PostgreSQL<br/>schema per service")]
    redis[("Redis<br/>OTP, rate limit, cache")]
    s3[("S3 object storage<br/>encrypted KTP and selfie")]
  end

  subgraph ext["External services"]
    ekyc["e-KYC / Dukcapil<br/>(kyc-svc)"]
    bureau["Credit bureau<br/>(scoring-svc)"]
    pay["Payment gateway<br/>(billing-svc)"]
    msg["Email, SMS / WhatsApp, FCM<br/>(notification-svc)"]
  end

  kafka ~~~ pg
  pg ~~~ ekyc
  kyc --> s3
  auth --> redis
  kyc --> ekyc
  score --> bureau
  bill <-->|API and webhook| pay
  notif --> msg
  msg -.->|push| app
```

The payment gateway webhook enters through the API Gateway like any other request.

### Internal synchronous calls

State changes that other services react to travel through Kafka. A synchronous call (gRPC over mTLS) is used only where the caller needs an answer now.

| Caller | Callee | Purpose |
|---|---|---|
| `auth-svc` | `notification-svc` | Send an OTP (never put on Kafka) |
| `loan-svc` | `kyc-svc` | KYC status for eligibility |
| `loan-svc` | `billing-svc` | Balances and next due date for the dashboard; bank account inquiry |
| `loan-svc` | `auth-svc` | Borrower's name, to match the bank account holder |
| `auth-svc` | `kyc-svc` | KYC status before identity data may be edited |
| `billing-svc` | `loan-svc` | Loan terms and bank account for schedule and disbursement |
| `kyc-svc` | `auth-svc` | NIK and personal data to verify |
| `scoring-svc` | `auth-svc` | Applicant data for scoring |
| `notification-svc` | `auth-svc` | Email, phone number and push tokens |

## Services

| Service | Responsibility | Owns (tables) |
|---|---|---|
| API Gateway | TLS termination, JWT signature and expiry check, rate limiting, routing, request ID | — |
| `auth-svc` | Registration, OTP, login, biometric device keys, tokens, user profile, push tokens | `users`, `user_devices`, `refresh_tokens`, `otp_verifications` |
| `kyc-svc` | KTP and selfie upload, e-KYC verification, KYC status | `user_kyc` |
| `loan-svc` | Eligibility, simulation, application, loan lifecycle, dashboard summary | `loans`, `loan_status_histories` |
| `scoring-svc` | Credit decision: approve, reject or send to manual review | no business tables |
| `billing-svc` | Disbursement, installment schedule, virtual accounts, payment webhook, due reminders | `installments`, `payments` |
| `notification-svc` | Email, SMS/WhatsApp, push, in-app inbox | `notifications` |

Every service that publishes events also has an `outbox_events` table, and every service that consumes events has a `processed_events` table, in its own schema.

The gateway validates the token. Each service still checks that the caller owns the resource it asks for.

## Technology

| Area | Choice |
|---|---|
| Mobile | Flutter (Android and iOS) |
| Backend | Go, REST (OpenAPI) at the edge, gRPC between services |
| Database | PostgreSQL |
| Cache | Redis: live OTP codes, rate-limit counters, biometric challenges, current registration and reset token IDs, idempotency response cache |
| Files | S3-compatible object storage |
| Messaging | Apache Kafka in KRaft mode |

### Database: schema per service

One highly available PostgreSQL cluster, with **one schema and one database role per service**.

| Option | For | Against |
|---|---|---|
| **Schema per service** (chosen) | One cluster to run, back up and monitor; fits the starting load; roles still stop a service from touching another's tables | Shared failure domain and shared capacity |
| Database per service | Strong isolation, independent scaling and upgrades | Much more operational work and cost for this scale |

Rules that keep a later split cheap:

- No cross-schema joins or foreign keys. References such as `loans.user_id` are logical.
- A service gets another service's data through its API or its events.

## Messaging (Kafka)

Three brokers in KRaft mode, replication factor 3, `min.insync.replicas=2`, producers with `acks=all` and idempotence on.

### Topics

| Topic | Producer | Partition key | Consumer groups | Purpose |
|---|---|---|---|---|
| `user.registered` | `auth-svc` | `user_id` | `notification-svc` | Welcome message |
| `kyc.submitted` | `kyc-svc` | `user_id` | `kyc-svc` | Start asynchronous e-KYC verification |
| `kyc.verified` | `kyc-svc` | `user_id` | `notification-svc` | KYC passed |
| `kyc.rejected` | `kyc-svc` | `user_id` | `notification-svc` | KYC failed, user must resubmit |
| `loan.submitted` | `loan-svc` | `loan_id` | `scoring-svc` | Request a credit decision |
| `loan.review_required` | `scoring-svc` | `loan_id` | `loan-svc` | Move the loan to `IN_REVIEW` |
| `loan.approved` | `scoring-svc` | `loan_id` | `loan-svc`, `billing-svc`, `notification-svc` | Update status, build schedule and disburse, notify |
| `loan.rejected` | `scoring-svc` | `loan_id` | `loan-svc`, `billing-svc`, `notification-svc` | Update status, cancel any schedule, notify |
| `loan.disbursed` | `billing-svc` | `loan_id` | `loan-svc`, `notification-svc` | Money sent |
| `installment.due` | `billing-svc` | `loan_id` | `notification-svc` | Reminder 3 days before and on the due date |
| `payment.received` | `billing-svc` | `loan_id` | `loan-svc`, `notification-svc` | Payment settled; `loan-svc` closes the loan when fully paid |

The partition key keeps all events of one loan (or one user) in order **within a topic**. There is no ordering **across** topics, so consumers only apply a change when the current status allows it (see the [state diagram](03-erd.md#loan-status)) and retry otherwise.

### Event envelope

```json
{
  "event_id": "0192f0c1-7b1e-7c44-9a53-2f1b0c9d8e11",
  "event_type": "loan.submitted",
  "version": 1,
  "occurred_at": "2026-12-14T09:30:00Z",
  "aggregate_id": "0192f0c1-6a00-7d10-8c2e-9b7a5e4d3c21",
  "data": {
    "loan_id": "0192f0c1-6a00-7d10-8c2e-9b7a5e4d3c21",
    "user_id": "0192e111-1111-7222-8333-944445555666",
    "amount": 6000000,
    "tenor_months": 6
  }
}
```

Events carry identifiers and non-sensitive facts only. NIK, contacts and bank account numbers are fetched from the owning service when needed.

Decision events (`loan.approved`, `loan.rejected`, `loan.review_required`) also carry `credit_score`, `decision_reason` and `decided_by`, which `loan-svc` stores on the loan.

### Ordering across topics

| Risk | Guard |
|---|---|
| `loan.disbursed` reaches `loan-svc` before `loan.approved` | It applies only to an `APPROVED` loan, otherwise the message is retried |
| A delayed `loan.approved` reaches `billing-svc` after `loan.rejected` | `billing-svc` reads the loan from `loan-svc` before disbursing and skips a `REJECTED` one |

### Delivery guarantees

<!-- diagram: diagrams/01-event-flow.mmd -->
```mermaid
flowchart LR
  subgraph producer["Producer service"]
    api["Business logic"]
    subgraph db["PostgreSQL schema"]
      biz[("business tables")]
      outbox[("outbox_events")]
    end
    relay["Outbox relay"]
  end

  topic{{"topic"}}
  retry{{"topic.retry"}}
  dlq{{"topic.dlq"}}

  subgraph consumer["Consumer service"]
    handler["Handler"]
    done[("processed_events")]
  end

  api -->|one transaction| biz
  api -->|one transaction| outbox
  outbox -->|unpublished rows| relay
  relay -->|publish with partition key| topic
  topic --> handler
  handler -->|same transaction as side effect| done
  handler -->|transient error| retry
  retry -->|after backoff| handler
  handler -->|poison or retries exhausted| dlq
```

| Mechanism | Design |
|---|---|
| Transactional outbox | The business change and the `outbox_events` row are written in one database transaction, so an event exists if and only if the change committed |
| Relay | A Go worker polls unpublished rows and publishes them. One active relay per schema (advisory lock) preserves order. Debezium (change data capture) can replace it if throughput requires |
| Idempotent consumer | `processed_events` has primary key (`event_id`, `consumer_group`). A duplicate delivery is skipped |
| External side effects | Calls to e-KYC, payment gateway and message providers cannot join the database transaction. They send a stable reference (loan ID or event ID) so a repeat is detected |
| Retry | Transient failures go to `<topic>.retry` with attempt count, next-attempt time and target consumer group; exponential backoff, at most 5 attempts. Other groups ignore the message |
| Dead letter | Invalid payloads and exhausted retries go to `<topic>.dlq`, which raises an alert and can be replayed |

Delivery is at least once. Idempotency makes the effect happen once.

## External integrations

| Integration | Used by | Style | If unavailable |
|---|---|---|---|
| e-KYC / Dukcapil | `kyc-svc` | Sync HTTP from an async worker | Retry with backoff; status stays `SUBMITTED` |
| Credit bureau | `scoring-svc` | Sync HTTP from an async worker | Retry, then manual review (`IN_REVIEW`) |
| Email provider | `notification-svc` | HTTP API | Retry; SMS/WhatsApp and push are independent |
| SMS / WhatsApp gateway | `notification-svc` | HTTP API | Fall back from WhatsApp to SMS |
| FCM | `notification-svc` | HTTP API | App falls back to polling |
| Payment gateway | `billing-svc` | HTTP API and signed webhook | Retry disbursement; show "try again" for new virtual accounts |

## Security

### Biometric login

Biometrics are verified **on the device only**. Fingerprint and face data never leave the phone and are never sent to the server.

| Step | What happens |
|---|---|
| Enrolment | The app creates an EC P-256 key pair in Android Keystore or iOS Secure Enclave, usable only after biometric authentication. Only the **public key** goes to the server (`user_devices.device_public_key`) |
| Login | The server issues a single-use challenge. The user's biometric unlocks the private key, the app signs the challenge, the server verifies the signature and issues tokens |
| Token storage | The device-bound refresh token is kept in Keystore-protected storage / iOS Keychain, readable only after biometric authentication |
| Revocation | Disabling biometrics or resetting the password removes the public key and revokes refresh tokens. A change in enrolled fingerprints or faces invalidates the key |

### Controls

| Area | Control |
|---|---|
| Transport | TLS 1.2+ at the edge, certificate pinning in the app, mTLS between services |
| Tokens | Access token: JWT (RS256/ES256), 15 minutes. Refresh token: opaque, 30 days, stored hashed, rotated on every use; reuse revokes the whole token family |
| Passwords and OTP | Argon2id for passwords. OTP codes stored hashed, 5-minute lifetime, at most 5 attempts |
| Sensitive data | NIK and bank account numbers encrypted at rest (AES-256-GCM, keys in a KMS). NIK lookup uses a keyed hash. Masked in logs and API responses |
| KTP and selfie | Private bucket, server-side encryption, no public access. Read only through pre-signed URLs that expire in 5 minutes, and every read is audited |
| Webhooks | HMAC signature, timestamp window, idempotent by gateway reference |
| Abuse | Rate limits per IP, user and phone number; login lockout; OTP send cooldown |
| Compliance | OJK rules for LPBBTI and UU PDP (Law 27/2022): explicit consent, purpose limitation, data minimisation, retention schedule, data-subject requests, breach notification |

## Non-functional

| Area | Design |
|---|---|
| Scalability | Services are stateless and scale horizontally. Kafka partitions (start with 6 per topic) cap the consumers per group. PostgreSQL read replicas for read-heavy queries |
| Availability | At least 2 replicas per service across zones; Kafka 3 brokers; PostgreSQL primary with synchronous standby |
| Resilience | Timeouts, retries with backoff and circuit breakers on every remote call. Eligibility fails closed: if KYC status cannot be read, no loan is accepted |
| Performance targets | API p95 under 500 ms; automatic credit decision p95 under 1 minute |
| Logging | Structured JSON with `request_id` and `trace_id`, no personal data |
| Metrics | Prometheus and Grafana: request rate, errors, latency, consumer lag, DLQ size, outbox backlog, approval rate |
| Tracing | OpenTelemetry, trace context propagated through Kafka headers |
| Deployment | Containers on Kubernetes, rolling updates, database migrations in the pipeline, secrets from a secret manager |
| Recovery | Point-in-time recovery for PostgreSQL (target RPO 5 minutes, RTO 1 hour) |
