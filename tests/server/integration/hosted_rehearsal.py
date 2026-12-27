"""Run the real packaged Camply UI and scan API through a local release transition."""

import asyncio
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import httpx2

PREFIX = "/camp/trips"
REVISIONS = {"a": "1" * 40, "b": "2" * 40}


def prepare_frontend(root: Path, release: str) -> None:
    """Give each fixture release a separate entry asset and a paired API contract."""
    directory = root / release
    shutil.copytree(root / "camply/server/static", directory)
    entry = directory / "index.html"
    html = re.sub(
        r'(<meta name="camply-release-revision" content=")[a-f0-9]{40}',
        lambda match: match[1] + REVISIONS[release],
        entry.read_text(),
    )
    script = re.search(r'<script type="module"[^>]+src="([^"]+)"', html)
    if script is None or not script[1].startswith(f"{PREFIX}/assets/"):
        raise ValueError(f"The rehearsal wheel must be built for the {PREFIX} prefix")
    path = directory / script[1].removeprefix(PREFIX + "/")
    alternate = path.with_stem(f"{path.stem}-rehearsal-{release}")
    path.rename(alternate)
    html = html.replace(script[1], f"{PREFIX}/assets/{alternate.name}")
    field = "data.status.label" if release == "b" else "data.label"
    entry.write_text(
        html.replace(
            "</body>",
            f"""<output id="rehearsal-release"></output>
            <script>
              fetch('{PREFIX}/api/rehearsal/{release}').then(response => response.json())
                .then(data => {{ document.querySelector('#rehearsal-release').textContent = {field}; }})
                .catch(() => {{ document.querySelector('#rehearsal-release').textContent = 'Fixture contract unavailable'; }});
            </script></body>""",
        )
    )
    (directory / "release.json").write_text(f'{{"revision":"{REVISIONS[release]}"}}\n')


def serve(root: Path, port: int) -> None:
    """Serve two fixture release pairs behind one loopback HTTPS address."""
    import uvicorn
    from fastapi import FastAPI
    from starlette.responses import FileResponse

    from camply.db.config import db
    from camply.db.migration import upgrade_database
    from camply.providers import PROVIDERS
    from camply.server.app import API_ROUTERS
    from camply.server.static import attach_frontend
    from tests.server.integration.standalone_fixture import SyntheticProvider

    PROVIDERS.clear()
    PROVIDERS[1] = SyntheticProvider
    upgrade_database(database_config=db)
    asyncio.run(SyntheticProvider().populate_database())

    def pair(release: str) -> FastAPI:
        """Pair production API routes with one set of packaged web assets."""
        app = FastAPI()

        @app.get("/api/release")
        def revision() -> FileResponse:
            """Expose the chosen package revision."""
            return FileResponse(root / release / "release.json")

        @app.get(f"/api/rehearsal/{release}")
        def rehearsal_contract() -> dict:
            """Give the fixture UI a deliberately different response shape in B."""
            label = f"Fixture release {release.upper()}"
            return {"status": {"label": label}} if release == "b" else {"label": label}

        for router in API_ROUTERS:
            app.include_router(router, prefix="/api")
        attach_frontend(app, root / release)
        return app

    pairs = {release: pair(release) for release in REVISIONS}

    async def active(scope, receive, send) -> None:
        """Route a request to one complete pair based on the local promotion pointer."""
        await pairs[(root / "active").read_text()](scope, receive, send)

    app = FastAPI()
    app.mount(PREFIX, active)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        lifespan="off",
        ssl_certfile=str(root / "cert.pem"),
        ssl_keyfile=str(root / "key.pem"),
    )


def run(wheel: Path | None) -> None:
    """Build or reuse a prefixed wheel and run the rehearsal in an isolated directory."""
    repo = Path(__file__).resolve().parents[3]
    with TemporaryDirectory(prefix="camply-release-rehearsal-") as directory:
        root = Path(directory)
        if wheel is None:
            env = {
                **os.environ,
                "VITE_CAMPLY_BASE_PATH": PREFIX,
                "CAMPLY_BUILD_REVISION": REVISIONS["a"],
            }
            subprocess.run(
                ["uv", "build", "--wheel", "--out-dir", directory],
                cwd=repo,
                env=env,
                check=True,
            )
            (wheel,) = root.glob("*.whl")
        with ZipFile(wheel) as archive:
            archive.extractall(root)
        for release in REVISIONS:
            prepare_frontend(root, release)
        (root / "active").write_text("a")
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=localhost",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-keyout",
                str(root / "key.pem"),
                "-out",
                str(root / "cert.pem"),
            ],
            check=True,
            capture_output=True,
        )
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        origin = f"https://127.0.0.1:{port}{PREFIX}/"
        env = {
            **{
                key: value
                for key, value in os.environ.items()
                if not key.startswith("CAMPLY_")
            },
            "PYTHONPATH": os.pathsep.join([directory, str(repo)]),
            "CAMPLY_RUNTIME_MODE": "standalone",
            "CAMPLY_FRONTEND_DIR": str(root / "a"),
            "CAMPLY_DB_HOST": str(root / "state.sqlite"),
            "CAMPLY_AUTH_MODE": "session",
            "CAMPLY_LOGIN_USERNAME": "synthetic-admin",
            "CAMPLY_LOGIN_PASSWORD": "synthetic-password",
            "CAMPLY_SESSION_SECRET": secrets.token_urlsafe(32),
        }
        with ExitStack() as stack:
            log = stack.enter_context((root / "server.log").open("w"))
            server = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--serve",
                    directory,
                    str(port),
                ],
                cwd=root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            from test_standalone_smoke import _stop, _wait

            stack.callback(_stop, server)

            try:
                tls = ssl.create_default_context(cafile=root / "cert.pem")
                with httpx2.Client(verify=tls, trust_env=False) as client:
                    _wait(lambda: client.get(f"{origin}api/release").is_success)
                subprocess.run(
                    [
                        "pnpm",
                        "exec",
                        "tsx",
                        "src/frontend/tooling/hosted-release-rehearsal.ts",
                    ],
                    cwd=repo,
                    check=True,
                    timeout=100,
                    env={
                        **os.environ,
                        "CAMPLY_REHEARSAL_ORIGIN": origin,
                        "CAMPLY_REHEARSAL_DIR": directory,
                        "NODE_EXTRA_CA_CERTS": str(root / "cert.pem"),
                    },
                )
            except Exception:
                print((root / "server.log").read_text(), file=sys.stderr)
                raise


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(Path(sys.argv[2]), int(sys.argv[3]))
    else:
        run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
