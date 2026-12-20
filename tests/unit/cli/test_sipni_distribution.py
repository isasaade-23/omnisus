"""A scheduled SI-PNI refresh, using the recorded excerpt and two subsets of it."""

import json
from pathlib import Path

import omnisus as sus
from tests.unit.cli.test_main import app, runner
from tests.unit.sources.sipni.test_sipni import EXCERPT, _cut, _serve


def test_refresh_keeps_history_and_refuses_a_lost_year(tmp_path, monkeypatch):
    target = f"ducklake:{tmp_path}/coverage.ducklake"
    cmd = ["export-sipni", str(tmp_path / "out"), "--target", target]

    def run(*options):
        result = runner.invoke(app, [*cmd, *options])
        assert result.exit_code == 0, result.exception
        return Path(result.stdout.strip().splitlines()[-1])

    _serve(monkeypatch, EXCERPT.read_bytes())
    first = run("--refresh")
    assert sum(f["rows"] for f in json.loads(first.read_bytes())["files"]) == 855
    assert run("--refresh") == first
    assert run() == first

    _serve(monkeypatch, _cut("150475"))
    second = run("--refresh")
    assert sum(f["rows"] for f in json.loads(second.read_bytes())["files"]) == 196
    assert first != second and first.is_file()
    assert run("--snapshot-id", str(json.loads(first.read_bytes())["snapshot_id"])) == first
    assert runner.invoke(app, [*cmd, "--refresh", "--snapshot-id", "1"]).exit_code == 2

    _serve(monkeypatch, _cut("510183"))
    result = runner.invoke(app, [*cmd, "--refresh"])
    assert result.exit_code != 0 and "missing" in result.output
    assert run() == second
    with sus.LakeReader(target) as lake:
        assert len([p for p in lake.publications() if p["active"]]) == 12
