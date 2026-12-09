"""A text that knows its key. No texts live here; they are in common/constants/BA<Type>Constants.py and are read by property.
A text may have `{name}` placeholders: fill() substitutes them, and an error raised with the text carries both the key and the
parameters, so the frontend prints its own sentence for that key."""
import re

from ..constants.BAPatternConstants import BAPatternConstants


class BATextMessage(str):
    """A text that knows its key (`errors.auth.notLoggedIn`)."""
    key: str

    def __new__(cls, text, key):
        message = super().__new__(cls, text); message.key = key
        return message

    def fill(self, **params):
        """'{n} rows' + n=3 -> '3 rows'. A placeholder without a value stays visible as written."""
        return re.sub(BAPatternConstants.PLACEHOLDER_PATTERN, lambda match: str(params[match.group(1)]) if match.group(1) in params else match.group(0), str(self))
