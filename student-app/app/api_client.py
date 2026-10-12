import json
from urllib import error, request
from urllib.parse import urljoin


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.opener = request.build_opener(request.HTTPCookieProcessor())

    def _url(self, path: str) -> str:
        return urljoin(f"{self.base_url}/", path.lstrip("/"))

    def _request(self, method: str, path: str, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = request.Request(self._url(path), data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")

        try:
            with self.opener.open(req, timeout=10) as response:
                body = response.read().decode("utf-8")
                return json.loads(body) if body else None
        except error.HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(details)
                message = payload.get("detail", details) if isinstance(payload, dict) else details
            except json.JSONDecodeError:
                message = details or str(exc)
            raise RuntimeError(message) from exc
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(f"Не удалось подключиться к серверу: {exc}") from exc

    def login_teacher(self, login: str, password: str):
        return self._request(
            "POST", "/api/auth/login", {"login": login, "password": password, "remember": True}
        )

    def get_groups(self):
        return self._request("GET", "/api/groups")

    def get_group_students(self, group_id: int):
        return self._request("GET", f"/api/groups/{group_id}/students")

    def get_student(self, student_id: int):
        return self._request("GET", f"/api/students/{student_id}")

    def get_student_grades(self, student_id: int):
        return self._request("GET", f"/api/students/{student_id}/grades")
