"""Protect complete artifact builds from stale assets and missing prerequisites."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location(
    "camply_build",
    Path(__file__).resolve().parents[1] / "src" / "hatchling" / "plugin.py",
)
assert spec is not None and spec.loader is not None
hook_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook_module)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Supply synthetic source inputs without copying dependencies or actual secrets."""
    for name in hook_module.ROOT_INPUTS:
        target_path = tmp_path / name
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text("synthetic input", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "camply"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "version": "1.2.3",
                "engines": {"node": ">=24"},
                "packageManager": "pnpm@12.22.0",
            }
        ),
        encoding="utf-8",
    )
    frontend = tmp_path / "src/frontend"
    frontend.mkdir(parents=True, exist_ok=True)
    (frontend / "main.tsx").write_text("synthetic frontend", encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "index.md").write_text("# Synthetic documentation", encoding="utf-8")
    return tmp_path


def build_hook(project: Path, target: str = "wheel") -> Any:
    """Create a hook independent of Hatch's unrelated metadata machinery."""
    return hook_module.FrontendBuildHook(str(project), {}, None, None, "dist", target)


def _mock_tools(
    monkeypatch: pytest.MonkeyPatch,
    *,
    available: dict[str, str | None],
    versions: dict[str, str | None] | None = None,
) -> None:
    """Stub executable discovery and ``--version`` probes for toolchain tests."""
    tool_versions = versions or {}
    monkeypatch.setattr(hook_module.shutil, "which", available.get)
    monkeypatch.setattr(hook_module, "_tool_version", tool_versions.get)


def prepare(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate compilation while exercising real manifest and archive mappings."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node", "pnpm": "/synthetic/pnpm"},
        versions={"/synthetic/node": "v24.22.1", "/synthetic/pnpm": "12.22.0"},
    )

    def compile_assets(*args: Any, **kwargs: Any) -> None:
        """Write representative build outputs during the synthetic build command."""
        assert kwargs["env"]["CAMPLY_STANDALONE_BUILD"] == "1"
        assert kwargs["env"]["VITE_API_URL"] == "/api"
        assert "VITE_UNSUPPORTED_PRIVATE" not in kwargs["env"]
        if args[0][1:] == ["install", "--frozen-lockfile"]:
            return
        assert args[0][1:] == ["run", "build"]
        assets = project / "build/frontend/assets"
        assets.mkdir(parents=True)
        (assets / "map-worker.js").write_text("synthetic worker", encoding="utf-8")
        (project / "build/frontend/index.html").write_text(
            "synthetic page", encoding="utf-8"
        )
        docs = project / "build/frontend/docs"
        docs.mkdir()
        (docs / "index.html").write_text("synthetic documentation", encoding="utf-8")
        (docs / "404.html").write_text("synthetic 404", encoding="utf-8")

    monkeypatch.setattr(hook_module.subprocess, "run", compile_assets)
    build_hook(project).initialize("standard", {"force_include": {}})


def test_editable_does_not_probe_javascript(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Editable installs remain usable on Python-only development environments."""
    probe = Mock(side_effect=AssertionError("JavaScript must not be inspected"))
    monkeypatch.setattr(hook_module.shutil, "which", probe)
    build_hook(project).initialize("editable", {})
    probe.assert_not_called()


def test_read_frontend_spec_strips_corepack_hash(project: Path) -> None:
    """Corepack integrity suffixes in packageManager do not break version parsing."""
    (project / "package.json").write_text(
        json.dumps(
            {
                "version": "1.2.3",
                "engines": {"node": ">=24.0.0"},
                "packageManager": "pnpm@12.22.0+sha256.abcdef",
            }
        ),
        encoding="utf-8",
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert frontend_spec.min_node_major == 24
    assert frontend_spec.pnpm_version == "12.22.0"
    assert frontend_spec.package_manager == "pnpm@12.22.0+sha256.abcdef"


def test_resolve_uses_matching_host_pnpm(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Host Node >= 24 with the pinned pnpm runs pnpm directly without wrappers."""
    _mock_tools(
        monkeypatch,
        available={
            "node": "/synthetic/node",
            "pnpm": "/synthetic/pnpm",
            "npx": "/synthetic/npx",
        },
        versions={"/synthetic/node": "v24.22.1", "/synthetic/pnpm": "12.22.0"},
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert hook_module.resolve_pnpm_command(frontend_spec) == ["/synthetic/pnpm"]


@pytest.mark.parametrize(
    ("pnpm_path", "pnpm_version"),
    [
        (None, None),
        ("/synthetic/pnpm", "9.15.0"),
        ("/synthetic/pnpm", "12.1.0"),
    ],
)
def test_resolve_falls_back_to_npx_when_pnpm_missing_or_mismatched(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    pnpm_path: str | None,
    pnpm_version: str | None,
) -> None:
    """Host Node >= 24 uses ``npx --yes pnpm@<pinned>`` when pnpm is absent or mismatched."""
    versions = {"/synthetic/node": "v24.22.1"}
    if pnpm_path is not None and pnpm_version is not None:
        versions[pnpm_path] = pnpm_version
    _mock_tools(
        monkeypatch,
        available={
            "node": "/synthetic/node",
            "pnpm": pnpm_path,
            "npx": "/synthetic/npx",
        },
        versions=versions,
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert hook_module.resolve_pnpm_command(frontend_spec) == [
        "/synthetic/npx",
        "--yes",
        "pnpm@12.22.0",
    ]


def test_resolve_accepts_same_major_host_pnpm_when_npx_absent(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same-major host pnpm is accepted if npx is unavailable."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node", "pnpm": "/synthetic/pnpm"},
        versions={"/synthetic/node": "v24.22.1", "/synthetic/pnpm": "12.20.0"},
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert hook_module.resolve_pnpm_command(frontend_spec) == ["/synthetic/pnpm"]


def test_resolve_provisions_node_via_uvx_when_node_missing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing host Node falls back to ``uvx --from nodejs-wheel>=24 npx``."""
    _mock_tools(
        monkeypatch,
        available={"uvx": "/synthetic/uvx"},
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert hook_module.resolve_pnpm_command(frontend_spec) == [
        "/synthetic/uvx",
        "--from",
        "nodejs-wheel>=24",
        "npx",
        "--yes",
        "pnpm@12.22.0",
    ]


def test_resolve_provisions_node_via_uv_tool_run_when_node_too_old(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outdated host Node falls back to ``uv tool run`` with ``nodejs-wheel>=24``."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node", "uv": "/synthetic/uv"},
        versions={"/synthetic/node": "v20.11.0"},
    )
    frontend_spec = hook_module.read_frontend_spec(project)
    assert hook_module.resolve_pnpm_command(frontend_spec) == [
        "/synthetic/uv",
        "tool",
        "run",
        "--from",
        "nodejs-wheel>=24",
        "npx",
        "--yes",
        "pnpm@12.22.0",
    ]


def test_checkout_requires_frontend_toolchain_when_all_missing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing Node and uv produces an actionable error naming alternatives."""
    _mock_tools(monkeypatch, available={})
    with pytest.raises(
        RuntimeError,
        match=r"Node\.js >= 24 was not found on PATH.*nodejs-wheel>=24.*camply-web\[server\]",
    ):
        build_hook(project).initialize("standard", {"force_include": {}})


def test_checkout_reports_detected_old_node_version(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outdated host Node without uv reports the detected and required versions."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node"},
        versions={"/synthetic/node": "v20.11.0"},
    )
    with pytest.raises(
        RuntimeError,
        match=r"found Node\.js v20\.11\.0 at /synthetic/node.*requires >= 24",
    ):
        build_hook(project).initialize("standard", {"force_include": {}})


def test_checkout_reports_missing_pnpm_and_npx_alongside_host_node(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Host Node >= 24 without pnpm, npx, or uv gives a clear pnpm installation hint."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node"},
        versions={"/synthetic/node": "v24.22.1"},
    )
    with pytest.raises(
        RuntimeError,
        match=r"requires `pnpm@12\.22\.0`.*neither `pnpm` nor `npx`.*Node\.js v24\.22\.1",
    ):
        build_hook(project).initialize("standard", {"force_include": {}})


@pytest.mark.parametrize(
    ("command", "expected_step"),
    [
        ("install", "dependency installation"),
        ("run", "compilation"),
    ],
)
def test_frozen_install_or_compile_failure(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    expected_step: str,
) -> None:
    """Failed dependency resolution or compilation reports the step and never writes a manifest."""
    _mock_tools(
        monkeypatch,
        available={"node": "/synthetic/node", "pnpm": "/synthetic/pnpm"},
        versions={"/synthetic/node": "v24.22.1", "/synthetic/pnpm": "12.22.0"},
    )

    def fail(args: list[str], **kwargs: Any) -> None:
        """Fail the selected frontend operation with a normal subprocess error."""
        if args[1] == command:
            raise subprocess.CalledProcessError(2, args)

    monkeypatch.setattr(hook_module.subprocess, "run", fail)
    with pytest.raises(
        RuntimeError,
        match=rf"Frontend {expected_step} failed \(exit code 2\) running `/synthetic/pnpm {command}",
    ):
        build_hook(project).initialize("standard", {"force_include": {}})
    assert not (project / "build/frontend-manifest.json").exists()


def test_checkout_always_rebuilds_and_maps_without_staging(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even prepared checkout output requires a fresh install/build on every invocation."""
    prepare(project, monkeypatch)
    stale = project / "build/frontend/assets/stale.js"
    stale.write_text("obsolete", encoding="utf-8")
    prepare(project, monkeypatch)
    assert not stale.exists()
    assert not (project / "src/camply/server/static").exists()
    manifest = json.loads(
        (project / "build/frontend-manifest.json").read_text(encoding="utf-8")
    )
    assert set(manifest["assets"]) == {
        "index.html",
        "assets/map-worker.js",
        "docs/index.html",
        "docs/404.html",
    }


@pytest.mark.parametrize(
    ("corruption", "expected_detail"),
    [
        ("none", ""),
        ("delete", "incomplete"),
        ("change", "do not match manifest checksums"),
        ("extra", "do not match manifest checksums"),
        ("input", "source inputs changed"),
        ("metadata", "archive metadata"),
        ("path", "do not match manifest checksums"),
        ("docs-input", "source inputs changed"),
        ("docs-delete", "missing generated documentation"),
    ],
)
def test_archive_integrity_without_javascript(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    corruption: str,
    expected_detail: str,
) -> None:
    """Prepared archives reuse exact inputs/assets and reject any modified inventory."""
    prepare(project, monkeypatch)
    assets = project / "src/camply/server/static"
    assets.parent.mkdir(parents=True)
    shutil.copytree(project / "build/frontend", assets)
    (project / "PKG-INFO").write_text(
        "Name: camply\nVersion: 1.2.3\n", encoding="utf-8"
    )
    if corruption == "delete":
        (assets / "index.html").unlink()
    elif corruption == "change":
        (assets / "index.html").write_text("corrupted", encoding="utf-8")
    elif corruption == "extra":
        (assets / "unexpected.js").write_text("unexpected", encoding="utf-8")
    elif corruption == "input":
        (project / "src/frontend/main.tsx").write_text(
            "changed source", encoding="utf-8"
        )
    elif corruption == "docs-input":
        (project / "docs/index.md").write_text(
            "changed documentation", encoding="utf-8"
        )
    elif corruption == "docs-delete":
        (assets / "docs/index.html").unlink()
    elif corruption == "metadata":
        (project / "package.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
    elif corruption == "path":
        path = project / "build/frontend-manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["assets"]["../escape"] = "invalid"
        path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(
        hook_module.shutil,
        "which",
        Mock(side_effect=AssertionError("Archive must not probe Node")),
    )
    mapping: dict[str, Any] = {"force_include": {}}
    if corruption == "none":
        build_hook(project).initialize("standard", mapping)
        assert mapping["force_include"][str(assets)] == "camply/server/static"
    else:
        with pytest.raises(RuntimeError, match=rf"{expected_detail}.*fresh sdist"):
            build_hook(project).initialize("standard", mapping)
        assert not mapping["force_include"]


def test_manifest_records_only_supported_public_settings(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Public build options affect freshness without serializing unrelated environment."""
    monkeypatch.setenv(
        "VITE_MAP_STYLE_URL", "https://tiles.example.invalid/styles/liberty"
    )
    monkeypatch.setenv(
        "VITE_MAP_TILE_URL", "https://tiles.example.invalid/{z}/{x}/{y}.png"
    )
    monkeypatch.setenv("VITE_UNSUPPORTED_PRIVATE", "synthetic-private-option")
    monkeypatch.setenv("VITE_API_URL", "https://wrong.example.invalid/api")
    prepare(project, monkeypatch)
    manifest = json.loads(
        (project / "build/frontend-manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["settings"] == {
        "VITE_MAP_STYLE_URL": "https://tiles.example.invalid/styles/liberty",
        "VITE_MAP_TILE_URL": "https://tiles.example.invalid/{z}/{x}/{y}.png",
    }
    assert "synthetic-private-option" not in json.dumps(manifest)
    assert "wrong.example.invalid" not in json.dumps(manifest)


def test_ignored_frontend_files_do_not_change_archive_inputs(project: Path) -> None:
    """Digest exactly the source set Hatch includes rather than ignored machine output."""
    (project / ".gitignore").write_text(".DS_Store\n*.log\ncache/\n", encoding="utf-8")
    before = hook_module.input_digest(project, {})
    for name in (".DS_Store", "debug.log", "cache/ignored.ts"):
        path = project / "src/frontend" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic ignored output", encoding="utf-8")
    assert hook_module.input_digest(project, {}) == before


@pytest.mark.parametrize("name", [".env", ".env.production", ".dev.vars.local"])
def test_environment_files_rejected_before_frontend_build(
    project: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Vite public copying cannot put environment files into published assets."""
    public = project / "src/frontend/public"
    public.mkdir()
    (public / name).write_text("synthetic environment fixture", encoding="utf-8")
    runner = Mock(side_effect=AssertionError("Build must not start"))
    monkeypatch.setattr(hook_module.subprocess, "run", runner)
    with pytest.raises(RuntimeError, match="public assets contain an environment file"):
        build_hook(project).initialize("standard", {"force_include": {}})
    runner.assert_not_called()


def test_inventory_rejects_emitted_environment_files(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prepared output validation rejects environment files before hashing their bytes."""
    prepare(project, monkeypatch)
    assets = project / "build/frontend"
    (assets / ".env").write_text("synthetic emitted fixture", encoding="utf-8")
    with pytest.raises(RuntimeError, match="must not contain environment files"):
        hook_module.inventory(assets)
