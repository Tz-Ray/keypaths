"""KeyPath — a multi-language IME-keystroke puzzle cipher."""
from keypath.normalize import normalize
from keypath.walk import EncodeResult, decode, encode

__version__ = "3.0.1"
__all__ = ["encode", "decode", "normalize", "EncodeResult", "__version__"]
