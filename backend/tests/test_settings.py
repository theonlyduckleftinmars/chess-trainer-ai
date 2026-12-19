import secrets
from pathlib import Path

import jwt
import pytest
from redis import Redis

from app.settings import Settings, SettingsError, load_settings

CANARY = "canary-7f3a9"
DEFAULT_USER_AGENT = "chrainer.ai-import/1.0"

PRODUCTION = {
    "DATABASE_URL": "postgresql+pg8000://app_api:pw@db.example.com:5432/postgres",
    "SUPABASE_URL": "https://abc.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
    "WEB_ORIGIN": "https://app.example.com",
    "REDIS_URL": "rediss://:pw@redis.example.com:6380/0",
    "IMPORT_USER_AGENT": "chess-coach/1.0 (+https://app.example.com)",
}
DEVELOPMENT = {
    "ENVIRONMENT": "development",
    "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:54322/postgres",
    "SUPABASE_URL": "http://127.0.0.1:54321",
    "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
    "WEB_ORIGIN": "http://localhost:5173",
    "REDIS_URL": "redis://127.0.0.1:6379/0",
}


GATEWAY_URL = "http://llm-gateway.railway.internal:8080"
GATEWAY_TOKEN = (CANARY + "-") * 4
GATEWAY = {
    "LLM_PROVIDER": "gateway",
    "GATEWAY_URL": GATEWAY_URL,
    "GATEWAY_TOKEN": GATEWAY_TOKEN,
}
LOCAL_GATEWAY = {**GATEWAY, "GATEWAY_URL": "http://localhost:8081"}


def refusal(env: dict[str, str]) -> str:
    with pytest.raises(SettingsError) as caught:
        load_settings(env)
    return str(caught.value)


def test_production_settings_load_with_safe_defaults() -> None:
    settings = load_settings(PRODUCTION)

    assert settings.environment == "production"
    assert settings.development is False
    assert settings.trusted_proxies == ()
    assert settings.database_ca_file is None
    assert settings.supabase_url == "https://abc.supabase.co"
    assert settings.web_origin == "https://app.example.com"


def test_development_opts_in_to_local_http() -> None:
    settings = load_settings(DEVELOPMENT)

    assert settings.development is True
    assert settings.supabase_url == "http://127.0.0.1:54321"
    assert settings.web_origin == "http://localhost:5173"


def test_origins_are_normalised() -> None:
    env = {**PRODUCTION, "WEB_ORIGIN": "HTTPS://App.Example.com/"}

    assert load_settings(env).web_origin == "https://app.example.com"


@pytest.mark.parametrize("name", sorted(PRODUCTION))
def test_a_missing_or_blank_required_setting_stops_the_app(name: str) -> None:
    for value in (None, "", "   "):
        env = {k: v for k, v in PRODUCTION.items() if k != name}
        if value is not None:
            env[name] = value

        assert f"{name}: " in refusal(env)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENVIRONMENT", "staging"),
        ("ENVIRONMENT", "Development"),
        ("SUPABASE_URL", "http://abc.supabase.co"),
        ("SUPABASE_URL", "http://127.0.0.1:54321"),
        ("SUPABASE_URL", "https://abc.supabase.co/auth/v1"),
        ("SUPABASE_URL", "https://user:pw@abc.supabase.co"),
        ("SUPABASE_URL", "https://abc.supabase.co?x=1"),
        ("SUPABASE_URL", "ftp://abc.supabase.co"),
        ("SUPABASE_URL", "not a url"),
        ("SUPABASE_URL", "https://abc.supabase.co:notaport"),
        ("WEB_ORIGIN", "*"),
        ("WEB_ORIGIN", "http://app.example.com"),
        ("WEB_ORIGIN", "http://localhost:5173"),
        ("WEB_ORIGIN", "https://app.example.com/app"),
        ("WEB_ORIGIN", "https://user:pw@app.example.com"),
        ("WEB_ORIGIN", "https://user@app.example.com"),
        ("REDIS_URL", "redis://:pw@redis.example.com:6379/0"),
        ("REDIS_URL", "redis://default:pw@redis.example.com:6379/0"),
        ("REDIS_URL", "rediss://default@redis.example.com:6380/0"),
        ("REDIS_URL", "rediss://default:pw@redis.example.com:6380/0?x=1"),
        ("REDIS_URL", "rediss://default:pw@redis.example.com:6380/0#x"),
        ("REDIS_URL", "redis://:pw@127.0.0.1:6379/0"),
        ("REDIS_URL", "redis://redis.railway.internal:6379/0"),
        ("REDIS_URL", "redis://default@redis.railway.internal:6379/0"),
        ("REDIS_URL", "redis://:pw@x.railway.internal.example.com:6379/0"),
        ("REDIS_URL", "redis://:pw@notrailway.internal:6379/0"),
        ("REDIS_URL", "redis://:pw@railway.internal:6379/0"),
        ("REDIS_URL", "redis://:pw@redis.railway.internal.:6379/0"),
        ("REDIS_URL", "redis://:pw@redis.railway.internal.evil.com:6379/0"),
        ("REDIS_URL", "redis://:pw@evil.com#@redis.railway.internal:6379/0"),
        ("REDIS_URL", "redis://:pw@evil.com/@redis.railway.internal:6379/0"),
        ("REDIS_URL", "rediss://redis.example.com:6380/0"),
        ("REDIS_URL", "rediss://:pw@redis.example.com:6380/0?ssl_cert_reqs=none"),
        ("REDIS_URL", "http://:pw@redis.example.com:6380/0"),
        ("DATABASE_CA_FILE", "/does/not/exist.pem"),
        ("TRUSTED_PROXIES", "not-an-ip"),
        ("TRUSTED_PROXIES", "10.0.0.1, bogus"),
        ("TRUSTED_PROXIES", "0.0.0.0/0"),
        ("TRUSTED_PROXIES", "::/0"),
    ],
)
def test_unsafe_production_values_stop_the_app(name: str, value: str) -> None:
    assert f"{name}: " in refusal({**PRODUCTION, name: value})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SUPABASE_URL", "http://abc.supabase.co"),
        ("WEB_ORIGIN", "http://app.example.com"),
        ("REDIS_URL", "redis://redis.example.com:6379/0"),
        ("REDIS_URL", "redis://default:pw@redis.railway.internal:6379/0"),
    ],
)
def test_development_still_refuses_plain_http_off_the_local_machine(
    name: str, value: str
) -> None:
    assert f"{name}: " in refusal({**DEVELOPMENT, name: value})


@pytest.mark.parametrize(
    "name",
    ["DATABASE_URL", "REDIS_URL", "SUPABASE_URL", "WEB_ORIGIN", "TRUSTED_PROXIES"],
)
def test_the_refusal_never_prints_the_rejected_value(name: str) -> None:
    for bad in (
        f"{CANARY}",
        f"http://{CANARY}:{CANARY}@{CANARY}.example.com/{CANARY}?{CANARY}=1",
    ):
        message = refusal({**PRODUCTION, name: bad})

        assert CANARY not in message
        assert f"{name}: " in message


def test_every_problem_is_listed_at_once() -> None:
    message = refusal({"ENVIRONMENT": "nope"})

    for name in (
        "ENVIRONMENT",
        "DATABASE_URL",
        "SUPABASE_URL",
        "SUPABASE_PUBLISHABLE_KEY",
        "WEB_ORIGIN",
        "REDIS_URL",
        "IMPORT_USER_AGENT",
    ):
        assert name in message


def test_secrets_stay_out_of_the_settings_repr() -> None:
    settings = load_settings({**PRODUCTION, "SUPABASE_PUBLISHABLE_KEY": CANARY})

    for text in (repr(settings), str(settings)):
        assert "pw@" not in text
        assert CANARY not in text


@pytest.mark.parametrize(
    "url",
    [
        "rediss://:pw@redis.example.com:6380/0",
        "rediss://default:pw@redis.example.com:6380",
        "rediss://default:pw@redis.example.com:6380/0",
    ],
)
def test_redis_in_production_accepts_a_password_with_or_without_a_username(
    url: str,
) -> None:
    settings = load_settings({**PRODUCTION, "REDIS_URL": url})

    assert settings.redis_url.get_secret_value() == url


def test_redis_in_development_accepts_a_username() -> None:
    url = "redis://default:pw@127.0.0.1:6379/0"

    settings = load_settings({**DEVELOPMENT, "REDIS_URL": url})

    assert settings.redis_url.get_secret_value() == url


def test_redis_in_production_refuses_a_username_without_a_password() -> None:
    env = {**PRODUCTION, "REDIS_URL": "rediss://default@redis.example.com:6380/0"}

    assert "REDIS_URL: must include a password" in refusal(env)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("REDIS_URL", f"rediss://{CANARY}@redis.example.com:6380/0"),
        ("REDIS_URL", f"redis://{CANARY}:{CANARY}@redis.example.com:6379/0"),
        ("REDIS_URL", f"rediss://{CANARY}:{CANARY}@redis.example.com:6380/0?x=1"),
        ("WEB_ORIGIN", f"https://{CANARY}:{CANARY}@app.example.com"),
        ("SUPABASE_URL", f"https://{CANARY}:{CANARY}@abc.supabase.co"),
    ],
)
def test_a_refused_username_or_password_is_never_repeated(
    name: str, value: str
) -> None:
    message = refusal({**PRODUCTION, name: value})

    assert f"{name}: " in message
    assert CANARY not in message


def test_redis_in_production_needs_a_password() -> None:
    env = {**PRODUCTION, "REDIS_URL": "rediss://redis.example.com:6380/0"}

    assert "REDIS_URL: must include a password" in refusal(env)


def test_redis_in_development_needs_no_password() -> None:
    assert (
        load_settings(DEVELOPMENT).redis_url.get_secret_value().startswith("redis://")
    )


def test_trusted_proxies_are_parsed_as_networks() -> None:
    env = {**PRODUCTION, "TRUSTED_PROXIES": " 10.0.0.0/8 , 203.0.113.7,2001:db8::/32 "}

    networks = load_settings(env).trusted_proxies

    assert [str(n) for n in networks] == [
        "10.0.0.0/8",
        "203.0.113.7/32",
        "2001:db8::/32",
    ]


def test_a_ca_file_that_exists_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "ca.pem"
    path.write_text("x")

    settings = load_settings({**PRODUCTION, "DATABASE_CA_FILE": str(path)})

    assert settings.database_ca_file == path


def test_settings_are_frozen() -> None:
    settings = load_settings(PRODUCTION)

    with pytest.raises(ValueError, match="frozen"):
        settings.environment = "development"


def test_only_known_names_are_read() -> None:
    assert set(Settings.model_fields) == {
        "environment",
        "database_url",
        "database_ca_file",
        "supabase_url",
        "supabase_publishable_key",
        "web_origin",
        "redis_url",
        "trusted_proxies",
        "import_user_agent",
        "llm_provider",
        "gateway_url",
        "gateway_token",
    }


@pytest.mark.parametrize(
    "key",
    [
        "sb_publishable_AbC-123_xyz",
        "aaaa.bbbb-cccc_dddd.eeee-ffff",
        "k",
        "k" * 512,
    ],
)
def test_the_publishable_key_accepts_the_shapes_supabase_issues(key: str) -> None:
    settings = load_settings({**PRODUCTION, "SUPABASE_PUBLISHABLE_KEY": key})

    assert settings.supabase_publishable_key.get_secret_value() == key


@pytest.mark.parametrize(
    "key",
    [
        f"{CANARY} {CANARY}",
        f"{CANARY}\r\nX-Injected: 1",
        f"{CANARY}\u00e9",
        f"{CANARY}:{CANARY}",
        "k" * 513,
        f"sb_secret_{CANARY}",
    ],
)
def test_a_publishable_key_that_could_split_a_header_or_is_the_secret_key_is_refused(
    key: str,
) -> None:
    message = refusal({**PRODUCTION, "SUPABASE_PUBLISHABLE_KEY": key})

    assert "SUPABASE_PUBLISHABLE_KEY: " in message
    assert CANARY not in message


def a_jwt(**claims: str) -> str:
    return jwt.encode(claims, secrets.token_hex(32), algorithm="HS256")


def test_the_publishable_key_may_be_a_jwt_for_the_anon_role() -> None:
    key = a_jwt(role="anon")

    settings = load_settings({**PRODUCTION, "SUPABASE_PUBLISHABLE_KEY": key})

    assert settings.supabase_publishable_key.get_secret_value() == key


@pytest.mark.parametrize(
    "claims",
    [
        {"role": "service_role"},
        {"role": "authenticated"},
        {"role": "ANON"},
        {"role": ""},
        {"sub": "someone"},
    ],
)
def test_a_publishable_key_that_is_a_jwt_for_another_role_is_refused(
    claims: dict[str, str],
) -> None:
    key = a_jwt(**claims)

    message = refusal({**PRODUCTION, "SUPABASE_PUBLISHABLE_KEY": key})

    assert "SUPABASE_PUBLISHABLE_KEY: " in message
    assert all(part not in message for part in key.split("."))


def test_development_keeps_the_generic_import_user_agent_by_default() -> None:
    assert load_settings(DEVELOPMENT).import_user_agent == DEFAULT_USER_AGENT


@pytest.mark.parametrize("value", [None, "", "  ", DEFAULT_USER_AGENT])
def test_production_refuses_the_default_import_user_agent_without_printing_it(
    value: str | None,
) -> None:
    env = {k: v for k, v in PRODUCTION.items() if k != "IMPORT_USER_AGENT"}
    if value is not None:
        env["IMPORT_USER_AGENT"] = value

    message = refusal(env)

    assert "IMPORT_USER_AGENT: " in message
    assert DEFAULT_USER_AGENT not in message


def test_production_accepts_a_user_agent_that_only_starts_like_the_default() -> None:
    value = f"{DEFAULT_USER_AGENT} (+https://app.example.com)"

    settings = load_settings({**PRODUCTION, "IMPORT_USER_AGENT": value})

    assert settings.import_user_agent == value


def test_the_import_user_agent_can_name_the_app_and_a_contact() -> None:
    value = "chess-coach/1.0 (+https://app.example.com)"

    settings = load_settings({**PRODUCTION, "IMPORT_USER_AGENT": value})

    assert settings.import_user_agent == value


@pytest.mark.parametrize(
    "value",
    [
        f"{CANARY}\r\nX-Injected: 1",
        f"{CANARY}\nx",
        f"{CANARY}\x00",
        f"{CANARY}\u00e9",
        CANARY * 20,
    ],
)
def test_an_import_user_agent_that_could_split_a_header_is_refused(value: str) -> None:
    message = refusal({**PRODUCTION, "IMPORT_USER_AGENT": value})

    assert "IMPORT_USER_AGENT: " in message
    assert CANARY not in message


@pytest.mark.parametrize(
    "url",
    [
        "redis://default:pw@redis.railway.internal:6379/0",
        "redis://:pw@redis.railway.internal:6379/0",
        "redis://:pw@Redis.Railway.Internal:6379/0",
        "redis://:pw@a.b.railway.internal/0",
    ],
)
def test_production_accepts_plain_redis_on_the_railway_private_network_with_a_password(
    url: str,
) -> None:
    settings = load_settings({**PRODUCTION, "REDIS_URL": url})

    assert settings.redis_url.get_secret_value() == url


@pytest.mark.parametrize(
    "url",
    [
        "redis://default:pw@redis.railway.internal:6379/0",
        "redis://:pw@evil.com\\@redis.railway.internal:6379/0",
        "redis://:p@w@redis.railway.internal:6379/0",
    ],
)
def test_the_host_that_is_checked_is_the_host_the_redis_client_connects_to(
    url: str,
) -> None:
    load_settings({**PRODUCTION, "REDIS_URL": url})

    connection = Redis.from_url(url).connection_pool.connection_kwargs
    assert connection["host"] == "redis.railway.internal"


@pytest.mark.parametrize(
    "url",
    [
        "redis://default:pw@example.com%00.railway.internal:6379/0",
        "redis://default:pw@fable-valkey%00.railway.internal:6379/0",
        "redis://:pw@example.com%2F.railway.internal:6379/0",
        "redis://:pw@example.com%2f.railway.internal:6379/0",
        "redis://:pw@example.com%23.railway.internal:6379/0",
        "redis://:pw@example.com%20.railway.internal:6379/0",
        "redis://:pw@example.com%40.railway.internal:6379/0",
        "redis://:pw@example.com%5C.railway.internal:6379/0",
        "redis://:pw@example.com%2500.railway.internal:6379/0",
        "redis://:pw@[::1%25.railway.internal]:6379/0",
        "redis://:pw@redis_1.railway.internal:6379/0",
        "redis://:pw@redis..railway.internal:6379/0",
        "redis://:pw@.railway.internal:6379/0",
        "redis://:pw@-.railway.internal:6379/0",
        "redis://:pw@é.railway.internal:6379/0",
    ],
)
def test_a_host_that_the_redis_client_decodes_into_another_name_is_refused(
    url: str,
) -> None:
    assert "REDIS_URL: " in refusal({**PRODUCTION, "REDIS_URL": url})


@pytest.mark.parametrize("env", [PRODUCTION, DEVELOPMENT])
def test_the_llm_provider_is_none_unless_set_and_none_is_accepted(
    env: dict[str, str],
) -> None:
    assert load_settings(env).llm_provider == "none"
    assert load_settings({**env, "LLM_PROVIDER": "none"}).llm_provider == "none"
    assert load_settings({**env, "LLM_PROVIDER": " "}).llm_provider == "none"


@pytest.mark.parametrize("env", [PRODUCTION, DEVELOPMENT])
@pytest.mark.parametrize("name", ["fake", "Fake", "FAKE", "groq", "cloudflare", "None"])
def test_no_other_value_is_accepted_for_the_llm_provider_in_any_environment(
    env: dict[str, str], name: str
) -> None:
    assert "LLM_PROVIDER: " in refusal({**env, "LLM_PROVIDER": name})


def test_production_takes_the_gateway_on_the_railway_private_network() -> None:
    settings = load_settings({**PRODUCTION, **GATEWAY})

    assert settings.llm_provider == "gateway"
    assert settings.gateway_url == GATEWAY_URL
    assert settings.gateway_token is not None
    assert settings.gateway_token.get_secret_value() == GATEWAY_TOKEN


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("http://localhost:8081", "http://localhost:8081"),
        ("http://127.0.0.1:8080", "http://127.0.0.1:8080"),
        ("http://LocalHost:8080", "http://localhost:8080"),
    ],
)
def test_development_takes_the_gateway_on_localhost(url: str, kept: str) -> None:
    settings = load_settings({**DEVELOPMENT, **GATEWAY, "GATEWAY_URL": url})

    assert settings.gateway_url == kept


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("http://Llm-Gateway.Railway.Internal:8080", GATEWAY_URL),
        ("http://a.b.railway.internal:1", "http://a.b.railway.internal:1"),
        ("http://x.railway.internal:65535", "http://x.railway.internal:65535"),
    ],
)
def test_the_gateway_origin_is_normalised(url: str, kept: str) -> None:
    settings = load_settings({**PRODUCTION, **GATEWAY, "GATEWAY_URL": url})

    assert settings.gateway_url == kept


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "https://llm-gateway.railway.internal:8080",
        "http://llm-gateway.up.railway.app:8080",
        "http://evil.com:8080",
        "http://evil.com:8080#@llm-gateway.railway.internal:8080",
        "http://:pw@llm-gateway.railway.internal:8080",
        "http://user@llm-gateway.railway.internal:8080",
        "http://evil.com@llm-gateway.railway.internal:8080",
        "http://llm-gateway.railway.internal",
        "http://llm-gateway.railway.internal:",
        "http://llm-gateway.railway.internal:0",
        "http://llm-gateway.railway.internal:08080",
        "http://llm-gateway.railway.internal:65536",
        "http://llm-gateway.railway.internal:123456",
        "http://llm-gateway.railway.internal:80a",
        "http://llm-gateway.railway.internal:8080/",
        "http://llm-gateway.railway.internal:8080/v1",
        "http://llm-gateway.railway.internal:8080/?a=b",
        "http://llm-gateway.railway.internal:8080#x",
        "http://llm-gateway.railway.internal.:8080",
        "http://llm-gateway.railway.internal.evil.com:8080",
        "http://notrailway.internal:8080",
        "http://railway.internal:8080",
        "http://.railway.internal:8080",
        "http://-.railway.internal:8080",
        "http://a..railway.internal:8080",
        "http://a_b.railway.internal:8080",
        "http://a%2e.railway.internal:8080",
        "http://a%00.railway.internal:8080",
        "http://[::1]:8080",
        "http://é.railway.internal:8080",
        "http://llm gateway.railway.internal:8080",
        "ftp://llm-gateway.railway.internal:8080",
        "llm-gateway.railway.internal:8080",
        "//llm-gateway.railway.internal:8080",
    ],
)
def test_production_refuses_a_gateway_that_is_not_a_railway_private_host_and_port(
    url: str,
) -> None:
    message = refusal({**PRODUCTION, **GATEWAY, "GATEWAY_URL": url})

    assert "GATEWAY_URL: must be http://<name>.railway.internal:<port>" in message
    assert GATEWAY_TOKEN not in message


@pytest.mark.parametrize(
    "url",
    [
        GATEWAY_URL,
        "https://localhost:8080",
        "http://localhost",
        "http://localhost:8080/",
        "http://localhost:8080/v1",
        "http://[::1]:8080",
        "http://0.0.0.0:8080",
        "http://localhost.evil.com:8080",
        "http://evil.com:8080",
    ],
)
def test_development_refuses_a_gateway_that_is_not_on_localhost(url: str) -> None:
    message = refusal({**DEVELOPMENT, **GATEWAY, "GATEWAY_URL": url})

    assert "GATEWAY_URL: must be http://localhost:<port>" in message


@pytest.mark.parametrize("size", [43, 44, 100, 256])
def test_the_gateway_token_takes_43_to_256_letters_digits_hyphens_and_underscores(
    size: int,
) -> None:
    token = ("Ab0-_" * 60)[:size]

    settings = load_settings({**PRODUCTION, **GATEWAY, "GATEWAY_TOKEN": token})

    assert settings.gateway_token is not None
    assert settings.gateway_token.get_secret_value() == token


@pytest.mark.parametrize(
    "token",
    [
        CANARY,
        "a" * 42,
        "a" * 257,
        f"{CANARY}-{'a' * 40} x",
        f"{CANARY}-{'a' * 40}=",
        f"{CANARY}-{'a' * 40}+",
        f"{CANARY}-{'a' * 40}/",
        f"{CANARY}-{'a' * 40}.",
        f"{CANARY}-{'a' * 40}\u00e9",
        f"{CANARY}-{'a' * 40}\nX-Injected: 1",
    ],
)
def test_a_gateway_token_of_another_shape_is_refused_without_being_printed(
    token: str,
) -> None:
    message = refusal({**PRODUCTION, **GATEWAY, "GATEWAY_TOKEN": token})

    assert "GATEWAY_TOKEN: must be 43 to 256 letters, digits, - or _" in message
    assert CANARY not in message


def test_the_gateway_provider_needs_both_the_url_and_the_token() -> None:
    both = refusal({**PRODUCTION, "LLM_PROVIDER": "gateway"})
    no_token = refusal({**PRODUCTION, **GATEWAY, "GATEWAY_TOKEN": " "})
    no_url = refusal({**DEVELOPMENT, **LOCAL_GATEWAY, "GATEWAY_URL": ""})

    assert "GATEWAY_URL: must be set when LLM_PROVIDER is gateway" in both
    assert "GATEWAY_TOKEN: must be set when LLM_PROVIDER is gateway" in both
    assert "GATEWAY_TOKEN: must be set when LLM_PROVIDER is gateway" in no_token
    assert "GATEWAY_URL: must be set when LLM_PROVIDER is gateway" in no_url


@pytest.mark.parametrize("provider", [{}, {"LLM_PROVIDER": "none"}])
def test_the_url_and_the_token_may_stay_set_when_the_provider_is_none(
    provider: dict[str, str],
) -> None:
    present = {"GATEWAY_URL": GATEWAY_URL, "GATEWAY_TOKEN": GATEWAY_TOKEN}

    settings = load_settings({**PRODUCTION, **present, **provider})

    assert settings.llm_provider == "none"
    assert settings.gateway_url == GATEWAY_URL
    assert settings.gateway_token is not None
    assert settings.gateway_token.get_secret_value() == GATEWAY_TOKEN


@pytest.mark.parametrize("env", [PRODUCTION, DEVELOPMENT])
def test_switching_only_the_provider_to_none_keeps_the_settings_valid(
    env: dict[str, str],
) -> None:
    gateway = {**env, **(LOCAL_GATEWAY if env is DEVELOPMENT else GATEWAY)}

    assert load_settings(gateway).llm_provider == "gateway"
    assert load_settings({**gateway, "LLM_PROVIDER": "none"}).llm_provider == "none"
    assert (
        load_settings(
            {k: v for k, v in gateway.items() if k != "LLM_PROVIDER"}
        ).llm_provider
        == "none"
    )


@pytest.mark.parametrize("provider", ["none", ""])
def test_a_url_or_token_that_is_present_is_checked_with_no_provider_too(
    provider: str,
) -> None:
    bad_url = refusal(
        {
            **PRODUCTION,
            **GATEWAY,
            "LLM_PROVIDER": provider,
            "GATEWAY_URL": "https://evil.com:8080",
        }
    )
    bad_token = refusal(
        {**PRODUCTION, **GATEWAY, "LLM_PROVIDER": provider, "GATEWAY_TOKEN": CANARY}
    )

    assert "GATEWAY_URL: must be http://<name>.railway.internal:<port>" in bad_url
    assert "GATEWAY_TOKEN: must be 43 to 256 letters, digits, - or _" in bad_token
    assert CANARY not in bad_token


def test_no_provider_needs_neither_the_url_nor_the_token() -> None:
    for env in (PRODUCTION, DEVELOPMENT):
        settings = load_settings(env)

        assert settings.gateway_url is None
        assert settings.gateway_token is None


def test_the_gateway_token_never_shows_in_a_repr_a_str_or_a_dump() -> None:
    settings = load_settings({**PRODUCTION, **GATEWAY})

    for shown in (repr(settings), str(settings), settings.model_dump_json()):
        assert GATEWAY_TOKEN not in shown
    assert GATEWAY_TOKEN not in str(settings.model_dump())
    assert GATEWAY_TOKEN not in repr(settings.gateway_token)


@pytest.mark.parametrize("env", [PRODUCTION, DEVELOPMENT])
def test_the_gateway_provider_is_accepted_in_both_environments(
    env: dict[str, str],
) -> None:
    local = env is DEVELOPMENT
    settings = load_settings({**env, **(LOCAL_GATEWAY if local else GATEWAY)})

    assert settings.llm_provider == "gateway"
