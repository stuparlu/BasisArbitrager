"""Input checks shared by the services. Raise ValueError (the app turns it into HTTP 400)."""
import re

from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def text(v, what, maxlen=64):
    v = (v or BAPatternConstants.EMPTY).strip()
    if not v: raise BABadRequestError(BAErrorsConstants.errors.validation.required, what=what)
    if len(v) > maxlen: raise BABadRequestError(BAErrorsConstants.errors.validation.tooLong, what=what)
    return v


def url(v):
    v = text(v, BAErrorsConstants.errors.common.what.apiBase, 200).rstrip(BAPatternConstants.SLASH)
    if not v.startswith((BAHttpConstants.PREFIX_HTTP, BAHttpConstants.PREFIX_HTTPS)): raise BABadRequestError(BAErrorsConstants.errors.validation.apiBase)
    return v


def chain(v):
    v = (v or BAPatternConstants.EMPTY).strip().lower()
    if not re.fullmatch(BAPatternConstants.CHAIN_PATTERN, v): raise BABadRequestError(BAErrorsConstants.errors.validation.chain)
    return v


def kind(v):
    if v not in (BAVocabularyConstants.CEX, BAVocabularyConstants.DEX): raise BABadRequestError(BAErrorsConstants.errors.validation.kind)
    return v


def exchange_ids(v):
    if not isinstance(v, list) or not v or not all(isinstance(i, int) and not isinstance(i, bool) for i in v): raise BABadRequestError(BAErrorsConstants.errors.validation.exchangeIds)
    return sorted(set(v))
