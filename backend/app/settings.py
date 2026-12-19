import ipaddress
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import jwt
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    ValidationInfo,
    field_validator,
)
from pydantic_core import ErrorDetails
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.db import DRIVER, LOCAL_HOSTS

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
PUBLISHABLE_KEY = re.compile(r"[A-Za-z0-9._-]{1,512}")
USER_AGENT = re.compile(r"[\x20-\x7e]{1,200}")
SECRET_KEY_PREFIX = "sb_secret_"  # noqa: S105 - the prefix that is refused, not a key
DEFAULT_IMPORT_USER_AGENT = "chrainer.ai-import/1.0"
RAILWAY_PRIVATE_SUFFIX = ".railway.internal"
DNS_LABEL = r"[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?"
DNS_NAME = re.compile(rf"{DNS_LABEL}(\.{DNS_LABEL})*")
GATEWAY_URL = re.compile(
    r"http://(?P<host>[A-Za-z0-9.-]{1,253}):(?P<port>[1-9][0-9]{0,4})"
)
GATEWAY_TOKEN = re.compile(r"[A-Za-z0-9_-]{43,256}")
MAX_PORT = 65535


class SettingsError(Exception):
    pass


def _is_privileged_jwt(key: str) -> bool:
    try:
        claims = jwt.decode(key, options={"verify_signature": False})
    except jwt.PyJWTError:
        return False
    return bool(claims.get("role") != "anon")


def _parts(
    value: str, schemes: tuple[str, ...], what: str, allow_username: bool = False
) -> Any:
    try:
        parts = urlsplit(value)
        parts.port  # noqa: B018 - raises on an invalid port
    except ValueError:
        raise ValueError(f"must be {what}") from None
    if parts.scheme not in schemes or not parts.hostname:
        raise ValueError(f"must be {what}")
    if parts.query or parts.fragment or (parts.username and not allow_username):
        raise ValueError(f"must be {what}")
    return parts


def _origin(value: str, development: bool, example: str) -> str:
    what = f"an origin with no path, such as {example}"
    parts = _parts(value, ("http", "https"), what)
    if parts.path not in ("", "/"):
        raise ValueError(f"must be {what}")
    if parts.scheme == "http" and not (development and parts.hostname in LOCAL_HOSTS):
        raise ValueError("must use https, except on localhost in development")
    return f"{parts.scheme}://{parts.netloc.lower()}"


def _needed_with_gateway(present: bool, info: ValidationInfo) -> None:
    if info.data.get("llm_provider") == "gateway" and not present:
        raise ValueError("must be set when LLM_PROVIDER is gateway")


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    environment: Literal["production", "development"] = "production"
    database_url: SecretStr
    database_ca_file: Path | None = None
    supabase_url: str
    supabase_publishable_key: SecretStr
    web_origin: str
    redis_url: SecretStr
    trusted_proxies: tuple[IPNetwork, ...] = ()
    import_user_agent: str = Field(
        default=DEFAULT_IMPORT_USER_AGENT, validate_default=True
    )
    llm_provider: Literal["none", "gateway"] = "none"
    gateway_url: str | None = Field(default=None, validate_default=True)
    gateway_token: SecretStr | None = Field(default=None, validate_default=True)

    @property
    def development(self) -> bool:
        return self.environment == "development"

    @field_validator("database_url")
    @classmethod
    def _database_url(cls, value: SecretStr) -> SecretStr:
        try:
            driver = make_url(value.get_secret_value()).drivername
        except ArgumentError:
            driver = ""
        if driver != DRIVER:
            raise ValueError(f"must be a {DRIVER}:// URL")
        return value

    @field_validator("database_ca_file")
    @classmethod
    def _readable_file(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_file():
            raise ValueError("must be a file that exists")
        return value

    @field_validator("supabase_url")
    @classmethod
    def _supabase_origin(cls, value: str, info: ValidationInfo) -> str:
        return _origin(
            value,
            info.data.get("environment") == "development",
            "https://abc.supabase.co",
        )

    @field_validator("supabase_publishable_key")
    @classmethod
    def _publishable_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value()
        if (
            not PUBLISHABLE_KEY.fullmatch(key)
            or key.startswith(SECRET_KEY_PREFIX)
            or _is_privileged_jwt(key)
        ):
            raise ValueError(
                "must be the project's publishable key, not the secret key"
            )
        return value

    @field_validator("import_user_agent")
    @classmethod
    def _user_agent(cls, value: str, info: ValidationInfo) -> str:
        if not USER_AGENT.fullmatch(value):
            raise ValueError("must be 1 to 200 printable ASCII characters")
        if info.data.get("environment") != "development" and (
            value == DEFAULT_IMPORT_USER_AGENT
        ):
            raise ValueError(
                "must name the app and its web address, not the default value"
            )
        return value

    @field_validator("web_origin")
    @classmethod
    def _web_origin(cls, value: str, info: ValidationInfo) -> str:
        return _origin(
            value,
            info.data.get("environment") == "development",
            "https://app.example.com",
        )

    @field_validator("redis_url")
    @classmethod
    def _safe_redis(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        what = "a redis:// or rediss:// URL with no query parameters"
        parts = _parts(value.get_secret_value(), ("redis", "rediss"), what, True)
        development = info.data.get("environment") == "development"
        host = unquote(parts.hostname or "")  # redis-py connects to the decoded host
        private = DNS_NAME.fullmatch(host) and host.endswith(RAILWAY_PRIVATE_SUFFIX)
        if parts.scheme == "redis" and not (
            host in LOCAL_HOSTS if development else private
        ):
            raise ValueError(
                "must use rediss://, except on localhost in development "
                f"or a {RAILWAY_PRIVATE_SUFFIX} host in production"
            )
        if not development and not parts.password:
            raise ValueError("must include a password")
        return value

    @field_validator("gateway_url")
    @classmethod
    def _gateway_origin(cls, value: str | None, info: ValidationInfo) -> str | None:
        _needed_with_gateway(value is not None, info)
        if value is None:
            return None
        found = GATEWAY_URL.fullmatch(value)
        host = found["host"].lower() if found else ""
        private = DNS_NAME.fullmatch(host) and host.endswith(RAILWAY_PRIVATE_SUFFIX)
        local = host in LOCAL_HOSTS
        development = info.data.get("environment") == "development"
        if (
            not found
            or int(found["port"]) > MAX_PORT
            or not (local if development else private)
        ):
            raise ValueError(
                "must be http://localhost:<port> or http://127.0.0.1:<port>"
                if development
                else f"must be http://<name>{RAILWAY_PRIVATE_SUFFIX}:<port>"
            )
        return f"http://{host}:{found['port']}"

    @field_validator("gateway_token")
    @classmethod
    def _gateway_secret(
        cls, value: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        _needed_with_gateway(value is not None, info)
        if value is None:
            return None
        if not GATEWAY_TOKEN.fullmatch(value.get_secret_value()):
            raise ValueError("must be 43 to 256 letters, digits, - or _")
        return value

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def _split_proxies(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        networks = []
        for item in value.split(","):
            if not item.strip():
                continue
            try:
                network = ipaddress.ip_network(item.strip(), strict=False)
            except ValueError:
                raise ValueError(
                    "must be a comma-separated list of IPs or CIDRs"
                ) from None
            if network.prefixlen == 0:
                raise ValueError("must not trust every address")
            networks.append(network)
        return tuple(networks)


def _describe(error: ErrorDetails) -> str:
    where = ".".join(str(part) for part in error["loc"]).upper() or "settings"
    if error["type"] == "missing":
        return f"  {where}: is not set"
    return f"  {where}: {error['msg'].removeprefix('Value error, ')}"


def load_settings(env: Mapping[str, str]) -> Settings:
    values = {
        name: value.strip()
        for name in Settings.model_fields
        if (value := env.get(name.upper(), "")).strip()
    }
    lines: list[str]
    try:
        return Settings.model_validate(values)
    except ValidationError as error:
        # include_input=False keeps a rejected secret out of the message
        lines = [
            _describe(e)
            for e in error.errors(
                include_input=False, include_url=False, include_context=False
            )
        ]
    raise SettingsError("Invalid settings:\n" + "\n".join(lines))
