"""Turns a tender and bids that a user uploads into the same form as the built-in library."""
from pathlib import Path
import re

import pymupdf

LARGEST = 60_000     # characters in one document. Longer ones do not fit the model's limit per minute.
TENDER = "UPLOAD"


class BadFile(Exception):
    """The user can fix this. The text is shown to them."""


def read(name, data):
    """Text of a .txt or .pdf file."""
    if name.lower().endswith(".pdf"):
        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                text = "\n".join(page.get_text() for page in pdf)
        except Exception:       # a broken or locked file raises several kinds of errors
            raise BadFile(f"{name} could not be opened. Is it a valid PDF without a password?") from None
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BadFile(f"{name} is not a UTF-8 text file.") from None
    if len(text.split()) < 5:
        raise BadFile(f"{name} has no readable text. Scanned pages are not supported.")
    if len(text) > LARGEST:
        raise BadFile(f"{name} is too long ({len(text):,} characters, at most {LARGEST:,}).")
    return text


def plain(name):
    """A safe short name. File names come from outside and reach the model and the report."""
    return re.sub(r"[^a-z0-9]+", "-", Path(name).stem.lower()).strip("-")[:30] or "file"


def tender(tender_file, bid_files):
    """Both arguments hold (name, bytes). Returns a library with one tender."""
    if not bid_files:
        raise BadFile("Add at least one bid.")
    bids = {}
    for name, data in bid_files:
        if plain(name) in bids:
            raise BadFile(f"Two bids have the same name: {plain(name)}. Rename one file.")
        bids[plain(name)] = read(name, data)
    return {TENDER: dict(title=f"Uploaded tender {plain(tender_file[0])}", text=read(*tender_file), bids=bids)}
