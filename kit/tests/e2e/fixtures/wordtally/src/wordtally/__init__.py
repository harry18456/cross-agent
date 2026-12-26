"""Count the words of a text."""

import re
from collections import Counter

_WORD = re.compile(r"[^\W\d_]+(?:['-][^\W\d_]+)*")


def count_words(text: str) -> Counter[str]:
    """How often each word occurs, in lower case. Numbers are not words."""
    return Counter(word.lower() for word in _WORD.findall(text))


def most_frequent(text: str, limit: int) -> list[tuple[str, int]]:
    """The limit most frequent words. Words with the same count are in alphabetical order."""
    return sorted(count_words(text).items(), key=lambda item: (-item[1], item[0]))[:limit]
