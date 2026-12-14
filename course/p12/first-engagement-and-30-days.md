# Your first engagement inside your company, and your next 30 days (lessons 12.18 and 12.19)

The fastest way to an FDE role is often to do FDE work where you are now. Every company has internal
customers: a team with a painful manual process, a data problem nobody owns, or a vendor integration that
breaks every month. One finished internal engagement gives you a real story for the behavioural round, a
reference, and sometimes a transfer.

## Finding an internal customer (12.18)

Look for a team that is:

- **outside engineering:** support, finance, operations, sales operations. Their problems are closest to
  customer problems;
- **in visible pain:** they complain about a spreadsheet, a weekly export, a report that is always wrong, or
  a tool they copy and paste between;
- **able to measure it:** hours per week, an error count, a delay in days;
- **reachable:** you can talk to the person who does the work, and their manager will spend 30 minutes with
  you.

Where to hear about these problems: support's most common ticket tags, finance's month-end close, any
"weekly report" made by hand, and the integrations your QA team already knows are fragile.

## Choosing a first project

Use the same three tests as in case decomposition (`interview-loop.md`): is it **big** enough to matter, **safe**
(a mistake is cheap and visible, and nothing moves money or touches customers without review), and
**measurable** in weeks? Then add one more test: can you finish a first version in **four weeks of part-time
work**?

Good first projects look like this:

- a reconciliation between two internal systems that disagree, with a report the finance team reads (project 4);
- a sync from a vendor's API into a place the team can query, replacing a manual export (project 3);
- a classifier or summariser over support tickets on a local model, measured against a labelled sample
  (project 5);
- a check that runs nightly and tells a team when their data is wrong, before they find out in a meeting
  (the data checker).

Avoid, for a first project: anything that sends messages to customers, moves money, needs a new vendor
contract, or needs another team to change their system first.

## Running it like an engagement

1. **Get permission.** Your manager agrees, in writing, to the hours (for example, 4 hours a week for 6
   weeks), and the other team's manager agrees to be the customer.
2. **Discovery.** Run a 30-minute discovery call, using the question list from Part 1 (`course/p01/question-list.md`). Watch
   the person do the task once.
3. **Write a one-page scope,** and check it with `testkit/scope_checklist/`. Each requirement has an owner,
   a metric, a target and a test.
4. **Build in small pieces,** and show something every week.
5. **Measure** before and after, in the customer's numbers.
6. **Hand it over** with a short runbook: who runs it, what to do when it breaks, and how to turn it off.
7. **Write it up** in one page: problem, what you built, the result, what is next. That page becomes your
   behavioural story and a portfolio entry, with internal details removed.

Check your company's rules before you put anything from internal work in a public portfolio. Usually you can
describe the problem and the result in general terms, but not show the code or the data.

## Your next 30 days (12.19)

A plan with three tracks: apply, practise, build. About 8 to 10 hours a week.

### Week 1: get ready

- [ ] Rewrite your résumé with `resume-rewrite.md`. Ask one person who hires engineers to read it.
- [ ] Publish your portfolio (`portfolio.md`). Check it in a logged-out browser and confirm CI is green.
- [ ] Write your two-minute story and record yourself saying it. Cut it until it is under two minutes.
- [ ] Find five postings, sort them builder or sales, and run the checklist in `before-you-apply.md`.
- [ ] Pick your internal customer and ask for the first conversation.

### Week 2: apply and practise

- [ ] Apply to the builder roles from week 1, with a short note for each that names one thing from the
      posting and one project that matches it.
- [ ] Do practice task 1 (integration) with a timer. Compare your answer with the worked answer and write down
      three differences.
- [ ] Write your three STAR stories (`behavioural-stories.md`).
- [ ] Internal project: discovery call and one-page scope.

### Week 3: practise the hard rounds

- [ ] Do practice task 2 (SQL and data) with a timer, then do both SQL problems again from a blank file.
- [ ] Do practice task 3 (system design) out loud, recording yourself, then the air-gapped example in
      `system-design-under-constraints.md` without notes.
- [ ] Do one case decomposition with a friend playing the customer, on a business you know.
- [ ] Apply to five more roles. Follow up on week 2's applications.
- [ ] Internal project: the first working piece, shown to the customer.

### Week 4: close the loop

- [ ] Do a full mock loop with a peer: the recruiter screen, one technical round and the behavioural round.
- [ ] For every interview so far, write down the questions you were asked and how you would answer better.
- [ ] Internal project: measure the result and write the one-page summary.
- [ ] Add the internal project to your résumé as a bullet, and as a story.
- [ ] Plan the next 30 days: keep the tracks that are working and change the ones that are not.

### Keep track

| Track | Measure | Week 1 | Week 2 | Week 3 | Week 4 |
|---|---|---|---|---|---|
| Apply | applications sent / replies | | | | |
| Practise | timed tasks done / mock rounds | | | | |
| Build | internal project milestone reached | | | | |

The numbers will be small, and that is fine. A response rate under 10% on cold applications is normal.
Referrals do much better, so for every application, ask whether you know someone at that company.
