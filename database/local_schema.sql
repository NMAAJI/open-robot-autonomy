-- Local SQLite schema for offline intelligence.

CREATE TABLE IF NOT EXISTS hardware_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    robot_type TEXT NOT NULL,
    motor_count INTEGER NOT NULL,
    motor_type TEXT NOT NULL,
    motor_driver TEXT NOT NULL,
    battery_voltage REAL NOT NULL,
    battery_current REAL NOT NULL,
    sensors_present TEXT NOT NULL,
    emergency_stop_available INTEGER NOT NULL,
    offline_capable INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS safety_limits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    max_joint_velocity REAL NOT NULL,
    max_joint_effort REAL NOT NULL,
    max_temperature_c REAL NOT NULL,
    max_voltage_v REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS robot_structure (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    urdf_path TEXT NOT NULL,
    joint_name TEXT NOT NULL,
    joint_type TEXT NOT NULL,
    limit_lower REAL,
    limit_upper REAL,
    limit_effort REAL,
    limit_velocity REAL,
    parent_link TEXT NOT NULL,
    child_link TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS known_behaviors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    behavior_key TEXT NOT NULL,
    description TEXT NOT NULL,
    confidence REAL NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    component TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cloud_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    update_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    applied_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS coordinator_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    summary TEXT NOT NULL,
    report_json TEXT NOT NULL,
    sync_status TEXT NOT NULL,
    synced_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS perception_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pose_json TEXT NOT NULL,
    map_json TEXT NOT NULL,
    confidence REAL NOT NULL,
    source_topic TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS navigation_advisories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    advisory_json TEXT NOT NULL,
    confidence REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learning_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    insight_type TEXT NOT NULL,
    summary TEXT NOT NULL,
    confidence REAL NOT NULL,
    source_window TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policy_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_name TEXT NOT NULL,
    description TEXT NOT NULL,
    rationale TEXT NOT NULL,
    confidence REAL NOT NULL,
    based_on_insights TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS distillation_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    accepted TEXT NOT NULL,
    rejected TEXT NOT NULL,
    rationale TEXT NOT NULL,
    source_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS federation_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    accepted TEXT NOT NULL,
    rejected TEXT NOT NULL,
    rationale TEXT NOT NULL,
    peer_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS human_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    approval_id TEXT NOT NULL,
    source TEXT NOT NULL,
    decision TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS safety_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    state_hash TEXT NOT NULL,
    summary TEXT NOT NULL,
    unresolved_risks TEXT NOT NULL,
    audit_status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regression_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    regression_detected INTEGER NOT NULL,
    severity TEXT NOT NULL,
    domains TEXT NOT NULL,
    evidence TEXT NOT NULL,
    notes TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS release_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    release_id TEXT NOT NULL,
    version TEXT NOT NULL,
    snapshot_id TEXT,
    enabled INTEGER NOT NULL,
    activated_at TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS memory_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_table TEXT NOT NULL,
    time_range TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS compaction_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    tables TEXT NOT NULL,
    reduction_ratio REAL NOT NULL,
    notes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS governance_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    fleet_position TEXT NOT NULL,
    flags TEXT NOT NULL,
    rationale TEXT NOT NULL,
    peer_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS introspection_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS health_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    overall_score INTEGER NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS human_acknowledgements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_type TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documentation_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ros_advisory_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fleet_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);
