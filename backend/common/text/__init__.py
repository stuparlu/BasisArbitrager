"""Text machinery: BATextGroup (a nested dict read by attribute) and BATextMessage (a text that knows its key).
The constants files are built from these two; nothing else in the backend builds texts."""
from .BATextMessage import BATextMessage
from .BATextGroup import BATextGroup
