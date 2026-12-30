"""Safety boundaries for the shared, build-only Forgejo builder."""

from pathlib import Path
from shlex import split

import yaml

CI = Path(__file__).resolve().parents[2] / ".forgejo/workflows/ci.yml"


def test_image_job_requires_a_configured_builder_and_trusted_event():
    job = yaml.safe_load(CI.read_text())["jobs"]["image"]
    assert set(job["needs"]) == {"backend", "frontend"}
    assert job["if"] == (
        "(github.event_name == 'push' || github.event_name == 'workflow_dispatch') "
        "&& vars.FINALARR_BUILDKIT_ADDR != ''"
    )
    assert job["env"]["BUILDKIT_HOST"] == "${{ vars.FINALARR_BUILDKIT_ADDR }}"
    assert "docker.sock" not in str(job)
    assert "continue-on-error" not in job


def test_image_check_has_no_export_and_builds_only_amd64():
    steps = yaml.safe_load(CI.read_text())["jobs"]["image"]["steps"]
    install, build = [step["run"] for step in steps if "run" in step]
    assert install.index("sha256sum") < install.index("tar -x")
    args = split(build)
    assert args[:4] == ["buildctl", "--addr", "$BUILDKIT_HOST", "build"]
    assert [a for a in args if a.startswith("platform=")] == ["platform=linux/amd64"]
    assert "dockerfile.v0" in args
    assert not any(a.startswith(("--output", "-o", "--export-cache", "push=")) for a in args)
