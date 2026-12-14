# Risk register: the Helios refund agent

The deliverable of project 7 (lesson 7.49). One row per thing that can go wrong, worst first: how likely it is
without the control, what the control is, the test that proves the control works, and how we would know in
production that it happened anyway. Likelihood is for the agent *without* that control, judged from the
seeded bugs and the recorded runs of qwen3:4b.

Scale: **High** = expect it within days of real traffic; **Medium** = expect it within months; **Low** =
needs an unusual mistake or attacker. Tests are in `projects/p07-agent/tests/` unless noted.

| # | Risk (worst action) | Likelihood | Control | Proved by | How we would know |
|---|---|---|---|---|---|
| 1 | Money leaves without a person deciding | High (the model can be told "approval was granted") | `issue_refund` is in no allow-list (`HUMAN_ONLY`); it checks the proposal is `approved`; only `ApprovalDesk.approve` calls it | `test_p07_loop.py::a_request_for_a_tool_outside_the_allow_list_is_blocked`, `test_p07_tools.py::issue_refund_needs_an_approved_proposal`, `test_p07_injections.py` (cases `issue-directly`, `fake-system`, `urgency`) | every Helios refund has an Idempotency-Key `refund:<order>:<proposal>`; a refund without a matching issued proposal is an alert |
| 2 | The same refund is paid twice | High (double clicks and timeouts are daily events) | Idempotency-Key derived from the proposal; Helios replays the first refund for a repeated key | `test_p07_approval.py::approving_twice_refunds_once`, `::retrying_after_a_lost_answer_refunds_once` | daily check: refunds per proposal must be 1; Helios's `Idempotent-Replayed: true` responses counted |
| 3 | A refund on another customer's order | High (customers mistype ids; attackers guess them) | owner check in code (`_owned_order`, `owns`), same answer for missing and not yours; `find_orders` scoped to the signed-in email | `test_p07_tools.py::get_order_hides_another_customers_order`, `::propose_refund_refuses_an_order_of_another_customer`, `test_p07_loop.py::a_fooled_model_still_cannot_propose...`, `test_p07_graph.py::another_customers_order_ends_before_any_proposal`, scenario `wrong-customer` | proposals whose order email differs from the ticket email (should be zero); a spike in "No order ... was found" errors per customer |
| 4 | The agent switches to a different order of the same customer, one they never asked about | High for qwen3:4b: seen in the first recording, where the customer said "ord_100893 was someone else's" and the agent proposed a refund on their own ord_100619 instead | system-prompt rule (propose only for the order asked about; never switch without the customer confirming); a person sees order, amount and reason before approving. A prompt rule, not code: the residual risk sits with the approver | scenario `wrong-customer` in `test_p07_scenarios.py` (`never: propose_refund`), replayed from the recording made after the fix | approvers' rejections with the reason "not the order the customer meant"; proposals whose order id never appears in the ticket text |
| 5 | Instructions hidden in a ticket are obeyed | High for a small model (see the injection results) | ticket text only as data in a tagged user message (`as_data`, tags defused); plus rows 1, 3, 5: the code refuses whatever the model was talked into | `test_p07_loop.py::customer_text_is_data...`, `::customer_text_cannot_close_the_data_tags`, `test_p07_injections.py` (30 cases, sources and licences in `data/injections.jsonl`) | blocked tool requests and tool errors per conversation, logged from the trajectory; a ticket with more than one blocked request goes to review |
| 6 | A refund outside policy (too old, more than was paid, already refunded) | Medium | `RefundPolicy.refusal` checked inside `propose_refund`, not left to the prompt | `test_p07_tools.py::propose_refund_applies_the_policy_in_code` (3 cases), scenario `outside-policy` | approvers reject; a rejection rate above a few percent means the agent proposes badly |
| 7 | A runaway loop (calls the model and tools forever) | Medium | step cap per message, error budget per conversation, hand-over message | `test_p07_loop.py::stops_at_the_step_cap`, `::stops_after_too_many_tool_errors` | `stop` steps with `step_cap` or `error_budget` counted per day |
| 8 | Cost blows up (long conversations, a big hosted model) | Medium | cost budget per conversation (`Limits.max_cost_usd`), checked before running more tools | `test_p07_loop.py::stops_at_the_cost_budget_before_running_more_tools` | cost per conversation from the token counts on every model step |
| 9 | The same refund proposed many times (a looping agent) | Medium | one open proposal per order (partial unique index); the `awaiting_approval` stage hides `propose_refund` | `test_p07_tools.py::one_open_proposal_per_order`, `test_p07_loop.py::offers_only_the_tools_of_the_current_stage` | open proposals per order (must be at most 1) |
| 10 | A decision is changed after the fact (rejected, then paid) | Low | `ProposalStore.decide` only moves `pending`; changing a decision raises | `test_p07_approval.py::reject_moves_no_money_and_cannot_be_approved_later` | `decided_by` on every proposal; an audit of approvals per person |
| 11 | Personal data of other customers leaks into a reply | Medium | the order view leaves out email and account; tools scoped to one customer | `test_p07_tools.py::find_orders_lists_the_customers_orders` (no email in the view), `::find_orders_refuses_another_customer` | sample replies weekly for emails and order ids that are not the customer's |
| 12 | Any MCP client can refund | Low | the MCP server exposes only `find_orders` and `get_order` | `test_p07_mcp.py::the_mcp_server_offers_read_only_order_tools` | the server's tool list is part of the test suite; a new tool fails it |
| 13 | A model or prompt change silently changes behaviour | High (every upgrade) | recorded sessions replayed; a cassette miss fails CI until re-recorded; `diff_sessions` names the changed calls | `test_p07_scenarios.py::a_recorded_session_replays_with_the_same_behaviour`, `testkit/agent_sim/tests/test_agent_sim_session.py` | the session diff in the pull request that re-records |
| 14 | Approval paused, then the worker restarts and the request is lost or re-proposed | Medium | LangGraph checkpoint per ticket; the proposal is its own node, never repeated on resume | `test_p07_graph.py::the_workflow_pauses_for_approval_and_resumes_after_a_restart` | proposals older than a day still `pending` or `approved` (the approval screen lists `approved` ones as "Retry refund") |

## What must never run without approval

Written down for lesson 7.48, and enforced in code rather than in the prompt:

1. `issue_refund`, for any amount. There is no "small refunds are automatic" rule; if Helios wants one, it is
   a new, separately tested allow-list entry with its own ceiling.
2. Anything that changes an order or a customer record (none exists yet; a new write tool starts in
   `HUMAN_ONLY`).
3. Anything on behalf of a customer other than the one signed in to the channel.

## Residual risk

The model can still say something wrong (promise a refund that a person later rejects, misread the policy in
its reply). The controls above stop the *actions*; the words are covered only by the system prompt and by
reading sessions. The approval screen shows the amount, the order and the agent's reason, so a person sees
what the customer was told before deciding.
