import argparse
import re
from collections.abc import Callable


def hex_digits(length: int) -> Callable[[str], str]:
    def check(value: str) -> str:
        if not re.fullmatch(f"[0-9a-f]{{{length}}}", value):
            raise argparse.ArgumentTypeError(f"expected {length} lowercase hex digits")
        return value

    return check


def positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError("expected a whole number from 1")
    return int(value)
