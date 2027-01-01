from django.http import JsonResponse


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "页面验证过期，请刷新后重试"}, status=403)


class Guard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.get_host()
        response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        response["X-Frame-Options"] = "DENY"
        response["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response
