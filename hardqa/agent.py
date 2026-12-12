from __future__ import annotations

from dataclasses import dataclass, field

from hardqa.brain import grounded_answer, maybe_llm_answer, plan_tools
from hardqa.collectors import merge, run_tool
from hardqa.facts import HardwareFacts


@dataclass
class Turn:
    question: str
    tools: list[str]
    answer: str


@dataclass
class HardwareAssistant:
    facts: HardwareFacts = field(default_factory=lambda: HardwareFacts(os_name="unknown"))
    history: list[Turn] = field(default_factory=list)

    def ask(self, question: str) -> Turn:
        tools = plan_tools(question, [t.question for t in self.history])
        for name in tools:
            extra = run_tool(name)
            self.facts = merge(self.facts, extra)
        answer = maybe_llm_answer(question, self.facts) or grounded_answer(question, self.facts)
        turn = Turn(question=question, tools=tools, answer=answer)
        self.history.append(turn)
        return turn
