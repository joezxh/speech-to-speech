from pathlib import Path

SCRIPT = (Path(__file__).parents[1] / "manifests/postgres-sts-patch.yaml").read_text()


def test_init_script_skips_rebuild_when_promoted():
    assert "promoted" in SCRIPT
    assert "standby.signal" in SCRIPT
    assert "-z" in SCRIPT and "-f" in SCRIPT


def test_init_script_does_not_unconditionally_rm_pgdata():
    lines = SCRIPT.splitlines()
    rm_lines = [i for i, line in enumerate(lines) if "rm -rf" in line and "PGDATA" in line]
    assert rm_lines, "expected a guarded rm -rf in init script"
    for i in rm_lines:
        block = "\n".join(lines[max(0, i - 6):i])
        assert "if " in block, f"rm -rf at line {i} is not guarded by an if"
