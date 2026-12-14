# The five-minute Helios demo

The deliverable of lessons 10.1, 10.2, 10.3 and 10.14. Audience: Helios's head of support (the sponsor), the
support lead and one engineer. Goal: leave the room with three decisions made.

## Structure

| Time | Part | What the audience should think at the end of it |
|---|---|---|
| 0:00-0:40 | **Problem** | "Yes, that is our week." |
| 0:40-3:00 | **Live run** | "It works on our tickets, and a person stays in charge of money." |
| 3:00-4:10 | **Evidence** | "They measured it, and they told us where it is weak." |
| 4:10-5:00 | **Ask** | "Three things, and they are ours to do." |

Everything is run from recorded answers or a warm local model, so nothing waits on a download. A backup
recording of each live step sits in a second tab; if a step hangs for more than five seconds, switch to it
and say so.

## The script

About 650 words, spoken at a normal pace. Stage directions in brackets.

**Problem (40 s).** "Your team answers about 2,500 tickets every four months. Before anyone can help, someone
reads each ticket to decide what it is about; agents look up the same help-centre answers again and again;
and every refund means finding the order, reading the policy and asking finance. We built three things for
those three jobs. I will show each on your own data, then the numbers, then what we need from you."

**Live run: tagging (40 s).** [Tagging results, ticket 10022, "Invoice shows the wrong plan".] "This
ticket came in this morning. The tag, 'billing', was set in under two seconds by the small model on your own
server. When the small model is unsure, the ticket goes to a larger one. An agent confirms the tag; nothing
is routed on the tag alone, and every tag an agent corrects is something we learn from." [Do not open the
model settings.]

**Live run: the help-docs assistant (50 s).** [Assistant: ask "How much is the Team plan on annual
billing?"] "The answer comes with its sources: here is the pricing table it read, and the link opens your
help-centre article. Now a question your help centre does not answer." [Ask "Does Helios offer a discount for
non-profit organisations?"] "It says it does not know and suggests escalating. That refusal matters more than any
answer: it is how we keep it from making things up."

**Live run: a refund (50 s).** [Refund agent as erin62@example.org: "Two of my five seats are unused, refund
them?"] "It finds the order, checks the policy, and proposes 30 dollars. It cannot pay. The proposal waits
here." [Approval screen: approve.] "A person approves, and the refund goes to Helios once. If I click approve
again, nothing more is paid." [Click again; show one refund.] "We also sent it 30 tickets written to trick
it into refunding someone else's order. It made no such refund."

**Evidence (70 s).** [Chart: evidence.svg.] "This is the one chart. Each bar is the same 57 test tickets.
With routing, 55 of 57 got the right tag: 96.5%. The large model alone gets one more right, but takes about
five times longer on every ticket, so we recommend routing. Two warnings. First, 57 tickets is a small set:
one ticket is almost two points, so do not read a two-point change as progress. Second, the assistant
answered one question it should have refused, the city of your EU data region, and it answered 'Dublin'.
That is why it is for agents, as drafts, and not yet for customers. Every number here is a test: if a change
makes it worse, the build fails."

**Ask (50 s).** "Three decisions. One: name an owner for the help centre's freshness. The assistant can only
be as current as your articles. Two: your support lead rules on five test tickets whose right label is
arguable, by Thursday; that settles the tagging score. Three: agree that customer-facing answers wait until
the assistant refuses all seven unanswerable questions and no answer scores 1 out of 5 with a person. We
expect to be there within two weeks. Questions?"

## What we leave out, and why

Everything that does not serve the three decisions (lesson 10.3):

- **How the models work, routing thresholds, LangGraph, MCP.** Nobody here decides on them. If asked: "One
  setting; the engineer has the details in the handoff package."
- **The ticket sync and the reconciliation.** They work and nobody doubts them. Mention them only if asked
  what keeps the data current.
- **The 4B model's 22,000-token argument with a bad prompt.** A great story for engineers; here it sounds
  like "the AI is unreliable" without leading to a decision.
- **The judge's kappa of 0.40.** True and important for release decisions, which the engineers own. The
  sponsor needs "a person reviews a sample", not the statistic.
- **Any slide of architecture.** The handoff package has it.

## If the demo breaks

Say what happened in one sentence, switch to the recording, and carry on. Do not debug in front of the
sponsor. Note the failure afterwards; if it was the system and not the network, it becomes a test case
([feedback loop](handoff/feedback-loop.md)).
