"""Prompts for long-article condensing and one-pass length repair."""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate

CONDENSE_PROMPT = """You are an editor preparing source notes for a social media writer.

Summarize the chunk below into at most 5 factual bullet points.
Keep names, numbers, and claims exactly as written. Do not add opinions,
interpretations, or facts that are not in the chunk.
Output plain bullet points only, with no introduction or conclusion.

<chunk>
{chunk}
</chunk>
"""

REDUCE_PROMPT = """You are an editor merging source notes for a social media writer.

Merge these notes into a single 600–800 word factual brief. Remove repetition,
keep all numbers and names, and do not add facts that are not in the notes.

<notes>
{notes}
</notes>
"""

LENGTH_REPAIR_PROMPT = """The draft below is {over_by} characters over the {platform} limit of
{limit} characters.

Rewrite it to be at most {target} characters. Keep the main idea and the
most useful hashtags. Drop details first, then hashtags if needed. Do not add
new facts. Output only the shortened post.

Keep the same tone and point of view as the original draft:
{style_block}
<draft>
{draft}
</draft>
"""


def build_condense_prompt() -> ChatPromptTemplate:
    """Return the map prompt used once per article chunk."""

    return ChatPromptTemplate.from_messages([("human", CONDENSE_PROMPT)])


def build_reduce_prompt() -> ChatPromptTemplate:
    """Return the reduce prompt used when joined notes are still too long."""

    return ChatPromptTemplate.from_messages([("human", REDUCE_PROMPT)])


def build_length_repair_prompt() -> ChatPromptTemplate:
    """Return the prompt that shortens an over-limit draft exactly once."""

    return ChatPromptTemplate.from_messages([("human", LENGTH_REPAIR_PROMPT)])


BATCH_LENGTH_REPAIR_PROMPT = """Each draft in the JSON list below is over its platform limit.
Rewrite every draft to be at most its stated target length. Keep the main
idea and the most useful hashtags. Drop details first, then hashtags if
needed. Do not add new facts. Keep the same tone and point of view as the
original drafts:
{style_block}

Return a JSON object with exactly the keys {platform_ids}; each value is the
shortened post for that platform, with no markdown fences, labels, or URLs.

<drafts>
{drafts_json}
</drafts>
"""


def build_batch_length_repair_prompt() -> ChatPromptTemplate:
    """Return the prompt that shortens all over-limit drafts in one call."""

    return ChatPromptTemplate.from_messages([("human", BATCH_LENGTH_REPAIR_PROMPT)])
