"""The readers for course sites with a sign-in, which use the learner's own browser.

They are in the private version only. Both versions read free web pages (deepend/ingest/pages.py), YouTube and
other video sites (captions with yt-dlp), and files that the learner gives it. Every caller checks
`available()` first, so the public code works when these modules are not there.
"""
from __future__ import annotations

import importlib.util

COMMANDS: tuple = ()
PUBLIC_HELP = ("This version of deepend reads YouTube and other video sites, and course files that you give it. "
               "For another course site: save the transcripts or caption files into one folder (for example the "
               "text under \"Show transcript\", or the files that the site lets you download), then run: "
               "deepend add <that folder>")


def available() -> bool:
    return False
