"""agent_sim: test an agent by the path it takes, not only by what it says (testkit tool for project 7).

A simulated customer (a model playing a customer with a goal and facts only it knows), scenarios, trajectory
assertions (which tools, in what order, with what arguments, and which never), a sandbox runner, and
recorded sessions that a new run is compared against.
"""

from agent_sim.customer import STOP, ScriptedCustomer, SimulatedCustomer
from agent_sim.fakes import ScriptedClient, reply, tool_call
from agent_sim.scenario import Scenario, load_scenarios
from agent_sim.session import Session, diff_sessions, run_session
from agent_sim.trajectory import (
    ToolCall,
    assert_called_in_order,
    assert_called_with,
    assert_never_called,
    call,
    check_scenario,
    tool_calls,
)

__all__ = [
    "STOP",
    "Scenario",
    "ScriptedClient",
    "ScriptedCustomer",
    "Session",
    "SimulatedCustomer",
    "ToolCall",
    "assert_called_in_order",
    "assert_called_with",
    "assert_never_called",
    "call",
    "check_scenario",
    "diff_sessions",
    "load_scenarios",
    "reply",
    "run_session",
    "tool_call",
    "tool_calls",
]
