from __future__ import annotations

import argparse
import json
import sys

from hardqa.agent import HardwareAssistant
from hardqa.collectors import TOOL_CATALOG


BANNER = """HardQA — local hardware Q&A (Problem 2)
Ask in plain language. I only run allow-listed, read-only inspectors.
Commands: :facts  :tools  :quit
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local hardware Q&A assistant")
    parser.add_argument("question", nargs="*", help="one-shot question; omit for REPL")
    parser.add_argument("--json", action="store_true", help="print facts JSON after the answer")
    args = parser.parse_args(argv)

    bot = HardwareAssistant()
    if args.question:
        turn = bot.ask(" ".join(args.question))
        print(turn.answer)
        print(f"\n[tools: {', '.join(turn.tools)}]")
        if args.json:
            print(json.dumps(bot.facts.to_dict(), indent=2, default=str))
        return 0

    print(BANNER)
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in {":q", ":quit", "quit", "exit"}:
            return 0
        if line == ":tools":
            for t in TOOL_CATALOG:
                print(f"  {t['name']}: {t['description']}")
            continue
        if line == ":facts":
            print(json.dumps(bot.facts.to_dict(), indent=2, default=str))
            continue
        turn = bot.ask(line)
        print(f"hardqa> {turn.answer}")
        print(f"        tools: {', '.join(turn.tools)}")


if __name__ == "__main__":
    sys.exit(main())
