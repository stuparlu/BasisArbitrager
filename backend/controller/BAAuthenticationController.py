"""Login / logout / who am I / change own password. The only router with a public route (login). There is deliberately no sign-up route."""
from fastapi import APIRouter, Depends, Request, Response

from ..dto.BAAuthenticationLoginDto import BAAuthenticationLoginDto
from ..dto.BAAuthenticationPasswordDto import BAAuthenticationPasswordDto
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..service.BAAuthenticationService import BAAuthenticationService as service
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BAHttpError
from ..common.dependencies.BAControllerDependencies import COOKIE, client_ip, session_only
from ..common.constants.BARouteConstants import BARouteConstants
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BAPatternConstants import BAPatternConstants

router = APIRouter(prefix=BARouteConstants.Authentication.PREFIX)


@router.post(BARouteConstants.Authentication.LOGIN)
def login(b: BAAuthenticationLoginDto, request: Request, response: Response):
    try: token, user = service.login(b.login, b.password, client_ip(request), request.headers.get(BAHttpConstants.HEADER_USER_AGENT, BAPatternConstants.EMPTY))
    except service.Unauthorized: raise BAHttpError(401, BAErrorsConstants.errors.auth.invalidCredentials)
    except service.Throttled as e: raise BAHttpError(429, BAErrorsConstants.errors.auth.throttled, headers={BAHttpConstants.HEADER_RETRY_AFTER: str(e.retry_after)})
    secure = request.url.scheme == BAHttpConstants.SCHEME_HTTPS or request.headers.get(BAHttpConstants.HEADER_X_FORWARDED_PROTO) == BAHttpConstants.SCHEME_HTTPS
    response.set_cookie(COOKIE, token, max_age=int(settings.value(BASettingKeyConstants.AUTH_SESSION_MAX_DAYS) * 86400), httponly=True, samesite=BAHttpConstants.COOKIE_SAME_SITE_LAX, secure=secure, path=BAPatternConstants.SLASH)
    return user


@router.post(BARouteConstants.Authentication.LOGOUT, dependencies=[Depends(session_only)])
def logout(request: Request, response: Response):
    service.logout(request.cookies.get(COOKIE)); response.delete_cookie(COOKIE, path=BAPatternConstants.SLASH)
    return {BAFieldConstants.LOGGED_OUT: True}


@router.get(BARouteConstants.Authentication.ME)
def me(u=Depends(session_only)): return u


@router.post(BARouteConstants.Authentication.PASSWORD)
def change_password(b: BAAuthenticationPasswordDto, request: Request, u=Depends(session_only)):
    return service.change_password(u, request.state.session_id, b.current_password, b.new_password)
