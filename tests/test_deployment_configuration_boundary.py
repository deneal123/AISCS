"""Скрипты сборки и запуска: нативный вывод Docker, приватный preflight, коды возврата.

Конфигураций ровно две, поэтому здесь проверяется не выбор оверлея, а то, что
обёртка не прячет отказ Docker, не печатает значения секретов и не начинает
изменять стек, если конфигурация невалидна.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def harness(tmp_path, mode, *, config_fail=False, build_fail=False, start_fail=False,
            diagnostic=None, native_progress=""):
    if not (ROOT / "docker" / "build.sh").is_file():
        pytest.skip("root deployment scripts are not shipped in standalone backend")
    bash = Path("C:/Program Files/Git/bin/bash.exe") if os.name == "nt" else shutil.which("bash")
    if not bash or not Path(bash).is_file():
        pytest.skip("Bash shell required")
    folder = tmp_path / "docker"
    folder.mkdir(parents=True)
    for script in ("build.sh", "run.sh", "compose_preflight.sh", "sync_env.py"):
        shutil.copyfile(ROOT / "docker" / script, folder / script)
    (folder / f".env.{mode}").write_text(
        "MINIO__ACCESS_KEY=fixture-access\n"
        "MINIO__SECRET_KEY=fixture-secret\n"
        "GENERATOR_TOKEN=fixture-token\n",
        encoding="utf-8",
    )
    (folder / ".env.example").write_text("GENERATOR_TOKEN=\n", encoding="utf-8")
    (folder / ("docker-compose.dev.yaml" if mode == "dev" else "docker-compose.yaml")).write_text(
        "{}", encoding="utf-8"
    )
    # Прод-предохранитель требует TLS-сертификат того же домена.
    certs = tmp_path / "infra" / "nginx" / "certs"
    certs.mkdir(parents=True)
    (certs / "certificate.pem").write_text("fixture-certificate\n", encoding="utf-8")
    (certs / "private.pem").write_text("fixture-private-key\n", encoding="utf-8")
    tools = tmp_path / "bin"
    tools.mkdir()
    fake = tools / "docker"
    fake.write_text(
        '#!/bin/bash\nprintf "%s\\n" "$*" >> "$PROBE_LOG"\ncase "$*" in\n'
        ' *"config --quiet"*)\n'
        '  if [ "$PROBE_CONFIG_FAIL" = 1 ]; then\n'
        '    printf "%s\\n" "$PROBE_DIAGNOSTIC" >&2; exit 17; fi\n'
        '  exit 0;;\n'
        ' *" build"*|*"build "*)\n'
        '  if [ "$PROBE_BUILD_FAIL" = 1 ]; then echo fixture-build-error >&2; exit 18; fi\n'
        '  exit 0;;\n'
        ' *"up -d --remove-orphans"*)\n'
        '  printf "%s\\n" "$PROBE_EXTRA_PROGRESS"\n'
        '  if [ "$PROBE_START_FAIL" = 1 ]; then echo fixture-native-docker-error >&2; exit 19; fi\n'
        '  exit 0;;\n'
        ' *) exit 0;;\n'
        "esac\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    log = tmp_path / "commands"
    env = dict(
        os.environ,
        PROBE_LOG=log.as_posix(),
        PROBE_CONFIG_FAIL=str(int(config_fail)),
        PROBE_BUILD_FAIL=str(int(build_fail)),
        PROBE_START_FAIL=str(int(start_fail)),
        PROBE_DIAGNOSTIC=diagnostic or "private-config-marker",
        PROBE_EXTRA_PROGRESS=native_progress,
    )
    prefix = (
        'export PATH="$(cygpath -u "$1"):$PATH";' if os.name == "nt" else 'export PATH="$1:$PATH";'
    )

    def run(script, action=None):
        arguments = [
            str(bash), "--noprofile", "--norc", "-c",
            prefix + 'shift; exec bash "$@"',
            "--", tools.as_posix(), (folder / script).as_posix(), "--" + mode,
            *([action] if action else []),
        ]
        result = subprocess.run(arguments, env=env, capture_output=True, timeout=30, check=False)
        return result, log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    return run


@pytest.mark.parametrize("mode", ["dev", "prod"])
def test_startup_brings_the_stack_up_then_waits(tmp_path, mode):
    result, commands = harness(tmp_path, mode)("run.sh")
    assert result.returncode == 0
    up = [i for i, command in enumerate(commands) if "up -d --remove-orphans" in command]
    assert len(up) == 1
    wait = [i for i, command in enumerate(commands) if "--wait --wait-timeout 180" in command]
    assert len(wait) == 1 and up[0] < wait[0]


@pytest.mark.parametrize("mode", ["dev", "prod"])
def test_native_docker_output_and_exit_code_are_preserved(tmp_path, mode):
    native = "\x1b[32m[+] Running 2/2\x1b[0m\r\n ✔ Container aspa-build-backend-1 Started\n"
    result, _ = harness(tmp_path, mode, start_fail=True, native_progress=native)("run.sh")
    output = result.stdout + result.stderr
    assert result.returncode == 19, "код возврата Docker не должен подменяться на 1"
    assert b"code=compose_up_failed" in output
    assert b"fixture-native-docker-error" in result.stderr
    assert native.encode() in output


@pytest.mark.parametrize("mode", ["dev", "prod"])
@pytest.mark.parametrize("script", ["build.sh", "run.sh"])
def test_invalid_configuration_fails_before_mutation_without_raw_detail(tmp_path, mode, script):
    result, commands = harness(tmp_path, mode, config_fail=True,
                              diagnostic="required variable X: postgres://u:private-config-marker@h/db")(script)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert b"private-config-marker" not in output
    assert b"code=" in output
    assert not any(" build" in line or " up " in line for line in commands)


@pytest.mark.parametrize("script", ["build.sh", "run.sh"])
@pytest.mark.parametrize("key", ["MINIO__SECRET_KEY", "GENERATOR_TOKEN", "PG__PASSWORD"])
def test_missing_required_key_is_named_without_values(tmp_path, script, key):
    diagnostic = (
        "failed to read .env.prod: required variable " + key
        + " is missing a value: postgres://user:private-config-marker@host/db"
    )
    result, commands = harness(tmp_path, "prod", config_fail=True, diagnostic=diagnostic)(script)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert b"code=missing_required_variable" in output
    assert ("variable=" + key).encode() in output
    for private in (b"private-config-marker", b"postgres://", b"host/db"):
        assert private not in output
    assert not any(" build" in line or " up " in line for line in commands)


@pytest.mark.parametrize("script", ["build.sh", "run.sh"])
def test_unknown_variable_name_is_never_projected(tmp_path, script):
    result, _ = harness(
        tmp_path, "prod", config_fail=True,
        diagnostic=(
            "required variable PRIVATE_CUSTOM_MARKER is missing a value: private-config-marker"
        ),
    )(script)
    output = result.stdout + result.stderr
    assert b"code=invalid_configuration" in output
    assert b"PRIVATE_CUSTOM_MARKER" not in output
    assert b"private-config-marker" not in output


def test_production_refuses_to_start_without_tls_certificate(tmp_path):
    run = harness(tmp_path, "prod")
    (tmp_path / "infra" / "nginx" / "certs" / "private.pem").unlink()
    result, commands = run("run.sh")
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert b"code=aiscs_tls_missing" in output
    assert not any(" up " in line for line in commands)


@pytest.mark.parametrize("mode", ["dev", "prod"])
def test_readonly_actions_do_not_touch_the_stack_or_env(tmp_path, mode):
    for action in ("--status", "--logs", "--stop"):
        run = harness(tmp_path / action.strip("-"), mode)
        folder = tmp_path / action.strip("-") / "docker"
        original = (folder / f".env.{mode}").read_bytes()
        result, commands = run("run.sh", action)
        assert result.returncode == 0
        assert not any(" build" in line or " up " in line for line in commands)
        assert (folder / f".env.{mode}").read_bytes() == original
        assert not list(folder.glob(f".env.{mode}.backup-*"))


@pytest.mark.parametrize("mode", ["dev", "prod"])
def test_build_validates_configuration_before_building(tmp_path, mode):
    result, commands = harness(tmp_path, mode)("build.sh")
    assert result.returncode == 0
    config = next(i for i, command in enumerate(commands) if "config --quiet" in command)
    build = next(i for i, command in enumerate(commands) if " build" in command)
    assert config < build
    assert not any(" up " in line for line in commands)


def test_build_failure_keeps_native_exit_code(tmp_path):
    result, _ = harness(tmp_path, "prod", build_fail=True)("build.sh")
    assert result.returncode == 18
    assert b"code=compose_build_failed" in result.stdout + result.stderr


def test_env_drift_warning_names_missing_keys_without_values(tmp_path):
    run = harness(tmp_path, "dev")
    folder = tmp_path / "docker"
    (folder / ".env.example").write_text(
        "GENERATOR_TOKEN=\nPRIVATE_EXTRA_KEY=\n", encoding="utf-8"
    )
    result, _ = run("run.sh")
    output = result.stdout.decode(errors="replace")
    assert "code=env_drift" in output
    assert "PRIVATE_EXTRA_KEY" in output

