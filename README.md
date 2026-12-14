# Loan App — Design Documents

Solution design for a mobile online-lending application for PT. XYZ. Users register with personal data, a selfie and their KTP, log in with a password or biometrics, borrow up to **Rp 12,000,000** for **1 to 12 months**, and repay monthly. One loan at a time.

## Architecture at a glance

<!-- diagram: diagrams/00-overview.mmd -->
```mermaid
flowchart LR
  app["Mobile App<br/>(Flutter)"] -->|HTTPS| gw["API Gateway"]
  gw --> svc["Go microservices<br/>auth, KYC, loan,<br/>scoring, billing,<br/>notification"]
  svc --> pg[("PostgreSQL")]
  svc --> redis[("Redis")]
  svc --> s3[("Object storage")]
  svc <-->|outbox and events| kafka{{"Kafka"}}
  svc <--> ext["e-KYC, credit bureau,<br/>payment gateway,<br/>email, SMS/WA, FCM"]
```

Full version: [01 — High Level Architecture](docs/01-architecture.md).

## Contents

| # | Document | Content | Task in the brief |
|---|---|---|---|
| 00 | [Assumptions](docs/00-assumptions.md) | Gaps in the requirements and how they are filled | — |
| 01 | [Architecture](docs/01-architecture.md) | Services, data stores, Kafka topics, security, non-functional | 1. High level design |
| 02 | [Screen flow](docs/02-screen-flow.md) | Navigation, conditional branches, screen IDs | 2. Screen flow |
| 03 | [Data model](docs/03-erd.md) | ERD, loan state machine, constraints, data dictionary | 2. ERD |
| 04 | [API design](docs/04-api-design.md) | Conventions, endpoints, errors, sequence and activity diagrams | 3. Detail design API |
| — | [OpenAPI 3.0](api/openapi.yaml) | Machine-readable API contract | 3. Detail design API |
| 05 | [Screen behavior](docs/05-screen-behavior.md) | Fields, validation, states and actions per screen | 4. Screen behavior |

Suggested reading order: 00 → 01 → 02 → 03 → 04 → 05.

## Key design decisions

| Decision | Why | Trade-off |
|---|---|---|
| **Kafka with a transactional outbox** | A loan and its `loan.submitted` event are committed together, so neither can exist without the other | A relay to run; delivery is at least once, so every consumer is idempotent |
| **Asynchronous scoring** (`202 Accepted`) | Credit bureau latency or outage never blocks the user request | The app follows the result by push, with polling as fallback |
| **Partial unique index** for one active loan | The database guarantees the rule even with concurrent requests | The list of closed statuses lives in the index |
| **Device-bound biometric login** | Biometric data never leaves the phone; the server only holds a public key | New devices need a password login and a new enrolment |
| **Schema per service** in one PostgreSQL cluster | Clear ownership at low operating cost, with a path to split later | Shared failure domain |
| **Flat interest, copied onto each loan** | Easy for users to understand; a later rate change does not touch existing loans | Higher effective rate than it looks; disclosure needs compliance review |
| **Idempotency keys** on apply and pay | A retry on a bad network creates nothing twice | Keys and responses must be stored |

## Additions beyond the brief

The brief lists minimum topics and endpoints. The flows needed these as well:

| Added | Reason |
|---|---|
| Topic `kyc.rejected` | A failed verification must reach the user |
| Topic `loan.review_required` | Manual-review fallback needs to move a loan to `IN_REVIEW` |
| `POST /auth/password`, `POST /auth/password/reset` | Set the first password; finish the forgot-password flow |
| `DELETE /auth/biometric/{device_id}` | Disable biometric login |
| `PATCH /me` | Fix a typo or data mismatch instead of a dead end |
| `GET /payments/{id}`, `PATCH /notifications/{id}/read` | Payment status on screen; read state in the inbox |

## Validating

Diagrams render directly on GitHub. Their sources are in [`diagrams/`](diagrams/).

**OpenAPI only** (Node.js 20+):

```bash
npx @redocly/cli@2 lint api/openapi.yaml
```

To read it as a page, run `npx @redocly/cli@2 build-docs api/openapi.yaml -o .build/api.html`, or paste the file into <https://editor.swagger.io>.

**Everything** (also needs Python 3 and Chrome or Chromium for Mermaid):

```bash
./scripts/validate.sh
```

If Chromium stops with `No usable sandbox` (Ubuntu 23.10 and later), point `PUPPETEER_CONFIG` to a JSON file containing `{"args": ["--no-sandbox"]}`.

It checks that the diagrams in the documents match `diagrams/*.mmd`, that endpoints, error codes, topics, screen IDs and links agree across documents, that every diagram renders, and that the OpenAPI file is valid. After editing a `.mmd` file, run `python3 scripts/diagrams.py sync`.
