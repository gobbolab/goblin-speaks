import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

LAUNCHER = Path(__file__).resolve().parent.parent / "linux" / "launcher.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs bash")


def run_launcher(tmp_path, script, **env):
    stub = tmp_path / "stub"
    stub.write_text("#!/bin/bash\n" + script)
    stub.chmod(0o755)
    counter = tmp_path / "count"
    environment = dict(os.environ, GOBLIN_HOME=str(tmp_path), GOBLIN_EXEC=str(stub), COUNT=str(counter),
                       GOBLIN_RESTART_DELAYS="0", **env)
    result = subprocess.run(["bash", str(LAUNCHER)], env=environment, capture_output=True, text=True, timeout=30)
    runs = int(counter.read_text()) if counter.exists() else 0
    return result, runs


COUNTING = 'n=$(cat "$COUNT" 2>/dev/null || echo 0); echo $((n+1)) > "$COUNT"\n'


def test_normal_stop_is_not_restarted(tmp_path):
    result, runs = run_launcher(tmp_path, COUNTING + "exit 0\n")
    assert result.returncode == 0 and runs == 1


def test_config_problem_is_not_restarted(tmp_path):
    result, runs = run_launcher(tmp_path, COUNTING + "exit 1\n")
    assert result.returncode == 1 and runs == 1
    assert "Not restarting" in result.stdout


def test_crash_restarts_until_it_works(tmp_path):
    script = COUNTING + '[ "$(cat "$COUNT")" -ge 3 ] && exit 0\nexit 70\n'
    result, runs = run_launcher(tmp_path, script)
    assert result.returncode == 0 and runs == 3
    assert result.stdout.count("crashed") == 2


def test_gives_up_after_repeated_quick_crashes(tmp_path):
    result, runs = run_launcher(tmp_path, COUNTING + "exit 70\n", GOBLIN_MAX_QUICK_CRASHES="4")
    assert result.returncode == 70 and runs == 4
    assert "Giving up" in result.stdout


def test_missing_executable(tmp_path):
    environment = dict(os.environ, GOBLIN_HOME=str(tmp_path), GOBLIN_EXEC=str(tmp_path / "nope"))
    result = subprocess.run(["bash", str(LAUNCHER)], env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1


def test_terminate_stops_child_and_launcher(tmp_path):
    stub = tmp_path / "stub"
    stub.write_text("#!/bin/bash\ntrap 'exit 0' TERM\nwhile true; do sleep 0.1; done\n")
    stub.chmod(0o755)
    environment = dict(os.environ, GOBLIN_HOME=str(tmp_path), GOBLIN_EXEC=str(stub), GOBLIN_RESTART_DELAYS="0")
    process = subprocess.Popen(["bash", str(LAUNCHER)], env=environment, stdout=subprocess.PIPE, text=True)
    process.stdout.readline()       # "Starting application..."
    import time
    time.sleep(0.5)
    process.terminate()
    assert process.wait(timeout=15) == 0


def test_the_log_file_has_every_line_with_a_time_and_survives_a_crash(tmp_path):
    log = tmp_path / "logs" / "goblin.log"
    script = COUNTING + 'echo "app says hi"; echo "oops" >&2\n[ "$(cat "$COUNT")" -ge 2 ] && exit 0\nexit 70\n'
    result, runs = run_launcher(tmp_path, script, GOBLIN_LOG_FILE=str(log))
    assert result.returncode == 0 and runs == 2
    lines = log.read_text().splitlines()
    assert all(re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", line) for line in lines)
    text = log.read_text()
    assert text.count("app says hi") == 2 and "oops" in text and "crashed (exit code 70)" in text and "Stopped." in text
    assert "app says hi" in result.stdout           # the screen still shows it


def test_a_big_log_is_rotated_at_start_and_an_unwritable_one_is_not_fatal(tmp_path):
    log = tmp_path / "goblin.log"
    log.write_text("x" * 100)
    result, _ = run_launcher(tmp_path, COUNTING + "exit 0\n", GOBLIN_LOG_FILE=str(log), GOBLIN_LOG_MAX_BYTES="50")
    assert (tmp_path / "goblin.log.1").read_text() == "x" * 100 and "Starting application" in log.read_text()
    blocked = tmp_path / "file"
    blocked.write_text("")
    result, runs = run_launcher(tmp_path, COUNTING + "exit 0\n", GOBLIN_LOG_FILE=str(blocked / "sub" / "g.log"))
    assert result.returncode == 0 and "not being logged" in result.stdout


@pytest.mark.parametrize("kind", ["file", "link", "none"])
def test_an_old_unit_in_etc_is_moved_aside_on_install(tmp_path, kind):
    postinst = (LAUNCHER.parent / "debian" / "postinst").read_text()
    step = re.search(r"    OLD_UNIT=.*?\n    fi\n", postinst, re.S).group(0)
    assert postinst.index(step) < postinst.index("systemctl daemon-reload")
    unit = tmp_path / "goblin.service"
    if kind == "file":
        unit.write_text("stale")
    elif kind == "link":
        unit.symlink_to("/dev/null")        # masked on purpose
    step = step.replace("/etc/systemd/system/goblin.service", str(unit))
    subprocess.run(["bash", "-ec", step], check=True, capture_output=True, timeout=30)
    assert unit.is_symlink() == (kind == "link") and unit.exists() == (kind == "link")
    assert (tmp_path / "goblin.service.old").exists() == (kind == "file")
