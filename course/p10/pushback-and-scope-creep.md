# Pushback and scope creep: answers backed by evidence

The deliverable of lessons 10.6 and 10.7. Each answer follows the same shape: say what is true in their
worry, show the number, offer the next step. Never defend with an opinion when a test result exists; when it
does not exist, say so and offer to measure.

## Pushback

**"96.5% means one ticket in thirty is wrong. Why should agents trust it?"**
They should not trust it blindly, and we did not design it that way. An agent confirms every tag; nothing is
routed or closed on the tag alone. The two misses in the test set (t10568, t90003) are tickets where the
subject line points one way and the body another; one of them is arguably right either way. If agents
correct more than three tags on one topic in a week, it goes on the weekly review.
Evidence: [eval report](handoff/eval-report.md), [evidence page](handoff/evidence.md).

**"Your test set is only 57 tickets. That proves nothing."**
It proves less than a bigger one, and we say so in the report: one ticket is 1.8 points, so we treat any
change under about 4 points as noise. What 57 tickets does prove: all eight topics and five languages work,
and it caught a real bug, a prompt that sent every non-English ticket to a label that does not exist
(80.7% overall, 25-40% in some languages). Growing the set is the first job of the feedback loop: every
corrected tag from production is a candidate case.

**"The larger model scores higher. Why not just use it?"**
It gets one more ticket right of 57 (98.2% against 96.5%), which is within the noise, and it is about five
times slower on every ticket (12.4 s against 2.6 s at the median). Routing gets within two points at a
third of the tickets answered in under three seconds. If a slower backlog run is acceptable to you, switching
is one setting, and we can show you the per-ticket difference first.

**"The automatic judge says the assistant scores 4.3 out of 5. Why not ship it to customers?"**
Because the judge agrees with your own reviewers only 57% of the time and once gave 5 out of 5 to an answer
that began with the wrong policy. We use it to watch trends between releases, not to decide releases. The
release decision rests on checks that do not need a judge: 6 of 7 unanswerable questions refused, where the
bar for customers is 7 of 7. Evidence: [go / no-go](../p06/go-no-go.md).

**"A competitor's bot answers customers already. We are behind."**
Possibly. We cannot measure their bot; we can measure ours, and ours still gives one confident wrong answer
with sources attached, which is worse than no answer for a customer. The gap to the customer bar is one
question and one review score, and we expect to close it in two weeks. Going early risks the trust that makes
customers use it at all.

## Scope creep: "yes, later, with a cost attached"

**"Can it also tag sentiment and urgency while it is at it?"**
Yes, after the handoff. It is a new label set, so it needs its own test cases (about 60 tickets labelled by
your team, half a day), a new prompt, and a re-run of the tagging eval to show topic accuracy did not drop.
About three days in all. Until it has its own test set, adding it would mean shipping a number we cannot
defend.

**"Can the assistant also answer in Spanish and German?"**
Yes, later. The help centre is in English, so the assistant would translate on the fly; that needs a test set
of questions in each language (the 43 questions translated and checked by a native speaker) and a groundedness
check across languages. About a week. We would start with the language that has the most tickets.

**"Can the refund agent also cancel subscriptions?"**
Not in this phase, and not without the same controls. Cancelling is a new write action: it would start in
the human-only list, with an owner check, a policy check in code, an approval step, an idempotency key and its
own injection cases. About two weeks, most of it testing. We would rather finish the refund pilot first and
use its rejection data to decide.

**"Can we have a dashboard of all this?"**
Yes, and it is small if it reads what already exists: the weekly status file, the eval results and the
feedback file. Half a day for a first version. It goes after the three decisions in the
[executive brief](executive-brief.md), because a dashboard does not change any of them.

## What every answer had in common

A number from a test we can rerun, a limit we already wrote down, and a next step with a size. When we did
not have the number (sentiment accuracy, Spanish answers), the answer was the cost of getting it, not a guess.
