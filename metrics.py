"""Bounded Prometheus labels; no repository IDs, paths or file contents."""
from time import perf_counter
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

REQUESTS = Counter('http_requests_total', 'Completed HTTP requests', ['method', 'handler', 'status'])
DURATION = Histogram('http_request_duration_seconds', 'HTTP response time', ['method', 'handler'],
                     buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10))
MERGES = Counter('vcs_merge_total', 'Domain merge outcomes (including HTTP 200 conflicts)', ['kind'])


async def observe(request, call_next):
    if request.url.path in ('/metrics', '/health'):
        return await call_next(request)
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        handler = getattr(request.scope.get('route'), 'path', 'unmatched')
        method = request.method if request.method in ('GET', 'POST', 'DELETE', 'PUT', 'PATCH', 'HEAD', 'OPTIONS') else 'OTHER'
        REQUESTS.labels(method, handler, str(status)).inc()
        DURATION.labels(method, handler).observe(perf_counter() - start)


def metrics():
    return Response(generate_latest(), headers={'Content-Type': CONTENT_TYPE_LATEST})
