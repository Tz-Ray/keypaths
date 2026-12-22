"""Edge modules: pure forward/backward functions over pinned tables.

forward = plaintext-side -> ciphertext-side direction; backward is the
inverse.  Both return ordered candidate tuples; the key records which
candidate was taken wherever the choice is not forced.
"""
