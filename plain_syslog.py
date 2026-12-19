#!/usr/bin/env python3
"""
Shared Plain-English Syslog & Print Hook for OffensiveCTL Scripts
Path: /opt/offensive/core/plain_syslog.py
"""

import builtins
import logging
import logging.handlers
import os
import re
import sys

_PREFIX_STRIP = re.compile(r"^\[[\*\!\+\-\?]|INFO|WARN|WARNING|ERROR|DEBUG\]\s*")


def clean_english(msg: str) -> str:
    text = str(msg).strip()
    text = _PREFIX_STRIP.sub("", text).strip()
    return text


def get_plain_logger(tag: str = "offensivectl-scripts") -> logging.Logger:
    logger = logging.getLogger(tag)
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(console)

    if os.path.exists("/dev/log"):
        sh = logging.handlers.SysLogHandler(address="/dev/log")
        sh.setFormatter(logging.Formatter(f"{tag}: %(levelname)s - %(message)s"))
        logger.addHandler(sh)

    return logger


def install_print_hook(tag: str = "offensivectl-scripts") -> logging.Logger:
    logger = get_plain_logger(tag)
    orig_print = builtins.print

    def hooked_print(*args, **kwargs):
        orig_print(*args, **kwargs)
        file_arg = kwargs.get("file", sys.stdout)
        sep = kwargs.get("sep", " ")
        raw = sep.join(str(a) for a in args).strip()
        if not raw:
            return
        cleaned = clean_english(raw)
        if file_arg is sys.stderr or raw.startswith("[!]"):
            logger.error(cleaned)
        elif raw.startswith("[?]"):
            logger.warning(cleaned)
        else:
            logger.info(cleaned)

    builtins.print = hooked_print
    return logger
