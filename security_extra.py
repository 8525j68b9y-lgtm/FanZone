import time
from collections import defaultdict, deque
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.hits = defaultdict(deque)

    def _limit_for(self, path: str, method: str):
        p = path.rstrip("/")
        if method == "POST" and p in ("/api/login", "/api/register", "/api/verify-email"):
            return 10, 60  # 10 запросов в минуту
        if method == "POST" and ("/messages" in p or "/react" in p or "/reply" in p or "/like" in p or "/report" in p or "/prediction" in p):
            return 30, 60  # 30 сообщений/реакций в минуту
        if method == "POST" and p.endswith("/score"):
            return 60, 60
        return 120, 60

    async def dispatch(self, request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        path = request.url.path
        method = request.method
        limit, window = self._limit_for(path, method)
        key = (ip, path, method)
        now = time.time()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Слишком много запросов. Попробуй чуть позже."}
            )
        q.append(now)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

def install_security(app):
    if not getattr(app.state, "fz_security_installed", False):
        app.add_middleware(RateLimitMiddleware)
        app.state.fz_security_installed = True
