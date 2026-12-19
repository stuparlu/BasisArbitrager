"""One notification service: a handler per service (email now; chat messages and webhooks later). Subclass it, set
`service` (= notifiers.service in the database), declare the config fields that service needs and register the class in
engine/notifier/__init__.py (HANDLERS). A new service is one file plus one registry line."""
from abc import ABC, abstractmethod

from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BANotifyTextConstants import BANotifyTextConstants
from ...common.constants.BAErrorsConstants import BAErrorsConstants
from ...common.dependencies.errors import BABadRequestError


class BANotificationHandler(ABC):
    service: str = BAPatternConstants.EMPTY     # the value stored in notifiers.service
    fields: tuple = ()                          # the TRANSPORT config keys the admin fills (notifier_config), form order
    secrets: tuple = ()                         # the subset of `fields` the API never returns (the form shows PasswordField)
    choices: dict = {}                          # {field key: (value, ...)} -> SelectField; a field without entry is text
    required: tuple = ()                        # `fields` that must be non-empty when the notifier is saved

    @abstractmethod
    def send(self, notifier, address, message) -> None:
        """Send one message {subject, body} to `address` — the target the USER typed in their own settings — through
        `notifier` (a Notifier entity: id, name, service, config {key: value}, secret values included). Raises when the
        service could not send it."""

    def check(self, notifier) -> tuple[bool, str]:
        """Read-only connection check behind the admin's Test button: (ok, detail). The default answers 'no check'."""
        return False, str(BANotifyTextConstants.notify.check.none)

    def clean_address(self, address) -> str:
        """The per-user target as this service wants it stored (email: trimmed lower-case address). Raises
        BABadRequestError(BAErrorsConstants.errors.notifiers.badAddress, address=address) when it is not usable.
        Default: a trimmed non-empty string of at most 200 characters."""
        a = (address or BAPatternConstants.EMPTY).strip()
        if not a or len(a) > 200: raise BABadRequestError(BAErrorsConstants.errors.notifiers.badAddress, address=address)
        return a
