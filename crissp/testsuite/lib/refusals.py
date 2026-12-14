"""The one form of a refusal (E11-F11-02, A-15), for agents and people alike:

    refusal(rule, where, wrong, todo)   `<RULE-ID>: <where>: <what is wrong>. <what to do>.`, where `where` is
                                        path::name, a test id or a PBI id

lib/commit_rules.py offers it as commit_rules.refusal; the rules it runs (lib/test_first.py) write their lines with it.
Standard library only.
"""


def refusal(rule: str, where: str, wrong: str, todo: str) -> str:
    """One refusal line: the rule, where, what is wrong and what to do, each said once."""
    return f"{rule}: {where}: {wrong.rstrip('.')}. {todo.rstrip('.')}."
