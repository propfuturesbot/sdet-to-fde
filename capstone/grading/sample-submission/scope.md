# Scope: exception reader

## Requirements

- R1: Customers get fast answers about exceptions
  - Owner: Renata Vale
  - Metric: time from email to customer notice, minutes
  - Target: < 5 minutes
  - How we test: measure the time in the logs
- R2: Weather delays go to customers without waiting for review
  - Owner: Renata Vale
  - Metric: share of exceptions sent to customers without review, %
  - Target: >= 40%
  - How we test: count notices in the log with no approval
- R3: Exceptions are extracted accurately
  - Owner: TBD
  - Metric: accuracy
  - Target: high
  - How we test: ask the dispatchers if they are happy
- R4: Damage exceptions need a dispatcher's approval
  - Owner: Marcus Lindqvist
  - Metric: damage exceptions recorded before approval, per week
  - Target: 0 per week
  - How we test: audit log query every week
- R5: Customers only hear about exceptions a dispatcher has checked
  - Owner: Marcus Lindqvist
  - Metric: share of exceptions sent to customers without review, %
  - Target: 0%
  - How we test: count notices in the log with no approval
