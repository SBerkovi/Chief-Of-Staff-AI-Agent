"""Command-line run with an execution tree.

    python run.py                                   # worked T1 example
    python run.py "What meetings do I have tomorrow?"
    python run.py --decline-all "...put the blocks on my calendar"
"""
import argparse
import json

from agent import execute_approved, run_agent
from memory.store import load_profile
from tracing.render import render

T1 = ("Review my meetings and tasks for tomorrow. Tell me the three most important things I need to finish, "
      "identify schedule conflicts, and suggest how I should organize my day.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default=T1)
    ap.add_argument("--decline-all", action="store_true", help="decline pending actions without asking")
    ap.add_argument("--full", action="store_true", help="show every input/output in the tree")
    a = ap.parse_args()

    result = run_agent(a.prompt, load_profile())
    print("\n" + "=" * 72 + f"\n{result['answer']}\n" + "=" * 72)
    for p in result["pending"]:
        print(f"\nPending action {p['id']}: {p['tool']} {json.dumps(p['arguments'])}")
        ok = False if a.decline_all else input("Approve? [y/N] ").strip().lower() == "y"
        print("->", execute_approved(p, result["trace_file"], ok)["status"])
    print(f"\nStopped: {result['stopped_reason']}   Trace: {result['trace_file']}\n")
    print(render(result["trace_file"], full=a.full))


if __name__ == "__main__":
    main()
