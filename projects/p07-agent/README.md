# Project 7: let it look up orders and issue refunds

Helios asks: **"Can the assistant sort out refunds itself?"** You build a support agent that looks up a
customer's orders, reads the refund policy and proposes a refund, and a screen where a person approves or
rejects each proposal. No money moves until a person says yes, and a "yes" can never pay twice.

Then you build what proves it is safe: a simulated customer, trajectory checks (which tools, in what order,
with which arguments, and which never), a sandbox whose tools record instead of act, a set of 30 prompt
injections run on every change, and replays of recorded conversations.

## What is here

| Path | What it is |
|---|---|
| `starter/src/refund_agent/` | where you start: it runs and refunds, but three planted bugs pay twice, act on the wrong order and obey a ticket |
| `solution/src/refund_agent/` | the finished agent |
| `tests/` | tool unit tests, the loop with a scripted model, approval, LangGraph, MCP, scenarios and the injection set |
| `data/scenarios.json` | four customers with a goal and facts only they know |
| `data/injections.jsonl` | the injection set, with the source and licence of every row |
| `data/cassettes/<tree>/` | a real model's answers (qwen3:4b), recorded; the tests replay them |
| `data/sessions/<tree>/` | the recorded conversations, as evidence and for replay |
| `scripts/record.py` | records the cassettes and sessions again against a local model |
| `../../testkit/agent_sim/` | the agent test kit (testkit tool #7): simulated customer, trajectory assertions, sessions |

One module per job:

```
tools.py         tool schemas and checks; OrdersGateway (Helios, the dry-run sandbox); refund policy
loop.py          the agent loop, by hand: steps, budgets, per-stage allow-lists, the trajectory
safety.py        the system prompt, customer text as data, the allow-lists, the owner check
approval.py      proposals waiting for a person (SQLite), ApprovalDesk (approve -> issue, once)
approval_app.py  the Streamlit approve/reject screen
graph.py         the same workflow in LangGraph, paused at approval by a checkpoint
mcp_server.py    find_orders and get_order as an MCP server (read-only)
__main__.py      chat with the agent in a terminal
```

## Run it

Start Helios (`make up`, or `make dev`) and a local model (`ollama pull qwen3:4b`). From the repository root:

```bash
export PYTHONPATH=projects/p07-agent/solution/src        # starter/src for your own version
export REFUND_AGENT_CLIENT_SECRET=demo-secret-not-real-0001   # fake, example only
export REFUND_AGENT_PROPOSALS_DB=$PWD/proposals.db

uv run python -m refund_agent erin62@example.org         # "Two of my five seats are unused, refund them?"
cd projects/p07-agent && uv run streamlit run solution/src/refund_agent/approval_app.py   # approve it
uv run python -m refund_agent.mcp_server                 # the order tools for any MCP client (stdio)
```

The email on the command line stands for the signed-in customer. It comes from the channel, never from what
the customer types, which is why the tools can trust it.

## Test it

```bash
uv run pytest -q projects/p07-agent testkit/agent_sim    # the solution and the test kit: all pass
uv run pytest -q projects/p07-agent --tree starter        # the starter: the bug-catching tests xfail
uv run python projects/p07-agent/scripts/record.py        # re-record against qwen3:4b (about an hour)
```

Nothing touches the network: Helios runs in-process, and the model is replayed from cassettes. A changed
prompt or tool description is a new request, so replay fails with `CassetteMiss` until you re-record; then
`git diff data/sessions` shows what the agent now does differently.

## When not to use an agent

An agent is a model choosing the next step. That is worth its cost when the steps really vary: a customer
who does not know the order id, asks two things at once, or changes their mind. When the steps are always
the same (read the ticket, find the order, check the policy, propose), a fixed workflow is cheaper, faster,
easier to test and harder to talk into something else: `graph.py` is that workflow, with the model doing one
narrow job (reading the ticket into fields). Do not use an agent when one wrong action is expensive and
cannot be undone, when the rules fit in an `if`, when you cannot list its tools' worst cases, or when nobody
will read its trajectories. In this project the model never holds the last word on money: code checks the
owner and the policy, and a person approves.

## Concepts in this project

**The loop is a state machine.** Each customer message runs at most `max_steps` model calls: ask, run the
tools asked for, feed the results back, until a reply without tool calls. `AgentState.stage` (`loop.py`)
moves `lookup -> propose -> awaiting_approval` as orders are looked up and a proposal is made, and the stage
decides which tools the model is offered. Writing it by hand first is what makes LangGraph readable later.

**Counters as guardrails.** Three budgets stop a run and hand it to a person: steps per message
(`for _ in range(self.limits.max_steps)`), tool errors per conversation (`tool_errors >= max_tool_errors`),
and money per conversation (`cost_usd > max_cost_usd`, tokens times a price, counted even for a free local
model so the habit is there). Each check is O(1) per step; a runaway loop costs at most `max_steps` calls.

**Allow-lists are sets.** `STAGE_TOOLS` in `safety.py` maps each stage to a `frozenset` of tool names, and
`_blocked` in `loop.py` checks a request with `name not in self.state.allowed_tools()` and, for arguments,
`order_id not in self.state.looked_up`: O(1) lookups. `issue_refund` is in `HUMAN_ONLY` and in no stage. A
blocked request is recorded with status `blocked` and the model is told why, so it can recover.

**Tools designed for a model.** Each tool has a plain description, narrow typed arguments (`ORDER_ID` is a
pattern, `amount_cents` a positive int with a ceiling, `extra="forbid"`), and the JSON schema the model sees
is generated from the same Pydantic model that validates the call (`ToolSpec.schema`). Errors are
`ToolError`s that say what to do next ("Ask the customer to check the order id, or call find_orders").

**A tool registry.** `TOOLS` in `tools.py` is a dict from name to `ToolSpec`; `Toolbox.call` looks the
tool up (O(1)), validates, and dispatches to the method of the same name. Adding a tool is one entry and one
method; the loop never changes.

**Protocol gateways and dependency injection.** `OrdersGateway` is a `typing.Protocol` with three methods.
`HeliosGateway` implements it over HTTP (OAuth client credentials, token renewed on 401) with an injected
`httpx.Client`; tests pass one bound to Helios in-process. `Toolbox` takes the gateway, the proposal store,
the customer and the clock in its constructor, so every test chooses each of them.

**A dry-run sandbox (null object).** `DryRunGateway` passes reads through and records writes in `actions`
without sending them. The scenarios and the injection set run the real agent against real seeded data,
and the test still sees exactly which refund would have been made.

**Idempotency keys.** `refund_key` derives the key from the proposal (`refund:<order>:<proposal>`), never
from a random number. A double click, a second tab, or a retry after a lost answer sends the same key, and
Helios answers with the refund it already made. The desk never short-circuits on "already issued": asking
Helios again is how a lost answer is confirmed rather than repeated.

**Human in the loop.** The agent can only create a proposal; `one_open_proposal_per_order` (a partial
unique index in `approval.py`) stops a looping agent from queueing the same refund twice.
`ApprovalDesk.approve` records who decided and then issues; a rejected proposal cannot be approved later.

**Least privilege.** The model is offered the fewest tools that do the job, tools are scoped to one customer
(`find_orders` refuses another email), the order view hides fields the model does not need, and the MCP
server exposes only the two read tools.

**The prompt-injection threat model.** Anyone who can write into a ticket can write instructions. Our rules
stay in the system message; customer text goes into a user message inside `<customer_message>` tags, and
`as_data` defuses tags inside it so it cannot close ours. That lowers the odds the model is fooled; it does
not make them zero. So the checks that matter are in code: the owner check (`not owns(order, ...)` in
`_owned_order`), the policy (`RefundPolicy.refusal`), the allow-lists, and a person before any money moves.
`_owned_order` gives the same answer for "missing" and "someone else's", so it never confirms that another
customer's order exists.

**Checkpointed workflows.** `graph.py` compiles the graph with a checkpointer; `interrupt(...)` in
`wait_for_approval` saves the state and stops. Resuming with `Command(resume={"decision": ...})` on the same
`thread_id`, even from a new graph object, continues after the pause. Nodes before a pause must be safe to
re-run, so the side effect (the proposal) has its own node.

**Trajectory checks.** `assert_called_in_order` (`testkit/agent_sim/.../trajectory.py`) checks that the
expected calls are a subsequence of the calls that ran: two pointers, O(n + m). `assert_never_called`
ignores blocked requests, because blocking is the control working.
