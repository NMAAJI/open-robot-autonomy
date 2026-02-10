-- Cloud-side simulator storage (SQLite).

CREATE TABLE IF NOT EXISTS simulation_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    urdf_path TEXT NOT NULL,
    hardware_profile_json TEXT NOT NULL,
    coordinator_reports_json TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
