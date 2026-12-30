"""store message steps as LangChain messages

Revision ID: c5b8e0f4a721
Revises: a3f1c7d2e9b4
Create Date: 2026-12-30 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c5b8e0f4a721'
down_revision: Union[str, Sequence[str], None] = 'a3f1c7d2e9b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

messages = sa.table(
    'messages',
    sa.column('id', sa.Integer),
    sa.column('content', sa.Text),
    sa.column('steps', sa.JSON(none_as_null=True)),
)


def to_langchain(row_id: int, content: str, steps: list) -> list:
    """Old steps were {"kind", "label", "detail", "sources"}: a "plan" or "think"
    step, then the searches it led to."""
    result = []
    reasoning = ""

    def ai(blocks, tool_calls=()):
        if reasoning:
            blocks = [{"type": "reasoning", "reasoning": reasoning}, *blocks]
        result.append({"type": "ai", "data": {
            "type": "ai", "id": f"row-{row_id}-{len(result)}",
            "content": blocks, "tool_calls": list(tool_calls),
        }})

    for step in steps:
        if step["kind"] in ("plan", "think"):
            reasoning = step.get("detail") or ""
        elif step["kind"] == "search":
            call_id = f"row-{row_id}-call-{step['id']}"
            ai([], [{
                "type": "tool_call", "id": call_id, "name": "search_knowledge_base",
                "args": {
                    "query": step["label"].removeprefix("Searching: "),
                    "reason": (step.get("detail") or "").removeprefix(
                        "`search_knowledge_base`"
                    ).removeprefix("Tool call: search_knowledge_base").strip(),
                },
            }])
            reasoning = ""
            result.append({"type": "tool", "data": {
                "type": "tool", "id": f"row-{row_id}-{len(result)}",
                "content": "", "name": "search_knowledge_base",
                "tool_call_id": call_id, "artifact": step.get("sources") or [],
            }})
    ai([{"type": "text", "text": content}])
    return result


def upgrade() -> None:
    """Upgrade data."""
    connection = op.get_bind()
    for row in connection.execute(sa.select(messages)).all():
        if row.steps and "kind" in row.steps[0]:
            connection.execute(
                messages.update().where(messages.c.id == row.id).values(
                    steps=to_langchain(row.id, row.content, row.steps)
                )
            )


def downgrade() -> None:
    """The old page cannot read the new form. Answers stay in `content`."""
    op.get_bind().execute(messages.update().values(steps=None))
