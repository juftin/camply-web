"""Build complete application archives without modifying Python source resources."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from email.parser import Parser
from pathlib import Path
from typing import Any, NamedTuple

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.builders.sdist import SdistBuilder

RECIPE = "camply-frontend-v2"
"""Change this identity when the frontend build procedure changes."""

PUBLIC_SETTINGS = (
    "VITE_ENABLE_COMMUNITY_PAGES",
    "VITE_MAP_STYLE_URL",
    "VITE_MAP_TILE_URL",
    "VITE_MAP_ATTRIBUTION_TEXT",
    "VITE_MAP_ATTRIBUTION_URL",
    "VITE_MAP_MAX_NATIVE_ZOOM",
)
"""Explicit public settings supported by application packaging."""

ROOT_INPUTS = (
    "pyproject.toml",
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "src/frontend/vite.config.ts",
    "src/frontend/tailwind.config.js",
    "src/hatchling/plugin.py",
    "docs/.vitepress/config.ts",
)
"""Root configuration whose contents determine the prepared frontend."""

_ENV_PREFIXES = (".env", ".dev.vars")
_MAJOR_RE = re.compile(r"(\d+)")


class FrontendSpec(NamedTuple):
    """Version and toolchain requirements read from pyproject.toml and package.json."""

    python_version: str
    frontend_version: str
    package_manager: str
    pnpm_version: str | None
    min_node_major: int

    @property
    def versions(self) -> dict[str, str]:
        """Return version stamps recorded in the frontend manifest."""
        return {"python": self.python_version, "frontend": self.frontend_version}


def _major(version: str | None) -> int | None:
    """Extract the leading major version integer from a version or range string."""
    if not version:
        return None
    match = _MAJOR_RE.search(version)
    return int(match.group(1)) if match else None


def read_frontend_spec(root: Path) -> FrontendSpec:
    """Load version stamps and Node/pnpm requirements from project metadata."""
    with (root / "pyproject.toml").open("rb") as stream:
        python_version = str(tomllib.load(stream)["project"]["version"])

    pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
    raw_pm = pkg.get("packageManager")
    package_manager = (
        raw_pm.strip() if isinstance(raw_pm, str) and raw_pm.strip() else "pnpm"
    )
    pnpm_version = (
        # Strip optional Corepack integrity suffix (e.g. "pnpm@12.22.0+sha256...").
        package_manager.removeprefix("pnpm@").split("+", 1)[0] or None
        if package_manager.startswith("pnpm@")
        else None
    )
    engines = pkg.get("engines")
    raw_node = engines.get("node") if isinstance(engines, dict) else None
    min_node_major = _major(raw_node if isinstance(raw_node, str) else None) or 24

    return FrontendSpec(
        python_version=python_version,
        frontend_version=str(pkg["version"]),
        package_manager=package_manager,
        pnpm_version=pnpm_version,
        min_node_major=min_node_major,
    )


def digest(path: Path) -> str:
    """Hash one build input or emitted asset by its bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(directory: Path) -> dict[str, str]:
    """Enumerate emitted files, rejecting symlinks, env files, and missing outputs."""
    files: dict[str, str] = {}
    for path in sorted(directory.rglob("*")):
        if path.name.startswith(_ENV_PREFIXES):
            rel = path.relative_to(directory).as_posix()
            raise RuntimeError(
                f"Frontend assets must not contain environment files: {rel}"
            )
        if path.is_symlink():
            raise RuntimeError(f"Frontend resources must not contain symlinks: {path}")
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = digest(path)

    if "index.html" not in files or not any(
        name.startswith("assets/") for name in files
    ):
        raise RuntimeError(
            f"Frontend build output in {directory} is incomplete: "
            "expected index.html and emitted assets/."
        )
    if missing_docs := sorted({"docs/index.html", "docs/404.html"} - files.keys()):
        raise RuntimeError(
            f"Frontend build output in {directory} is missing generated documentation: "
            f"{', '.join(missing_docs)}."
        )
    return files


def input_digest(root: Path, settings: dict[str, str]) -> str:
    """Hash all frontend sources, root configs, and public build settings."""
    paths = [root / name for name in ROOT_INPUTS]
    paths.extend(root.glob("tsconfig*.json"))
    paths.extend(
        Path(item.path)
        for item in SdistBuilder(str(root)).recurse_selected_project_files()
        if item.relative_path.startswith(("src/frontend/", "docs/"))
        and not Path(item.relative_path).name.startswith(_ENV_PREFIXES)
    )
    inputs = {
        path.relative_to(root).as_posix(): digest(path) for path in sorted(set(paths))
    }
    payload = json.dumps(
        {"recipe": RECIPE, "settings": settings, "inputs": inputs}, sort_keys=True
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _tool_version(executable: str) -> str | None:
    """Run ``<executable> --version`` and return trimmed stdout, or None on failure."""
    try:
        result = subprocess.run(
            [executable, "--version"], capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def _host_pnpm_command(spec: FrontendSpec) -> list[str] | None:
    """Choose host ``pnpm`` or ``npx --yes <packageManager>`` when host Node is usable."""
    pnpm = shutil.which("pnpm")
    pnpm_version = _tool_version(pnpm) if pnpm else None
    if pnpm and (spec.pnpm_version is None or pnpm_version == spec.pnpm_version):
        return [pnpm]
    if npx := shutil.which("npx"):
        return [npx, "--yes", spec.package_manager]
    if pnpm and _major(pnpm_version) == _major(spec.pnpm_version):
        return [pnpm]
    return None


def _uv_pnpm_command(spec: FrontendSpec) -> list[str] | None:
    """Build a ``uvx`` / ``uv tool run`` command provisioning Node and pinned pnpm."""
    if uvx := shutil.which("uvx"):
        runner = [uvx]
    elif uv := shutil.which("uv"):
        runner = [uv, "tool", "run"]
    else:
        return None
    return [
        *runner,
        "--from",
        f"nodejs-wheel>={spec.min_node_major}",
        "npx",
        "--yes",
        spec.package_manager,
    ]


def _toolchain_error(
    spec: FrontendSpec, *, node: str | None, node_version: str | None, has_node: bool
) -> str:
    """Format an actionable message explaining why no Node/pnpm toolchain could run."""
    if has_node:
        pnpm = shutil.which("pnpm")
        pnpm_version = _tool_version(pnpm) if pnpm else None
        detail = (
            f"found incompatible pnpm {pnpm_version}"
            if pnpm and pnpm_version
            else "neither `pnpm` nor `npx` was found on PATH"
        )
        return (
            f"Cannot build the camply frontend: package.json requires `{spec.package_manager}`, "
            f"but {detail} alongside Node.js {node_version}. "
            f"Install `{spec.package_manager}` (`npm install -g {spec.package_manager}`), "
            "ensure `npx` is on PATH, or install the pre-built wheel from PyPI (`camply-web[server]`)."
        )
    if node is None:
        detail = f"Node.js >= {spec.min_node_major} was not found on PATH"
    elif _major(node_version) is None:
        detail = f"`{node} --version` did not report a valid Node.js version"
    else:
        detail = (
            f"found Node.js {node_version} at {node}, "
            f"but package.json requires >= {spec.min_node_major}"
        )
    return (
        f"Cannot build the camply frontend from source: {detail}, and `uv`/`uvx` is unavailable "
        f"to provision `nodejs-wheel>={spec.min_node_major}`. "
        f"Install Node.js >= {spec.min_node_major} (https://nodejs.org/), install `uv` "
        "(https://docs.astral.sh/uv/), or install the pre-built wheel from PyPI (`camply-web[server]`)."
    )


def resolve_pnpm_command(spec: FrontendSpec) -> list[str]:
    """Resolve a command prefix that runs pinned ``pnpm`` on Node >= ``min_node_major``.

    Prefers matching host ``pnpm``, falls back to host ``npx --yes <packageManager>``,
    and finally provisions Node via ``uvx`` / ``uv tool run`` with ``nodejs-wheel``.
    """
    node = shutil.which("node")
    node_version = _tool_version(node) if node else None
    has_node = (_major(node_version) or 0) >= spec.min_node_major

    if has_node and (host_cmd := _host_pnpm_command(spec)):
        return host_cmd
    if uv_cmd := _uv_pnpm_command(spec):
        return uv_cmd

    raise RuntimeError(
        _toolchain_error(spec, node=node, node_version=node_version, has_node=has_node)
    )


def _verify_archive(root: Path, assets: Path, manifest_path: Path) -> None:
    """Validate an sdist's prepared frontend manifest against its metadata and files."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest root must be a JSON object")

    metadata = Parser().parsestr((root / "PKG-INFO").read_text(encoding="utf-8"))
    spec = read_frontend_spec(root)
    settings = manifest.get("settings")

    checks = [
        (
            metadata["Name"] in {"camply", "camply-web"},
            f"unexpected name {metadata['Name']!r}",
        ),
        (
            metadata["Version"] == spec.python_version,
            f"PKG-INFO version {metadata['Version']!r} != pyproject.toml {spec.python_version!r}",
        ),
        (manifest.get("schema") == 1, f"unsupported schema {manifest.get('schema')!r}"),
        (
            manifest.get("recipe") == RECIPE,
            f"recipe {manifest.get('recipe')!r} != {RECIPE!r}",
        ),
        (
            isinstance(settings, dict)
            and set(settings) <= set(PUBLIC_SETTINGS)
            and all(isinstance(v, str) for v in settings.values()),
            "invalid public build settings",
        ),
        (
            manifest.get("versions") == spec.versions,
            f"manifest versions {manifest.get('versions')!r} != archive metadata {spec.versions!r}",
        ),
    ]
    for ok, message in checks:
        if not ok:
            raise ValueError(message)

    assert isinstance(settings, dict)
    if manifest.get("inputs") != input_digest(root, settings):
        raise ValueError("archive source inputs changed after the frontend was built")
    if manifest.get("assets") != inventory(assets):
        raise ValueError("prepared frontend assets do not match manifest checksums")


class FrontendBuildHook(BuildHookInterface):
    """Compile checkout sources, or validate and reuse prepared source-archive assets."""

    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        """Map complete UI resources into standard wheel and source distributions."""
        if self.target_name == "wheel" and version != "standard":
            return

        root = Path(self.root)
        manifest_path = root / "build/frontend-manifest.json"
        if (root / "PKG-INFO").is_file():
            assets = root / "src/camply/server/static"
            self.validate_archive(root, assets, manifest_path)
        else:
            assets = root / "build/frontend"
            self.build_frontend(root, assets, manifest_path)

        destination = (
            "camply/server/static"
            if self.target_name == "wheel"
            else "src/camply/server/static"
        )
        build_data["force_include"][str(assets)] = destination
        if self.target_name == "sdist":
            build_data["force_include"][str(manifest_path)] = (
                "build/frontend-manifest.json"
            )

    def build_frontend(self, root: Path, assets: Path, manifest_path: Path) -> None:
        """Install frozen frontend dependencies and compile a same-origin application."""
        public_dir = root / "src/frontend/public"
        if public_dir.exists():
            for path in sorted(public_dir.rglob("*")):
                if path.name.startswith(_ENV_PREFIXES):
                    raise RuntimeError(
                        "Frontend public assets contain an environment file "
                        f"({path.relative_to(root).as_posix()}). Remove it before building."
                    )

        spec = read_frontend_spec(root)
        pnpm_cmd = resolve_pnpm_command(spec)
        settings = {k: os.environ[k] for k in PUBLIC_SETTINGS if k in os.environ}
        env = {k: v for k, v in os.environ.items() if not k.startswith("VITE_")}
        env.update(
            settings,
            CAMPLY_STANDALONE_BUILD="1",
            CAMPLY_BUILD_PYTHON=sys.executable,
            VITE_API_URL="/api",
        )

        if assets.exists():
            shutil.rmtree(assets)
        manifest_path.unlink(missing_ok=True)

        for step, args in (
            ("dependency installation", ["install", "--frozen-lockfile"]),
            ("compilation", ["run", "build"]),
        ):
            command = [*pnpm_cmd, *args]
            try:
                subprocess.run(command, cwd=root, env=env, check=True)
            except subprocess.CalledProcessError as error:
                raise RuntimeError(
                    f"Frontend {step} failed (exit code {error.returncode}) running "
                    f"`{shlex.join(command)}`. Check the command output above for details."
                ) from error

        manifest = {
            "schema": 1,
            "recipe": RECIPE,
            "versions": spec.versions,
            "settings": settings,
            "inputs": input_digest(root, settings),
            "assets": inventory(assets),
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )

    def validate_archive(self, root: Path, assets: Path, manifest_path: Path) -> None:
        """Reject changed or incomplete prepared archives without invoking JavaScript."""
        try:
            _verify_archive(root, assets, manifest_path)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            raise RuntimeError(
                f"Invalid prepared frontend in source archive: {error}. "
                "Build a fresh sdist from a complete checkout."
            ) from error
