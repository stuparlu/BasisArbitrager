"""Fixed numbers of the security package: the scrypt cost, the salt and token sizes, and the password length cap.
Read as `BASecurityLiterals.SCRYPT_N`; nothing here is a setting, these values travel with every stored hash."""


class BASecurityLiterals:
    """One class per literals type, the class named after the file."""

    SCRYPT_N = 2 ** 14                # ~16 MB and ~50 ms per hash
    SCRYPT_R = 8
    SCRYPT_P = 1
    DKLEN = 32                        # bytes of the derived key
    SALT_BYTES = 16
    TOKEN_BYTES = 32                  # session token length in bytes (~43 characters)
    PASSWORD_BYTES = 12               # generated password length in bytes
    MAX_PASSWORD_CHARS = 1024         # scrypt cost does not depend on length, but the request body should not be huge
    MAXMEM_FACTOR = 256               # maxmem = factor * n * r + base; scrypt itself needs 128 * n * r * 2
    MAXMEM_BASE = 1024 * 1024
