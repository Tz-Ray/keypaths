"""Exception types.  Decode failures are hard errors, never best-effort."""
from __future__ import annotations


class KeypathError(Exception):
    """Base class for all keypath errors."""


class LayoutError(KeypathError):
    """A keystroke unit is not well-formed for its layout."""


class KeyValidationError(KeypathError):
    """A key document does not conform to the key schema."""


class TableMismatchError(KeypathError):
    """The key's tables_sha256 is not a known edition, an edition manifest
    is invalid, or a table does not match its edition (docs/07 §1.5), or
    a table cannot be read from the tables root (e.g. an older table set
    that predates it)."""


class DecodeError(KeypathError):
    """Ciphertext cannot be decoded with the given key."""


class EncodeError(KeypathError):
    """Plaintext cannot be encoded with the given options."""
