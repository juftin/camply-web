"""Verify the documentation site and the Pages publication boundary."""

import json
import re
import tomllib
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = ROOT / "docs"

# Retired root-level doc paths replaced during the documentation rework.
RETIRED_DOCS = ("configuration.md", "development.md")

# Generic boilerplate opening phrases disallowed in active documentation.
BANNED_OPENER_PREFIXES = (
    "welcome to ",
    "thank you for your interest",
    "this document defines",
    "let's dive into",
)

# Match Markdown headings that begin with a decorative symbol or emoji.
_HEADING_EMOJI_PATTERN = re.compile(
    r"^#{1,6}\s+[^\w\s`\[(\"']",
)

_MAX_PROSE_PARAGRAPH_CHARS = 600

# Match GitHub blob links targeting active pages already hosted on the docs site.
_INTERNAL_BLOB_LINK_PATTERN = re.compile(
    r"https://github\.com/juftin/camply-web/blob/main/docs/(?!specs/)[^\s)>\"']+"
)


class Page(HTMLParser):
    """Collect rendered anchors and local resource references."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.links: list[str] = []
        self.anchors: set[str] = set()
        self.feed(path.read_text())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record link targets and anchor IDs from generated HTML."""
        values = dict(attrs)
        if anchor := values.get("id"):
            self.anchors.add(anchor)
        for attribute in ("href", "src"):
            if link := values.get(attribute):
                self.links.append(link)


class DocumentationTests(unittest.TestCase):
    """Exercise rendered navigation and publishing configuration."""

    def test_documentation_tooling_and_dependencies(self) -> None:
        """VitePress and Mermaid are managed through package.json with no Python docs dependencies."""
        package = json.loads((ROOT / "package.json").read_text())
        self.assertIn("vitepress", package["devDependencies"])
        self.assertIn("mermaid", package["devDependencies"])
        self.assertFalse((ROOT / "src/frontend/requirements.txt").exists())
        self.assertFalse((ROOT / "zensical.toml").exists())
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())
        self.assertNotIn("zensical", str(project.get("build-system", {})))
        self.assertNotIn("docs", project.get("dependency-groups", {}))
        lock = tomllib.loads((ROOT / "uv.lock").read_text())
        self.assertFalse(any(p["name"] == "zensical" for p in lock.get("package", [])))

    def test_pages_publishes_only_after_main_ci(self) -> None:
        """PRs build the docs; only successful main CI can publish them."""
        release = yaml.safe_load((ROOT / ".github/workflows/release.yaml").read_text())
        # YAML 1.1 interprets GitHub's unquoted `on` key as a boolean.
        triggers = release[True]
        self.assertEqual(triggers, {"push": {"branches": ["main"]}})
        publish_main = release["jobs"]["publish-main"]
        self.assertIn("ci", publish_main["needs"])
        self.assertEqual(publish_main["uses"], "./.github/workflows/publish.yaml")
        self.assertEqual(publish_main["permissions"]["actions"], "write")
        self.assertEqual(publish_main["permissions"]["pages"], "write")
        self.assertEqual(publish_main["permissions"]["id-token"], "write")

        publish_workflow = yaml.safe_load(
            (ROOT / ".github/workflows/publish.yaml").read_text()
        )
        deploy = publish_workflow["jobs"]["docs"]
        self.assertIn("github.event_name == 'push'", deploy["if"])
        self.assertIn("github.ref == 'refs/heads/main'", deploy["if"])
        self.assertEqual(deploy["permissions"]["actions"], "write")
        self.assertEqual(deploy["permissions"]["pages"], "write")
        self.assertEqual(deploy["permissions"]["id-token"], "write")
        self.assertEqual(deploy["environment"]["name"], "github-pages")
        self.assertEqual(
            deploy["environment"]["url"], "${{ steps.deployment.outputs.page_url }}"
        )
        build_step = next(
            s for s in deploy["steps"] if s.get("run") == "task docs:build"
        )
        self.assertEqual(build_step["env"]["VITEPRESS_BASE"], "/camply-web/")
        publish = next(s for s in deploy["steps"] if s.get("id") == "deployment")
        self.assertEqual(publish["uses"], "./.github/actions/github-pages")
        self.assertEqual(publish["with"]["path"], "build/docs")
        action = yaml.safe_load(
            (ROOT / ".github/actions/github-pages/action.yaml").read_text()
        )
        self.assertEqual(
            action["outputs"]["page_url"]["value"],
            "${{ steps.deployment.outputs.page_url }}",
        )
        action_steps = action["runs"]["steps"]
        upload_idx = next(
            i for i, s in enumerate(action_steps) if s.get("id") == "upload"
        )
        wait_idx = next(
            i
            for i, s in enumerate(action_steps)
            if "wait-artifact.mjs" in s.get("with", {}).get("script", "")
        )
        deploy_idx = next(
            i for i, s in enumerate(action_steps) if s.get("id") == "deployment"
        )
        self.assertLess(upload_idx, wait_idx)
        self.assertLess(wait_idx, deploy_idx)
        self.assertIs(action_steps[deploy_idx]["continue-on-error"], True)
        ci = yaml.safe_load((ROOT / ".github/workflows/ci.yaml").read_text())
        checks = yaml.safe_load((ROOT / ".github/workflows/ci-checks.yaml").read_text())
        tasks = [
            item.get("task")
            for job in checks["jobs"].values()
            for item in job.get("strategy", {}).get("matrix", {}).get("include", [])
        ]
        self.assertIn("docs:check", tasks)
        self.assertNotIn("pages", ci["permissions"])

    def test_navigation_scoping_and_search_exclusions(self) -> None:
        """Sidebar expands User/Self-Hosting, collapses technical tracks, and filters search."""
        config_text = (DOCS_ROOT / ".vitepress/config.ts").read_text(encoding="utf-8")
        self.assertIn('text: "User Documentation",\n    collapsed: false,', config_text)
        self.assertIn('text: "Self-Hosting",\n    collapsed: false,', config_text)
        self.assertIn(
            'text: "Technical & Architectural",\n    collapsed: true,', config_text
        )
        self.assertIn('text: "Technical Reference",\n    collapsed: true,', config_text)
        for excluded in (
            "specs/",
            "PLAN.md",
            "CHECKLIST.md",
            "development/DESIGN_AGENTIC.md",
            "development/AGENT_TROUBLESHOOTING.md",
        ):
            self.assertIn(f'"{excluded}"', config_text)
        self.assertIn("boost:", config_text)
        self.assertIn("boostDocument:", config_text)

    def test_active_documentation_editorial_and_link_hygiene(self) -> None:
        """Active guides follow editorial rules and avoid retired/GitHub-blob links."""
        rewritten_pages = [
            ROOT / "README.md",
            DOCS_ROOT / "index.md",
            DOCS_ROOT / "using-camply.md",
            DOCS_ROOT / "cli.md",
            DOCS_ROOT / "cli-yaml.md",
            DOCS_ROOT / "providers.md",
            DOCS_ROOT / "technical/index.md",
            DOCS_ROOT / "CONTRIBUTING.md",
            DOCS_ROOT / "reference.md",
            DOCS_ROOT / "license.md",
            DOCS_ROOT / "PLAN.md",
            *sorted((DOCS_ROOT / "self-hosting").glob("*.md")),
            *sorted((DOCS_ROOT / "development").glob("*.md")),
            *sorted((DOCS_ROOT / "architecture").glob("*.md")),
            *sorted((DOCS_ROOT / "operations").glob("*.md")),
        ]
        user_and_hosting_pages = [
            ROOT / "README.md",
            DOCS_ROOT / "index.md",
            DOCS_ROOT / "using-camply.md",
            DOCS_ROOT / "cli.md",
            DOCS_ROOT / "cli-yaml.md",
            DOCS_ROOT / "providers.md",
            *sorted((DOCS_ROOT / "self-hosting").glob("*.md")),
        ]
        self.assert_no_retired_links(rewritten_pages)
        self.assert_no_internal_github_blob_links(rewritten_pages)
        self.assert_no_spec_links(user_and_hosting_pages)
        self.assert_concise_paragraphs(user_and_hosting_pages)
        self.assert_editorial_standard(rewritten_pages)
        self.assertNotIn(
            "licensed under",
            (ROOT / "README.md").read_text(encoding="utf-8").casefold(),
        )
        self.assertNotIn(
            "licensed under",
            (DOCS_ROOT / "index.md").read_text(encoding="utf-8").casefold(),
        )

    @unittest.skipUnless(
        (ROOT / "build/docs/index.html").exists(), "Run task docs:build first"
    )
    def test_built_search_index_excludes_internal_artifacts(self) -> None:
        """Built local search index includes user/hosting guides and omits internal docs."""
        chunks = list(
            (ROOT / "build/docs/assets/chunks").glob("@localSearchIndexroot.*.js")
        )
        self.assertTrue(chunks, "Missing VitePress local search index chunk")
        index_text = chunks[0].read_text(encoding="utf-8")
        for included in (
            "/docs/using-camply",
            "/docs/cli",
            "/docs/cli-yaml",
            "/docs/providers",
            "/docs/self-hosting/standalone",
            "/docs/license",
        ):
            self.assertIn(included, index_text)
        for excluded in (
            "/docs/specs/",
            "/docs/PLAN",
            "/docs/CHECKLIST",
            "/docs/development/DESIGN_AGENTIC",
            "/docs/development/AGENT_TROUBLESHOOTING",
        ):
            self.assertNotIn(excluded, index_text)

    def _extract_sidebar_sections(self, html: str) -> dict[str, set[str]]:
        """Map rendered sidebar group titles to their CSS classes."""
        match = re.search(r'<aside class="VPSidebar".*?</aside>', html, flags=re.DOTALL)
        self.assertIsNotNone(match, "Missing VPSidebar element")
        assert match is not None
        sections: dict[str, set[str]] = {}
        pattern = re.compile(
            r'<section class="(VPSidebarItem level-[01][^"]*)".*?<h[23][^>]*>(.*?)</h[23]>',
            flags=re.DOTALL,
        )
        for item_match in pattern.finditer(match.group(0)):
            title = re.sub(r"<[^>]+>", "", item_match.group(2)).strip()
            sections[title] = set(item_match.group(1).split())
        return sections

    @unittest.skipUnless(
        (ROOT / "build/docs/index.html").exists(), "Run task docs:build first"
    )
    def test_rendered_sidebar_scoping(self) -> None:
        """Built pages render all four sidebar groups with technical sections collapsed on home."""
        directory = ROOT / "build/docs"
        pages: dict[str, dict[str, set[str]]] = {}
        for relative in (
            "index.html",
            "using-camply.html",
            "self-hosting/index.html",
            "technical/index.html",
            "reference.html",
        ):
            sections = self._extract_sidebar_sections(
                (directory / relative).read_text(encoding="utf-8")
            )
            pages[relative] = sections
            with self.subTest(page=relative):
                for expected in (
                    "User Documentation",
                    "Self-Hosting",
                    "Technical & Architectural",
                    "Architecture",
                    "Technical Reference",
                    "Specs & Planning",
                ):
                    self.assertIn(expected, sections)

        home = pages["index.html"]
        self.assertNotIn("collapsed", home["User Documentation"])
        self.assertNotIn("collapsed", home["Self-Hosting"])
        self.assertIn("level-0", home["Technical & Architectural"])
        self.assertIn("collapsed", home["Technical & Architectural"])
        self.assertIn("level-0", home["Technical Reference"])
        self.assertIn("collapsed", home["Technical Reference"])
        self.assertIn("level-1", home["Architecture"])
        self.assertIn("collapsed", home["Architecture"])
        self.assertIn("level-1", home["Specs & Planning"])
        self.assertIn("collapsed", home["Specs & Planning"])
        self.assertIn("has-active", home["User Documentation"])
        self.assertIn(
            "has-active", pages["technical/index.html"]["Technical & Architectural"]
        )
        self.assertIn("has-active", pages["reference.html"]["Technical Reference"])

    @unittest.skipUnless(
        (ROOT / "build/docs/index.html").exists(), "Run task docs:build first"
    )
    def test_standalone_build_omits_back_to_app(self) -> None:
        """Standalone documentation builds hide the Back to camply navigation controls."""
        html = (ROOT / "build/docs/index.html").read_text(encoding="utf-8")
        self.assertNotIn("Back to camply", html)
        self.assertNotIn("nav-back-button", html)
        self.assertNotIn("sidebar-back-link", html)
        self.assertNotIn("mobile-back-button", html)
        vite_config = (ROOT / "src/frontend/vite.config.ts").read_text(encoding="utf-8")
        self.assertIn('process.env.CAMPLY_DOCS_EMBEDDED = "1"', vite_config)

    @unittest.skipUnless(
        (ROOT / "build/docs/index.html").exists(), "Run task docs:build first"
    )
    def test_mermaid_blocks_render_diagram_components(self) -> None:
        """Mermaid code fences render into diagram wrappers instead of raw code blocks."""
        directory = ROOT / "build/docs"
        for relative in (
            "architecture/ARCHITECTURE_DEEP_DIVE.html",
            "operations/RELEASES.html",
        ):
            html = (directory / relative).read_text(encoding="utf-8")
            with self.subTest(page=relative):
                self.assertIn("camply-mermaid", html)
                self.assertNotIn('class="language-mermaid', html)

    @unittest.skipUnless(
        (ROOT / "build/docs/index.html").exists(), "Run task docs:build first"
    )
    def test_rendered_links_and_assets(self) -> None:
        """Every generated page must have working local links and anchors."""
        directory = ROOT / "build/docs"
        pages = {path.resolve(): Page(path) for path in directory.rglob("*.html")}
        source = ROOT / "docs"
        for markdown in source.rglob("*.md"):
            route = markdown.relative_to(source).with_suffix(".html")
            target = directory / route
            self.assertTrue(target.is_file(), f"Missing built page for {markdown}")
        for path, page in pages.items():
            for link in page.links:
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(page=path.relative_to(directory), link=link):
                    if url.path.startswith("/docs/"):
                        rel = url.path.removeprefix("/docs/")
                        target = (directory / unquote(rel)).resolve()
                    elif not url.path:
                        target = path
                    else:
                        target = (path.parent / unquote(url.path)).resolve()
                    if target.is_dir():
                        target = (target / "index.html").resolve()
                    self.assertTrue(target.is_file(), f"Missing target: {target}")
                    if url.fragment and target in pages:
                        self.assertIn(unquote(url.fragment), pages[target].anchors)

        self.assert_preserved_routes(directory)

    def assert_preserved_routes(self, build_dir: Path) -> None:
        """Verify required app-linked documentation entrypoints exist in built output."""
        for relative in (
            "index.html",
            "using-camply.html",
            "license.html",
            "404.html",
            "assets/camply.svg",
        ):
            self.assertTrue(
                (build_dir / relative).is_file(),
                f"Missing preserved route or asset: {relative}",
            )

    def assert_no_retired_links(self, paths: list[Path]) -> None:
        """Ensure none of the given Markdown files resolve links to retired doc paths."""
        retired_targets = {DOCS_ROOT / name for name in RETIRED_DOCS}
        link_pattern = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
        for path in paths:
            text = path.read_text(encoding="utf-8")
            for match in link_pattern.finditer(text):
                raw_target = match.group(1)
                if "://" in raw_target or raw_target.startswith("mailto:"):
                    continue
                resolved = (
                    (DOCS_ROOT / raw_target.removeprefix("/docs/")).resolve()
                    if raw_target.startswith("/docs/")
                    else (path.parent / raw_target).resolve()
                )
                with self.subTest(file=path.relative_to(ROOT), link=raw_target):
                    self.assertNotIn(resolved, retired_targets)

    def assert_no_internal_github_blob_links(self, paths: list[Path]) -> None:
        """Ensure site Markdown files link relatively instead of via GitHub blob URLs."""
        for path in paths:
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=path.relative_to(ROOT)):
                self.assertIsNone(
                    _INTERNAL_BLOB_LINK_PATTERN.search(text),
                    f"Use a relative Markdown link instead of GitHub blob URL in {path}",
                )

    def test_providers_doc_matches_registered_providers(self) -> None:
        """docs/providers.md lists the exact set and count of registered providers."""
        from camply.cli.providers import provider_entries

        entries = provider_entries()
        doc = (DOCS_ROOT / "providers.md").read_text(encoding="utf-8")
        self.assertIn(f"{len(entries)} booking systems", doc)
        for name in entries:
            with self.subTest(provider=name):
                self.assertIn(f"`{name}`", doc)

    def test_cli_commands_are_documented(self) -> None:
        """Every top-level CLI command appears in user CLI or self-hosting guides."""
        from camply.cli.main import cli

        cli_doc = (DOCS_ROOT / "cli.md").read_text(encoding="utf-8")
        hosting_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((DOCS_ROOT / "self-hosting").glob("*.md"))
        )
        for command in cli.commands:
            with self.subTest(command=command):
                if command in {"serve", "db"}:
                    self.assertIn(f"camply {command}", hosting_text)
                else:
                    self.assertIn(f"camply {command}", cli_doc)

    def test_config_models_are_documented(self) -> None:
        """Every CAMPLY_* field across runtime config models appears in CONFIGURATION.md."""
        from camply.db.config import DatabaseConfig
        from camply.providers.transport_config import ProviderTransportConfig
        from camply.server.config import BackendConfig
        from camply.worker.config import WorkerConfig

        doc = (DOCS_ROOT / "operations/CONFIGURATION.md").read_text(encoding="utf-8")
        models = (
            (BackendConfig, "CAMPLY_"),
            (WorkerConfig, "CAMPLY_"),
            (DatabaseConfig, "CAMPLY_DB_"),
            (ProviderTransportConfig, "CAMPLY_"),
        )
        for model, prefix in models:
            for field_name in model.model_fields:
                env_var = f"{prefix}{field_name.upper()}"
                with self.subTest(model=model.__name__, env_var=env_var):
                    self.assertIn(env_var, doc)

    def assert_concise_paragraphs(self, paths: list[Path]) -> None:
        """Prevent walls of prose from sneaking back into user and self-hosting guides."""
        skip_prefixes = ("#", "|", "-", "*", ">", "<", "!", ":::", "1.", "2.", "3.")
        for path in paths:
            in_fence = False
            buffer: list[str] = []

            def flush(buf: list[str], source: Path = path) -> None:
                if not buf:
                    return
                paragraph = " ".join(buf)
                with self.subTest(file=source.relative_to(ROOT), start=paragraph[:50]):
                    self.assertLessEqual(
                        len(paragraph),
                        _MAX_PROSE_PARAGRAPH_CHARS,
                        f"Split long paragraph ({len(paragraph)} chars) in {source}",
                    )
                buf.clear()

            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("```"):
                    flush(buffer)
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                if not stripped or stripped.startswith(skip_prefixes):
                    flush(buffer)
                    continue
                if re.match(r"^\d+\.\s", stripped):
                    flush(buffer)
                    continue
                buffer.append(stripped)
            flush(buffer)

    def assert_no_spec_links(self, paths: list[Path]) -> None:
        """Ensure user and self-hosting docs never link into internal feature specs."""
        link_pattern = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
        for path in paths:
            text = path.read_text(encoding="utf-8")
            for match in link_pattern.finditer(text):
                raw_target = match.group(1)
                with self.subTest(file=path.relative_to(ROOT), link=raw_target):
                    self.assertNotIn(
                        "specs/",
                        raw_target,
                        f"Remove internal specs/ link from user/self-hosting doc {path}: {raw_target}",
                    )

    def assert_editorial_standard(self, paths: list[Path]) -> None:
        """Verify active rewritten pages follow plain-heading and direct-opener rules."""
        for path in paths:
            lines = path.read_text(encoding="utf-8").splitlines()
            in_fence = False
            first_prose: str | None = None
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                if stripped.startswith("#"):
                    with self.subTest(file=path.relative_to(ROOT), heading=stripped):
                        self.assertIsNone(
                            _HEADING_EMOJI_PATTERN.match(stripped),
                            f"Remove decorative emoji from heading in {path}: {stripped}",
                        )
                    continue
                if (
                    first_prose is None
                    and stripped
                    and not stripped.startswith(
                        ("---", "<", "!", "[", "|", ">", "-", "*")
                    )
                ):
                    first_prose = stripped.casefold()
            if first_prose is not None:
                with self.subTest(file=path.relative_to(ROOT), opener=first_prose):
                    self.assertFalse(
                        first_prose.startswith(BANNED_OPENER_PREFIXES),
                        f"Replace filler opener in {path}: {first_prose}",
                    )


if __name__ == "__main__":
    unittest.main()
