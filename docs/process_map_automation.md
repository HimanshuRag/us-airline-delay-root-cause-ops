# Delay review process map and Power Automate specification

The current-state process is an assumed baseline for a generic airline; the BTS files do not describe any airline's internal process. The future state is a proposal and has not been deployed.

## As-is (assumed)

```mermaid
flowchart LR
    subgraph A[Operations performance analyst]
      S([Month end]) --> B[Download BTS / internal OTP extract]
      B --> C[Build Excel pivot of A14 by carrier and station]
      C --> D[Email slide pack]
    end
    subgraph P[Network planning]
      D --> E[Review network A14 only]
      E --> F[Retime flights after complaints]
    end
    F --> G([End])
```

Assumed pain points to validate: A14 is reported without schedule reliability or cause split, so late-aircraft knock-on and controllable delay are mixed together; turn times are not analysed; chronic flights are found after the fact, often when they are already chronic for a second month.

## To-be process

An editable BPMN 2.0 model with diagram layout is in [to_be_delay_review.bpmn](to_be_delay_review.bpmn) (opens in bpmn.io or Camunda Modeler).

```mermaid
flowchart LR
    subgraph D[Data platform]
      A([Monthly BTS release]) --> B[Download, checksum and DQ-check flights]
      B --> C{Critical checks pass?}
      C -- Yes --> E[Build KPIs, knock-on tables and chronic watchlist]
    end
    subgraph N[Operations performance analyst]
      C -- No --> X[Hold report; log data issue]
      E --> F[Validate watchlist and cause coding]
      F --> G{Schedule change needed?}
    end
    subgraph F2[Power Automate]
      G -- No --> H[Keep on watch; notify station owner]
      G -- Yes --> I[Create schedule-change case with evidence]
      K[Track A14 and chronic status after change] --> Z([Case closed])
    end
    subgraph P[Network planning and station operations]
      I --> J[Retime flight or add turn buffer]
      J --> K
    end
```

## Power Automate flow specification

**Flow 1: Watchlist review and case creation** (cloud flow, triggered when `proposed_chronic_watchlist.csv` is refreshed in SharePoint)

| Step | Action | Detail |
|---|---|---|
| 1 | Trigger | "When a file is created or modified" in `/OTP/outputs/tables/`, file name equals `proposed_chronic_watchlist.csv` |
| 2 | Guard | Read `dq_checks.csv`; if any row has `severity = fail` and `failing_rows > 0`, post to the analyst Teams channel and terminate (status: Cancelled) |
| 3 | Parse | Parse CSV rows into an array (carrier, flight_number, origin, dest, scheduled, late30_pct, chronic_previous_month) |
| 4 | Upsert | For each row, look up the SharePoint list "Chronic Flight Review" by key `carrier-flight_number-origin-dest-month`; create an item only if none exists (idempotent re-runs) |
| 5 | Priority | Set priority = High if `chronic_previous_month = true` or `late30_pct >= 80`, else Normal |
| 6 | Approval | Start an approval for the analyst: "Schedule change needed?" with the row and a dashboard deep link |
| 7a | Yes | Create a case in the planning tracker (Planner / Jira) with the evidence pack link; assign to network planning; due before the next schedule load |
| 7b | No | Set status "Watch" and email the origin station manager |
| 8 | Follow-up | Monthly: when the next watchlist arrives, update each open case with the new late30_pct and chronic status; close cases that are not chronic for two months |

**Flow 2: Data-quality alert** (scheduled daily after the pipeline): if `late arrival where cause minutes differ from arrival delay by > 1 min` exceeds 0.1% of late arrivals, or any `fail` check is non-zero, post the check table to Teams and create a data ticket.

**Non-functional:** service account with read access to the output folder only; no passenger data; run history retained 28 days; every case stores the source file name and refresh timestamp.

## Turn-buffer pilot (proposed)

- **Population:** operated turns scheduled at 45 minutes or less. Baseline next-leg D15 is 32.28% (see `pilot_sample_size.csv`).
- **Design:** randomise eligible rotations (not individual flights) into control and treatment; treatment adds 10 minutes to the scheduled turn at the chosen airport. Keep the first leg of the day unchanged.
- **Primary metric:** next-leg D15. **Guardrails:** aircraft utilisation (block hours per day), completion factor, first-leg A14.
- **Size:** 3,202 turns per arm to detect a 10% relative reduction (32.28% to 29.05%) at 5% two-sided significance and 80% power. The network schedules about 4,500 such turns a day, so one carrier can reach the sample within weeks; rotations should be randomised by week to reduce weather and day-of-week effects.
