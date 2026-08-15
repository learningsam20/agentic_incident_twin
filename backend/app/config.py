from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Simulation master switch. true = local stand-ins for AWS (CloudWatch /
    # EventBridge / S3 / Bedrock), ServiceNow, and ccloud; false = real services.
    simulate: bool = True

    # CockroachDB (memory layer)
    cockroach_host: str = "localhost"
    cockroach_port: int = 26257
    cockroach_user: str = "root"
    cockroach_password: str = ""  # empty = local root / no auth
    cockroach_db: str = "incidenttwin"
    cockroach_sslmode: str = "disable"
    vector_dim: int = 1536

    # Target app database
    checkout_db_host: str = "localhost"
    checkout_db_port: int = 26257
    checkout_db: str = "checkout"

    # Backend API (IncidentTwin)
    backend_host: str = "0.0.0.0"
    backend_port: int = 5091
    backend_ws_url: str = "ws://localhost:5091/ws"
    cors_origins: str = "http://localhost:5090,http://localhost:5093,http://127.0.0.1:5090,http://127.0.0.1:5093"
    target_app_url: str = "http://localhost:5094"

    # Target app (checkout-api demo): 5093 UI / 5094 API
    app_host: str = "0.0.0.0"
    app_ui_port: int = 5093
    app_api_port: int = 5094
    fault_mode: str = "none"
    telemetry_ingest_url: str = "http://localhost:5091/telemetry/ingest"

    # AWS (simulated)
    aws_region: str = "us-east-1"
    use_real_bedrock: bool = False
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20240620-v1"
    bedrock_embed_model: str = "amazon.titan-embed-text-v2"
    s3_bucket: str = "incidenttwin-artifacts"
    cloudwatch_period_secs: int = 10
    cloudwatch_alarm_window_secs: int = 20
    alarm_p99_latency_ms: float = 250.0
    alarm_error_rate_pct: float = 5.0
    cloudwatch_namespace: str = "IncidentTwin"

    # Real AWS credentials (SIMULATE=false). Leave empty to use the standard
    # boto3 credential chain (AWS_ACCESS_KEY_ID env / ~/.aws/credentials).
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_session_token: str | None = None

    # Real ServiceNow REST API (SIMULATE=false). Instance e.g. dev12345.service-now.com.
    snow_scheme: str = "https"
    snow_instance: str = ""
    snow_user: str = ""
    snow_password: str = ""

    # Remediation (programmatic CockroachDB scaling)
    # ccloud_mode: simulate = local stand-in | cloud = CockroachDB Cloud REST
    # API (PATCH /api/v1/clusters/{id}) | sql = programmatic SQL against this
    # CockroachDB (self-hosted / demo) | cli = ccloud CLI binary.
    ccloud_mode: str = "simulate"  # simulate | cloud | sql | cli
    ccloud_bin: str = "ccloud"
    cockroach_cluster_id: str = "demo-cluster-1234"
    remediation_target_cpu: int = 16
    sim_remediation_latency_ms: int = 120

    # CockroachDB Cloud API (CCLOUD_MODE=cloud): service-account secret with
    # CLUSTER_ADMIN or CLUSTER_OPERATOR_WRITER on the cluster.
    cockroach_api_key: str = ""
    cockroach_cloud_url: str = "https://cockroachlabs.cloud"
    # ccloud CLI addresses clusters by NAME; used by CCLOUD_MODE=cli.
    cockroach_cluster_name: str = ""

    # CockroachDB Cloud Managed MCP Server (streamable HTTP). Authenticates
    # with the same COCKROACH_API_KEY (service-account secret) bearer token and
    # is scoped to a single cluster via the mcp-cluster-id header. Read-only
    # tools (list_databases/get_table_schema/select_query/explain_query) are
    # used by the Context Agent for CMDB topology; write tools require consent.
    cockroach_mcp_url: str = ""
    cockroach_mcp_cluster_id: str = ""
    cockroach_mcp_type: str = "http"
    # Optional region_nodes JSON for the PATCH body, e.g. '{"us-east-1": 3}'.
    # Omit to leave node counts unchanged.
    cockroach_region_nodes: str = ""

    # Frontend UI (IncidentTwin Command Center)
    frontend_host: str = "0.0.0.0"
    frontend_port: int = 5090

    # Maintenance & RU optimization
    # When false, background DELETE operations on metric_samples table are disabled to conserve RUs.
    enable_metric_purge: bool = False


settings = Settings()
