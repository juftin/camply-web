"""Check chart contracts against actual Helm-rendered Kubernetes resources."""

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "deploy/helm"
HELM = shutil.which("helm")
pytestmark = pytest.mark.skipif(HELM is None, reason="Helm is required for chart tests")


def render(*args: str) -> list[dict[str, Any]]:
    """Render the chart without contacting a cluster or reading operator secrets."""
    result = subprocess.run(
        [str(HELM), "template", "test", str(CHART), "--namespace", "camply", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return [item for item in yaml.safe_load_all(result.stdout) if item]


def resource(items: list[dict[str, Any]], kind: str, suffix: str) -> dict[str, Any]:
    """Find a release resource by kind and component suffix."""
    return next(
        item
        for item in items
        if item["kind"] == kind and item["metadata"]["name"].endswith(suffix)
    )


def test_push_bridge_credentials_are_mounted_only_in_backend() -> None:
    """Mount the optional Firebase credential only for the running backend."""
    items = render("--set", "backend.firebaseCredentialsSecret=camply-firebase")
    for role in ("frontend", "backend", "worker", "beat"):
        pod = resource(items, "Deployment", f"-{role}")["spec"]["template"]["spec"]
        volumes = {volume["name"]: volume for volume in pod["volumes"]}
        mounts = {
            mount["name"]: mount for mount in pod["containers"][0]["volumeMounts"]
        }
        env = {
            entry["name"]: entry.get("value") for entry in pod["containers"][0]["env"]
        }
        if role == "backend":
            assert (
                volumes["firebase-credentials"]["secret"]["secretName"]
                == "camply-firebase"
            )
            assert mounts["firebase-credentials"]["readOnly"] is True
            assert (
                env["GOOGLE_APPLICATION_CREDENTIALS"]
                == "/var/run/camply-firebase/credentials.json"
            )
            assert all(
                m["name"] != "firebase-credentials"
                for m in pod["initContainers"][0]["volumeMounts"]
            )
        else:
            assert "firebase-credentials" not in volumes
            assert "firebase-credentials" not in mounts
            assert "GOOGLE_APPLICATION_CREDENTIALS" not in env


def test_default_backend_does_not_require_firebase() -> None:
    """Ordinary installations use the standard image and need no Firebase secret."""
    pod = resource(render(), "Deployment", "-backend")["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == "ghcr.io/juftin/camply-web:0.0.0"
    assert all(volume["name"] != "firebase-credentials" for volume in pod["volumes"])
    assert all(
        env["name"] != "GOOGLE_APPLICATION_CREDENTIALS" for env in container["env"]
    )
    assert all(env["name"] != "CAMPLY_PUSH_BRIDGE_ORIGIN" for env in container["env"])


def test_catalog_sync_roles_mount_private_data_directory(tmp_path: Path) -> None:
    """Initialize the catalog cache as the application user inside the pod volume."""
    items = render()
    for role in ("backend", "worker", "beat"):
        pod = resource(items, "Deployment", f"-{role}")["spec"]["template"]["spec"]
        container = pod["containers"][0]
        mount = next(m for m in container["volumeMounts"] if m["name"] == "camply-data")
        assert mount["mountPath"] == "/home/camply/.local/share/camply"
        init = next(
            c for c in pod["initContainers"] if c["name"] == "prepare-camply-data"
        )
        assert init["image"] == container["image"]
        assert init["securityContext"] == container["securityContext"]
        assert pod["securityContext"]["runAsNonRoot"] is True
        volume = next(m for m in init["volumeMounts"] if m["name"] == mount["name"])
        assert "subPath" not in volume
        volume_path = tmp_path / role
        volume_path.mkdir()
        volume_path.chmod(0o2777)
        relative_path = Path(init["args"][-1]).relative_to(volume["mountPath"])
        assert str(relative_path) == mount["subPath"]
        data_path = volume_path / relative_path
        subprocess.run(
            [*init["command"], *init["args"][:-1], str(data_path)],
            check=True,
            timeout=10,
        )
        assert data_path.is_dir()
        assert data_path.stat().st_mode & 0o777 == 0o700


def test_encryption_key_secret_is_mounted_as_file_on_python_roles() -> None:
    """Mount encryption.existingSecret read-only on backend, worker, and beat only."""
    items = render(
        "--set",
        "encryption.existingSecret=camply-encryption",
        "--set",
        "encryption.secretKey=fernet-key",
    )
    for role in ("frontend", "backend", "worker", "beat"):
        pod = resource(items, "Deployment", f"-{role}")["spec"]["template"]["spec"]
        volumes = {volume["name"]: volume for volume in pod["volumes"]}
        mounts = {
            mount["name"]: mount for mount in pod["containers"][0]["volumeMounts"]
        }
        env = {
            entry["name"]: entry.get("value") for entry in pod["containers"][0]["env"]
        }
        if role == "frontend":
            assert "encryption-key" not in volumes
            assert "encryption-key" not in mounts
            assert "CAMPLY_ENCRYPTION_KEY_FILE" not in env
            assert "CAMPLY_ENCRYPTION_KEY" not in env
        else:
            assert (
                volumes["encryption-key"]["secret"]["secretName"] == "camply-encryption"
            )
            assert volumes["encryption-key"]["secret"]["items"] == [
                {"key": "fernet-key", "path": "encryption.key"}
            ]
            assert mounts["encryption-key"]["mountPath"] == "/var/run/camply-encryption"
            assert mounts["encryption-key"]["readOnly"] is True
            assert (
                env["CAMPLY_ENCRYPTION_KEY_FILE"]
                == "/var/run/camply-encryption/encryption.key"
            )
            assert "CAMPLY_ENCRYPTION_KEY" not in env
            assert all(
                m["name"] != "encryption-key"
                for m in pod["initContainers"][0]["volumeMounts"]
            )


def test_default_deployment_omits_encryption_key_mount() -> None:
    """Default renders omit the encryption secret volume and env var."""
    for role in ("frontend", "backend", "worker", "beat"):
        pod = resource(render(), "Deployment", f"-{role}")["spec"]["template"]["spec"]
        assert all(volume["name"] != "encryption-key" for volume in pod["volumes"])
        assert all(
            entry["name"] != "CAMPLY_ENCRYPTION_KEY_FILE"
            for entry in pod["containers"][0]["env"]
        )


def test_default_stack_and_migration_barrier() -> None:
    """All database consumers wait on the exact migration Job, with limited RBAC."""
    items = render()
    job = next(item for item in items if item["kind"] == "Job")
    assert "helm.sh/hook" not in job["metadata"].get("annotations", {})
    assert "ttlSecondsAfterFinished" not in job["spec"]
    migration = job["spec"]["template"]["spec"]["containers"][0]
    assert migration["command"] == ["python", "/startup/migrate.py"]
    assert migration["args"] == ["--job", job["metadata"]["name"]]
    assert {"name": "startup", "mountPath": "/startup", "readOnly": True} in (
        migration["volumeMounts"]
    )
    assert "migrate.py" in resource(items, "ConfigMap", "-startup")["data"]
    deployments = [item for item in items if item["kind"] == "Deployment"]
    assert len(deployments) == 7
    for role in ("backend", "worker", "beat"):
        pod = resource(items, "Deployment", f"-{role}")["spec"]["template"]["spec"]
        gate = pod["initContainers"][0]
        assert job["metadata"]["name"] in gate["args"]
        assert pod["automountServiceAccountToken"] is False
        assert any(m["name"] == "migration-api" for m in gate["volumeMounts"])
        assert all(
            m["name"] != "migration-api" for m in pod["containers"][0]["volumeMounts"]
        )
        env = {e["name"]: e.get("value") for e in pod["containers"][0]["env"]}
        assert env["SKIP_MIGRATIONS"] == "1"
    rule = resource(items, "Role", "-migration-wait")["rules"][0]
    assert rule["verbs"] == ["get"]
    assert rule["resourceNames"] == [job["metadata"]["name"]]
    beat = resource(items, "Deployment", "-beat")
    assert beat["spec"]["replicas"] == 1
    assert beat["spec"]["strategy"] == {"type": "Recreate"}
    assert (
        "--sync-providers" in beat["spec"]["template"]["spec"]["containers"][0]["args"]
    )


def test_migration_identity_and_rollout() -> None:
    """New images and explicit GitOps revisions replace immutable migration Jobs."""

    def job_name(items: list[dict[str, Any]]) -> str:
        """Return the current migration barrier name."""
        return next(i["metadata"]["name"] for i in items if i["kind"] == "Job")

    original = job_name(render())
    assert job_name(render()) == original
    assert job_name(render("--set", "image.tag=1.2.3")) != original
    assert job_name(render("--set", "migrations.revision=2")) != original
    # Scaling replicas or tuning resources must not spawn a new migration Job.
    assert job_name(render("--set", "worker.replicas=4")) == original
    assert job_name(render("--set", "backend.resources.limits.memory=2Gi")) == original
    # template --is-upgrade changes flags, but its synthetic Release.Revision stays 1.
    assert job_name(render("--is-upgrade")) == original


def test_migration_checkpoints_need_no_retained_jobs_or_api_writes() -> None:
    """Database-backed checkpoints allow ordinary Job pruning and read-only RBAC."""
    job = next(item for item in render() if item["kind"] == "Job")
    assert "helm.sh/resource-policy" not in job["metadata"].get("annotations", {})
    assert job["spec"]["template"]["spec"]["automountServiceAccountToken"] is False


@pytest.mark.parametrize(
    "example", ["home-ops", "ingress", "gateway", "external-services", "ha-keda"]
)
def test_example_values(example: str) -> None:
    """Published operator examples produce valid multi-document YAML."""
    assert render("-f", str(CHART / "examples" / f"{example}.yaml"))


@pytest.mark.parametrize("example", ["gateway", "home-ops"])
def test_gateway_backend_references_include_api_defaults(example: str) -> None:
    """Explicit API defaults prevent GitOps drift for both Service backends."""
    route = resource(
        render("-f", str(CHART / "examples" / f"{example}.yaml")), "HTTPRoute", "-app"
    )
    for rule in route["spec"]["rules"]:
        for backend in rule["backendRefs"]:
            assert backend["group"] == ""
            assert backend["kind"] == "Service"
            assert backend["weight"] == 1


def test_ingress_and_gateway_backends() -> None:
    """Routes resolve release-specific services, supporting TLS and parent references."""
    items = render("-f", str(CHART / "examples/gateway.yaml"))
    route = resource(items, "HTTPRoute", "-app")
    gateway = resource(items, "Gateway", "-gateway")
    assert route["spec"]["parentRefs"] == [{"name": gateway["metadata"]["name"]}]
    service_names = {i["metadata"]["name"] for i in items if i["kind"] == "Service"}
    assert all(
        r["backendRefs"][0]["name"] in service_names for r in route["spec"]["rules"]
    )
    ingress = resource(
        render("-f", str(CHART / "examples/ingress.yaml")), "Ingress", "-app"
    )
    assert ingress["spec"]["ingressClassName"] == "nginx"
    assert ingress["spec"]["tls"][0]["secretName"] == "camply-tls"


@pytest.mark.parametrize(
    "storage_class,expected", [("fast", "fast"), ("-", ""), (None, None)]
)
def test_pvc_storage_classes(storage_class: str | None, expected: str | None) -> None:
    """Default, explicit, and disabled storage classes retain distinct meanings."""
    args = (
        []
        if storage_class is None
        else ["--set-string", f"postgresql.persistence.storageClass={storage_class}"]
    )
    claim = resource(render(*args), "PersistentVolumeClaim", "-postgresql")
    assert claim["spec"].get("storageClassName") == expected
    assert claim["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep"


def test_reuse_claim_and_ephemeral_storage() -> None:
    """Existing claims are mounted without recreating them; ephemeral is explicit."""
    items = render(
        "--set",
        "postgresql.persistence.existingClaim=restored-db",
        "--set",
        "valkey.persistence.enabled=false",
    )
    assert not any(
        i["kind"] == "PersistentVolumeClaim"
        and i["metadata"]["name"].endswith("-postgresql")
        for i in items
    )
    db = resource(items, "Deployment", "-postgresql")["spec"]["template"]["spec"]
    assert db["volumes"][0]["persistentVolumeClaim"]["claimName"] == "restored-db"
    assert db["containers"][0]["volumeMounts"][0]["mountPath"] == "/var/lib/postgresql"
    assert all(e["name"] != "PGDATA" for e in db["containers"][0]["env"])
    broker = resource(items, "Deployment", "-valkey")["spec"]["template"]["spec"]
    assert broker["volumes"][0]["emptyDir"] == {}


def test_external_services_and_secret_injection() -> None:
    """External endpoints and secret references reach migrations and every consumer."""
    items = render("-f", str(CHART / "examples/external-services.yaml"))
    assert not any(i["kind"] == "PersistentVolumeClaim" for i in items)
    assert len([i for i in items if i["kind"] == "Deployment"]) == 4
    for kind, suffix in [
        ("Deployment", "-backend"),
        ("Deployment", "-worker"),
        ("Deployment", "-beat"),
    ]:
        container = resource(items, kind, suffix)["spec"]["template"]["spec"][
            "containers"
        ][0]
        env = {e["name"]: e for e in container["env"]}
        assert env["CAMPLY_DB_HOST"]["value"] == "postgres.example.internal"
        assert (
            env["CAMPLY_VALKEY_URL"]["valueFrom"]["secretKeyRef"]["name"]
            == "camply-broker"
        )
        assert container["envFrom"] == [{"secretRef": {"name": "camply-runtime"}}]


def test_metrics_scrape_each_replica() -> None:
    """VictoriaMetrics discovers pod endpoints instead of sampling a load-balanced Service."""
    config = resource(render(), "ConfigMap", "-victoria-metrics")
    scrape_config = yaml.safe_load(config["data"]["scrape.yml"])
    jobs = {job["job_name"]: job for job in scrape_config["scrape_configs"]}
    assert jobs["camply-backend"]["dns_sd_configs"][0]["type"] == "A"
    assert jobs["camply-worker"]["dns_sd_configs"][0]["port"] == 8001


def test_victoria_metrics_rolls_out_when_worker_scraping_changes() -> None:
    """Enabling workers reloads scrape configuration; scaling DNS targets needs no reload."""
    disabled = render("--set", "worker.enabled=false")
    enabled = render("--set", "worker.enabled=true")
    scaled = render("--set", "worker.replicas=2")
    assert (
        resource(disabled, "ConfigMap", "-victoria-metrics")["data"]
        != resource(enabled, "ConfigMap", "-victoria-metrics")["data"]
    )
    pods = [
        resource(items, "Deployment", "-victoria-metrics")["spec"]["template"]
        for items in (disabled, enabled, scaled)
    ]
    assert (
        pods[0]["metadata"]["annotations"]["checksum/config"]
        != pods[1]["metadata"]["annotations"]["checksum/config"]
    )
    assert pods[1] == pods[2]


def test_long_release_names_remain_valid() -> None:
    """Generated Service and RBAC names stay within Kubernetes DNS label limits."""
    items = render("--set", "fullnameOverride=" + "camply" * 12)
    assert all(len(item["metadata"]["name"]) <= 63 for item in items)


@pytest.mark.parametrize(
    "args",
    [
        ["--set", "postgresql.enabled=false"],
        ["--set", "route.enabled=true"],
        ["--set", "gateway.enabled=true"],
        ["--set", "frontend.enabled=false", "--set", "ingress.enabled=true"],
    ],
)
def test_incomplete_configuration_rejected(args: list[str]) -> None:
    """Invalid external-service and routing choices fail before installation."""
    result = subprocess.run(
        [str(HELM), "template", "test", str(CHART), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Error" in result.stderr


def test_reserved_environment_cannot_bypass_migrations() -> None:
    """User environment cannot enable competing launcher migrations or reroute its DB."""
    items = render(
        "--set",
        "backend.env.SKIP_MIGRATIONS=0",
        "--set",
        "backend.env.CAMPLY_DB_HOST=wrong-db",
    )
    container = resource(items, "Deployment", "-backend")["spec"]["template"]["spec"][
        "containers"
    ][0]
    env = {e["name"]: e.get("value") for e in container["env"]}
    assert env["SKIP_MIGRATIONS"] == "1"
    assert env["CAMPLY_DB_HOST"] == "test-camply-postgresql"


@pytest.mark.parametrize(
    "setting",
    [
        "backned.replicas=2",
        "backend.replicas=-1",
        "backend.service=null",
        "database.port=70000",
        "backend.probes.readiness.timeoutSeconds=0",
        "ingress.enabld=true",
        "postgresql.persistence.accessModes={WrongMode}",
    ],
)
def test_schema_rejects_operator_mistakes(setting: str) -> None:
    """Schema errors identify invalid values before Kubernetes sees a manifest."""
    result = subprocess.run(
        [str(HELM), "template", "test", str(CHART), "--set", setting],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "schema" in result.stderr.lower()


def test_probes_separate_readiness_and_allow_overrides() -> None:
    """Dependency failures affect readiness, and native handler overrides replace defaults."""
    items = render()
    app = resource(items, "Deployment", "-backend")["spec"]["template"]["spec"][
        "containers"
    ][0]
    assert app["livenessProbe"]["httpGet"]["path"] == "/api/ping"
    assert app["readinessProbe"]["httpGet"]["path"] == "/api/health"
    items = render(
        "--set",
        "backend.probes.startup=false",
        "--set",
        "backend.probes.readiness.timeoutSeconds=4",
        "--set",
        "backend.probes.liveness.exec.command={custom-check}",
    )
    app = resource(items, "Deployment", "-backend")["spec"]["template"]["spec"][
        "containers"
    ][0]
    assert "startupProbe" not in app
    assert app["readinessProbe"]["timeoutSeconds"] == 4
    assert app["livenessProbe"]["exec"]["command"] == ["custom-check"]
    assert "httpGet" not in app["livenessProbe"]


def test_service_monitor_and_vm_service_scrape_select_metrics_services() -> None:
    """Existing Prometheus or VictoriaMetrics Operators discover API and worker endpoints."""
    items = render(
        "--set",
        "serviceMonitor.enabled=true",
        "--set",
        "serviceMonitor.labels.release=monitoring",
        "--set",
        "vmServiceScrape.enabled=true",
        "--set",
        "vmServiceScrape.labels.release=victoria",
        "--set",
        "victoriaMetrics.enabled=false",
        "--set",
        "victoriaMetrics.externalUrl=http://vmsingle.observability.svc:8428",
        "--set-literal",
        'victoriaMetrics.queryFilter={namespace="camply"}',
    )
    for kind, label_key, label_val in (
        ("ServiceMonitor", "release", "monitoring"),
        ("VMServiceScrape", "release", "victoria"),
    ):
        monitor = resource(items, kind, "-metrics")
        assert monitor["metadata"]["labels"][label_key] == label_val
        assert monitor["spec"]["namespaceSelector"] == {"matchNames": ["camply"]}
        assert monitor["spec"]["endpoints"][0]["port"] == "metrics"
        selector = monitor["spec"]["selector"]["matchLabels"]
        selected = [
            i
            for i in items
            if i["kind"] == "Service"
            and all(i["metadata"]["labels"].get(k) == v for k, v in selector.items())
        ]
        assert {i["metadata"]["name"] for i in selected} == {
            "test-camply-backend-metrics",
            "test-camply-worker-metrics",
        }
    assert not any(
        i["kind"] == "Deployment"
        and i["metadata"]["name"].endswith("-victoria-metrics")
        for i in items
    )
    backend_env = {
        e["name"]: e.get("value")
        for e in resource(items, "Deployment", "-backend")["spec"]["template"]["spec"][
            "containers"
        ][0]["env"]
    }
    assert (
        backend_env["CAMPLY_PROMETHEUS_URL"] == "http://vmsingle.observability.svc:8428"
    )
    assert backend_env["CAMPLY_PROMETHEUS_EXTRA_FILTER"] == '{namespace="camply"}'


def test_install_notes_and_helm_connection_test() -> None:
    """Helm users receive troubleshooting instructions and can test the installed release."""
    notes = (CHART / "templates/NOTES.txt").read_text()
    assert "helm test" in notes
    assert "logs" in notes
    assert "CAMPLY_AUTH_MODE" in notes
    hook = resource(render(), "Pod", "-connection-test")
    assert hook["metadata"]["annotations"]["helm.sh/hook"] == "test"
    assert hook["metadata"]["annotations"]["helm.sh/hook-delete-policy"] == (
        "before-hook-creation"
    )
    assert hook["spec"]["automountServiceAccountToken"] is False
    assert "/api/health" in " ".join(hook["spec"]["containers"][0]["args"])
    assert not any(i["kind"] == "Pod" for i in render("--set", "tests.enabled=false"))


def test_schema_allows_native_extensions_and_rejects_conflicting_handlers(
    tmp_path: Path,
) -> None:
    """Validation permits user metadata/env/native objects but rejects impossible probes."""
    values = tmp_path / "values.yaml"
    values.write_text(
        yaml.safe_dump(
            {
                "env": {
                    "CUSTOM_BOOLEAN": True,
                    "CUSTOM_NUMBER": 2,
                    "CUSTOM_SECRET": {
                        "valueFrom": {
                            "secretKeyRef": {"name": "synthetic", "key": "value"}
                        }
                    },
                },
                "podAnnotations": {"custom.example/annotation": "value"},
                "extraObjects": [
                    {
                        "apiVersion": "v1",
                        "kind": "ConfigMap",
                        "metadata": {"name": "synthetic"},
                        "data": {"custom": "value"},
                    }
                ],
            }
        )
    )
    assert render("-f", str(values))
    result = subprocess.run(
        [
            str(HELM),
            "template",
            "test",
            str(CHART),
            "--set",
            "backend.probes.liveness.exec.command={check}",
            "--set",
            "backend.probes.liveness.httpGet.path=/ping",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0


def test_ci_lifecycle_uses_the_source_image() -> None:
    """The required CI pipeline verifies the locally built image and Helm smoke suite."""
    ci = yaml.safe_load((ROOT / ".github/workflows/ci-checks.yaml").read_text())
    tasks = [
        item.get("task")
        for job in ci["jobs"].values()
        for item in job.get("strategy", {}).get("matrix", {}).get("include", [])
    ]
    assert "build" in tasks
    assert "helm:smoke" in tasks
    assert "smoke" in ci["jobs"]


def test_notes_render_release_specific_commands(tmp_path: Path) -> None:
    """Render the same notes offline on Helm 3/4 without install-time discovery."""
    preview = tmp_path / "chart"
    shutil.copytree(CHART, preview)
    (preview / "notes-preview.txt").write_text(
        (CHART / "templates/NOTES.txt").read_text()
    )
    (preview / "templates/notes-preview.yaml").write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: notes-preview\ndata:\n"
        '  notes: {{ tpl (.Files.Get "notes-preview.txt") . | quote }}\n'
    )
    result = subprocess.run(
        [
            str(HELM),
            "template",
            "operator-notes",
            str(preview),
            "--namespace",
            "camply",
            "--set",
            "fullnameOverride=operator-notes",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    items = [item for item in yaml.safe_load_all(result.stdout) if item]
    notes = resource(items, "ConfigMap", "notes-preview")["data"]["notes"]
    assert "helm test operator-notes -n camply --logs" in notes
    assert "svc/operator-notes-frontend 8080:8080" in notes
    assert "logs job/operator-notes-migrate-" in notes


def test_ha_autoscaling_pdb_and_keda_friendly_replicas(tmp_path: Path) -> None:
    """Support KEDA nullable replicas, native HPA, PDB, per-role scheduling, and pullPolicy."""
    values = tmp_path / "ha.yaml"
    values.write_text(
        yaml.safe_dump(
            {
                "image": {"tag": "v2.52.0"},
                "migrations": {"waitForBackend": False},
                "backend": {
                    "replicas": 2,
                    "minReadySeconds": 10,
                    "strategy": {
                        "type": "RollingUpdate",
                        "rollingUpdate": {"maxSurge": 1, "maxUnavailable": 0},
                    },
                    "podDisruptionBudget": {"enabled": True, "minAvailable": 1},
                    "autoscaling": {
                        "enabled": True,
                        "minReplicas": 2,
                        "maxReplicas": 6,
                        "targetCPUUtilizationPercentage": 70,
                    },
                    "topologySpreadConstraints": [
                        {
                            "maxSkew": 1,
                            "topologyKey": "kubernetes.io/hostname",
                            "whenUnsatisfiable": "ScheduleAnyway",
                        }
                    ],
                },
                "worker": {
                    "replicas": None,
                    "terminationGracePeriodSeconds": 180,
                    "podDisruptionBudget": {"enabled": True, "maxUnavailable": 1},
                },
            }
        )
    )
    items = render("-f", str(values))

    backend_dep = resource(items, "Deployment", "-backend")
    assert "replicas" not in backend_dep["spec"]
    assert backend_dep["spec"]["minReadySeconds"] == 10
    assert backend_dep["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    backend_pod = backend_dep["spec"]["template"]["spec"]
    assert backend_pod["containers"][0]["imagePullPolicy"] == "IfNotPresent"
    assert (
        backend_pod["containers"][0]["securityContext"]["readOnlyRootFilesystem"]
        is True
    )
    assert len(backend_pod["topologySpreadConstraints"]) == 1
    assert "preStop" in backend_pod["containers"][0]["lifecycle"]

    worker_dep = resource(items, "Deployment", "-worker")
    assert "replicas" not in worker_dep["spec"]
    worker_pod = worker_dep["spec"]["template"]["spec"]
    assert worker_pod["terminationGracePeriodSeconds"] == 180
    assert "--api-url" not in worker_pod["initContainers"][0]["args"]

    hpa = resource(items, "HorizontalPodAutoscaler", "-backend")
    assert hpa["spec"]["minReplicas"] == 2
    assert hpa["spec"]["maxReplicas"] == 6

    backend_pdb = resource(items, "PodDisruptionBudget", "-backend")
    assert backend_pdb["spec"]["minAvailable"] == 1
    worker_pdb = resource(items, "PodDisruptionBudget", "-worker")
    assert worker_pdb["spec"]["maxUnavailable"] == 1
