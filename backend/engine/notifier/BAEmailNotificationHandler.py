"""E-mail over SMTP (standard library smtplib). The notifier config is the transport; the recipient is the address the
user added in their own settings."""
import smtplib
from email.message import EmailMessage

from ...common.constants.BAEmailConstants import BAEmailConstants
from ...common.constants.BAErrorsConstants import BAErrorsConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BANotifyTextConstants import BANotifyTextConstants
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.dependencies.errors import BABadRequestError, BAUpstreamError
from ...common.literals.BAEngineLiterals import BAEngineLiterals
from .BANotificationHandler import BANotificationHandler


class BAEmailNotificationHandler(BANotificationHandler):
    """E-mail over SMTP (standard library smtplib). The notifier config is the transport; the recipient is the address the
    user added in their own settings."""
    service = BAVocabularyConstants.SERVICE_EMAIL
    fields = (BAFieldConstants.HOST, BAFieldConstants.PORT, BAFieldConstants.SECURITY, BAFieldConstants.USERNAME, BAFieldConstants.PASSWORD, BAFieldConstants.FROM)
    secrets = (BAFieldConstants.PASSWORD,)
    choices = {BAFieldConstants.SECURITY: (BAVocabularyConstants.EMAIL_SECURITY_NONE, BAVocabularyConstants.EMAIL_SECURITY_STARTTLS, BAVocabularyConstants.EMAIL_SECURITY_SSL)}
    required = (BAFieldConstants.HOST, BAFieldConstants.FROM)

    def clean_address(self, address) -> str:
        """A trimmed, lower-cased e-mail address (at most 200 characters, one @, a dotted domain, no space)."""
        a = (address or BAPatternConstants.EMPTY).strip().lower()
        local, _, domain = a.partition(BAPatternConstants.AT)
        if not a or len(a) > 200 or not local or BAPatternConstants.AT in domain or BAPatternConstants.DOT not in domain \
           or BAPatternConstants.SPACE in a or domain.startswith(BAPatternConstants.DOT) or domain.endswith(BAPatternConstants.DOT):
            raise BABadRequestError(BAErrorsConstants.errors.notifiers.badAddress, address=address)
        return a

    def _connect(self, host, port, security):
        """An SMTP connection for the notifier's security choice (SSL: SMTP_SSL; otherwise SMTP, starttls when asked)."""
        if security == BAVocabularyConstants.EMAIL_SECURITY_SSL:
            return smtplib.SMTP_SSL(host, port, timeout=BAEngineLiterals.SMTP_TIMEOUT_S)
        smtp = smtplib.SMTP(host, port, timeout=BAEngineLiterals.SMTP_TIMEOUT_S)
        if security == BAVocabularyConstants.EMAIL_SECURITY_STARTTLS: smtp.starttls()
        return smtp

    def send(self, notifier, address, message) -> None:
        """Send one message {subject, body} to `address` through the notifier's transport config. Raises BAUpstreamError."""
        config = notifier.config
        host, frm = config.get(BAFieldConstants.HOST), config.get(BAFieldConstants.FROM)
        if not host: raise BAUpstreamError(BAErrorsConstants.errors.notifiers.notConfigured, field=BAFieldConstants.HOST)
        if not frm: raise BAUpstreamError(BAErrorsConstants.errors.notifiers.notConfigured, field=BAFieldConstants.FROM)
        port = int(config.get(BAFieldConstants.PORT) or BAEngineLiterals.SMTP_PORT)
        security = config.get(BAFieldConstants.SECURITY) or BAVocabularyConstants.EMAIL_SECURITY_STARTTLS
        username, password = config.get(BAFieldConstants.USERNAME), config.get(BAFieldConstants.PASSWORD)
        mail = EmailMessage()
        mail[BAEmailConstants.HEADER_FROM] = frm
        mail[BAEmailConstants.HEADER_TO] = address
        mail[BAEmailConstants.HEADER_SUBJECT] = message[BAFieldConstants.SUBJECT]
        mail.set_content(message[BAFieldConstants.BODY])
        try:
            with self._connect(host, port, security) as smtp:
                if username: smtp.login(username, password)
                smtp.send_message(mail)
        except (smtplib.SMTPException, OSError) as e:
            raise BAUpstreamError(BAErrorsConstants.errors.notifiers.sendFailed, to=address, detail=str(e))

    def check(self, notifier) -> tuple[bool, str]:
        """Connect, noop and quit: (ok, detail). Sends no message (it needs no address)."""
        config = notifier.config
        host = config.get(BAFieldConstants.HOST) or BAPatternConstants.EMPTY
        security = config.get(BAFieldConstants.SECURITY) or BAVocabularyConstants.EMAIL_SECURITY_STARTTLS
        try:
            port = int(config.get(BAFieldConstants.PORT) or BAEngineLiterals.SMTP_PORT)
            with self._connect(host, port, security) as smtp:
                smtp.noop()
            return True, str(BANotifyTextConstants.notify.check.ok)
        except (smtplib.SMTPException, OSError, ValueError) as e:
            return False, BANotifyTextConstants.notify.check.failed.fill(detail=str(e))
