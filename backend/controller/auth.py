"""Login / logout / who am I / change own password. The only router with a public route (login). There is deliberately no sign-up route."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..dto import LoginBody, PasswordBody
from ..repository import settings
from ..service import auth as service
from .deps import COOKIE, client_ip, session_only

router = APIRouter(prefix="/api/auth")


@router.post("/login")
def login(b: LoginBody, request: Request, response: Response):
    try: token, user = service.login(b.login, b.password, client_ip(request), request.headers.get("user-agent", ""))
    except service.Unauthorized: raise HTTPException(401, "invalid credentials")
    except service.Throttled as e: raise HTTPException(429, str(e), headers={"Retry-After": str(e.retry_after)})
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, token, max_age=int(settings.value("auth.session_max_days") * 86400), httponly=True, samesite="lax", secure=secure, path="/")
    return user


@router.post("/logout", dependencies=[Depends(session_only)])
def logout(request: Request, response: Response):
    service.logout(request.cookies.get(COOKIE)); response.delete_cookie(COOKIE, path="/")
    return {"logged_out": True}


@router.get("/me")
def me(u=Depends(session_only)): return u


@router.post("/password")
def change_password(b: PasswordBody, request: Request, u=Depends(session_only)):
    return service.change_password(u, request.state.session_id, b.current_password, b.new_password)
