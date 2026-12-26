"""examples/login_2fa.py: demo vs login mode, and the password never lands in the task the model sees."""
import importlib.util
import pathlib

import pytest

spec = importlib.util.spec_from_file_location(
    "login_2fa", pathlib.Path(__file__).resolve().parents[1] / "examples" / "login_2fa.py"
)
login_2fa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(login_2fa)

LOGIN_ENV = {
    "HUMANLESS_API_KEY": "hl_live_x",
    "HUMANLESS_IDENTITY_ID": "idt_123",
    "APP_URL": "https://portal.example.com/login?next=/home",
    "SITE_USERNAME": "ops@example.com",
    "SITE_PASSWORD": "pw-not-for-the-model",
}


def test_demo_mode_without_identity():
    task, secrets = login_2fa.plan({})
    assert secrets is None
    assert login_2fa.DEMO_URL in task and "since_unix_ms" in task and "wait_for_verification_code" in task


def test_login_mode_scopes_secrets_to_origin_and_keeps_password_out_of_task():
    task, secrets = login_2fa.plan(LOGIN_ENV)
    assert secrets == {"https://portal.example.com": {"site_username": "ops@example.com", "site_password": "pw-not-for-the-model"}}
    assert "pw-not-for-the-model" not in task and "ops@example.com" not in task
    assert "<secret>site_password</secret>" in task and '"idt_123"' in task and "since_unix_ms" in task
    assert "get_authenticator_code" in task


@pytest.mark.parametrize("drop", ["HUMANLESS_API_KEY", "SITE_USERNAME", "SITE_PASSWORD"])
def test_login_mode_requires_real_key_and_credentials(drop):
    env = {k: v for k, v in LOGIN_ENV.items() if k != drop}
    with pytest.raises(SystemExit, match=drop):
        login_2fa.plan(env)


@pytest.mark.parametrize("env", [{}, LOGIN_ENV])
def test_tasks_take_since_from_the_clock_action_not_the_model(env):
    task, _ = login_2fa.plan(env)
    assert "call now_unix_ms" in task and "note the current time" not in task


async def test_now_unix_ms_returns_the_real_clock():
    import time

    from browser_use import Tools

    tools = login_2fa.add_clock(Tools())
    action = {t.name: t for t in tools.functions}["now_unix_ms"]
    assert action.function_schema.json_schema.get("properties", {}) == {}
    before = int(time.time() * 1000)
    out = await action.function()
    after = int(time.time() * 1000)
    assert before <= out["unix_ms"] <= after
