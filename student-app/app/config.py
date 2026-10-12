from dataclasses import dataclass
from typing import Final

DEFAULT_SERVER_HOST: Final[str] = "127.0.0.1"
DEFAULT_SERVER_PORT: Final[int] = 8000
DEFAULT_TEACHER_LOGIN: Final[str] = "demo"
DEFAULT_TEACHER_PASSWORD: Final[str] = "demo-pass-123"


@dataclass
class AppConfig:
    server_host: str = DEFAULT_SERVER_HOST
    server_port: int = DEFAULT_SERVER_PORT
    teacher_login: str = DEFAULT_TEACHER_LOGIN
    teacher_password: str = DEFAULT_TEACHER_PASSWORD

    @property
    def base_url(self) -> str:
        return f"http://{self.server_host}:{self.server_port}"

    @classmethod
    def from_values(cls, host: str, port: int, login: str, password: str) -> "AppConfig":
        return cls(
            server_host=(host or DEFAULT_SERVER_HOST).strip(),
            server_port=int(port or DEFAULT_SERVER_PORT),
            teacher_login=(login or DEFAULT_TEACHER_LOGIN).strip(),
            teacher_password=password or DEFAULT_TEACHER_PASSWORD,
        )
