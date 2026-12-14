"""Task 3: the runnable skeleton behind the claims-email assistant design (tasks/task3-design/DESIGN.md).

Each module enforces one of the customer's constraints in code, so a test can prove it:
constraints.py  where a model may run (no public API, EU only) and what the plan costs per month
budget.py       spending stops before the monthly limit, never after
redact.py       personal data is masked before anything is logged
assistant.py    the request path that ties them together and hands off to a person when it must
"""
