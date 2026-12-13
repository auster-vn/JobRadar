"""Read the skills field of a JobPosting without splitting parenthetical examples."""


def parse_posting_skills(value: object) -> list[str]:
    if isinstance(value, list):
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]
    if not isinstance(value, str):
        return []

    # Only matched parentheses protect commas. A stray '(' must not swallow later skills.
    openings: list[int] = []
    groups: dict[int, int] = {}
    for index, char in enumerate(value):
        if char == "(":
            openings.append(index)
        elif char == ")" and openings:
            groups[openings.pop()] = index

    start = index = 0
    parts: list[str] = []
    while index < len(value):
        if index in groups:
            index = groups[index]
        elif value[index] == ",":
            parts.append(value[start:index])
            start = index + 1
        index += 1
    parts.append(value[start:])
    return [part.strip() for part in parts if part.strip()]
