"""Regex/word-list constants shared by the text-quality helpers."""

import re  # noqa: F401

INTERNAL_NOTE_PATTERNS = [
    r"refined\s+focus\s*:",
    r"optimization\s+note\s*:",
    r"critic\s+note\s*:",
    r"rewrite\s+instruction\s*:",
    r"directive\s*:",
    r"based\s+on\s+critic\s+feedback",
    r"critic\s+feedback",
    r"optimization\s+instruction",
    r"optimization\s+directive",
    r"improve\s+engagement",
    r"preserv(?:e|ing)\s+the\s+core\s+offer",
    r"while\s+preserving\s+the\s+core\s+offer",
    r"as\s+an\s+ai",
    r"here\s+is\s+the\s+improved\s+version\s*:",
    r"final\s+answer\s*:",
    r"user-facing\s+copy\s*:",
    r"marketing\s+copy\s*:",
]


PLACEHOLDER_PATTERNS = [
    r"\bstring\b",
    r"\blorem\s+ipsum\b",
    r"\binsert\s+here\b",
    r"\byour\s+product\b",
    r"\bbrand\s+name\b",
    r"\bcta\s+here\b",
]


GENERIC_FILLER = [
    "mobile experience",
    "take control",
    "boost your experience",
    "unlock your potential",
    "game changer",
    "revolutionize your life",
    "take it to the next level",
    "cutting-edge",
    "game-changing",
    "innovative solution",
    "smarter way to interact",
    "create and innovate",
    "seamless experience",
    "empower your journey",
    "transform your world",
]


AWKWARD_PHRASES = [
    "young days move fast",
    "smart daily help",
    "start faster every day",
    "mobile experience should too with",
    "ready to discover the upgrade",
]


CTA_PATTERNS = [
    r"\btap\s+to\b",
    r"\bclick\s+to\b",
    r"\bshop\s+now\b",
    r"\bexplore\s+(?:today|now|the)\b",
    r"\bdiscover\s+(?:today|now|your)\b",
    r"\bupgrade\s+(?:now|today)\b",
    r"\bget\s+started\b",
    r"\blearn\s+more\b",
    r"\btry\s+it\b",
]


PRODUCT_TERMS = {
    "app",
    "course",
    "device",
    "platform",
    "phone",
    "product",
    "service",
    "smartphone",
    "software",
    "tool",
    "website",
}


CONCRETE_BENEFIT_TERMS = {
    "capture",
    "create",
    "easier",
    "easy",
    "faster",
    "finish",
    "photo",
    "photos",
    "productivity",
    "sharp",
    "sharper",
    "smooth",
    "smoother",
    "scroll",
    "scrolling",
    "speed",
    "task",
    "tasks",
}


LIFESTYLE_RELEVANCE_TERMS = {
    "busy",
    "day",
    "days",
    "daily",
    "everyday",
    "momentum",
    "weekend",
    "work",
}


NATURAL_HOOK_PATTERNS = [
    r"^your\s+day\s+moves\s+fast",
    r"^from\s+work\s+mode\s+to\s+weekend\s+shots",
    r"^built\s+for\s+busy\s+days",
    r"^for\s+every\s+task,\s*shot,\s*and\s*scroll",
    r"^upgrade\s+every\s+scroll,\s*shot,\s*and\s*task",
    r"^busy\s+day\?",
]


LOW_ASPIRATION_HOOKS = [
    "make every tap feel quicker",
]
