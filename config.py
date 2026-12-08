"""Call-time configuration for isolated, loopback-only lab stacks."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PURPOSES = {"delivery": ("delivery", ["address"]),
            "analytics": ("analytics", ["order_history"]),
            "order_status": ("delivery", ["order_status"])}


@dataclass(frozen=True)
class Settings:
    stack_id: int
    run_dir: Path
    consent_port: int
    proc_ports: dict
    consent_url: str
    pep_mode: str
    fail_mode: str
    cache_ttl: float
    propagation: str
    drop_rate: float
    refresh_s: float
    latency_mean_ms: float
    latency_sd_ms: float
    test_hooks: bool
    admin_token: str
    processor_tokens: dict
    retention_days: int

    @classmethod
    def from_env(cls):
        sid = int(os.environ.get("STACK_ID", "0"))
        if not 0 <= sid <= 5743:
            raise ValueError("STACK_ID outside valid port range")
        run = Path(os.environ.get("RUN_DIR", ROOT / "runs" / f"stack_{sid}")).resolve()
        if not run.is_relative_to(ROOT) or run == ROOT:
            raise ValueError("RUN_DIR must be inside the workspace")
        cp = 8000 + sid * 10
        pp = {"delivery": 8101 + sid * 10, "analytics": 8102 + sid * 10}
        mode = os.environ.get("PEP_MODE", "h")
        fail = os.environ.get("FAIL_MODE", "closed")
        prop = os.environ.get("PROPAGATION", "push")
        ttl = float(os.environ.get("CACHE_TTL", "5"))
        drop = float(os.environ.get("DROP_RATE", "0"))
        refresh = float(os.environ.get("REFRESH_S", "10"))
        mean = float(os.environ.get("LATENCY_MEAN_MS", "0"))
        sd = float(os.environ.get("LATENCY_SD_MS", "15"))
        days = int(os.environ.get("RETENTION_DAYS", "180"))
        import math
        if mode not in {"h", "b1", "b2"} or fail not in {"open", "closed"} or prop not in {"push", "poll"}:
            raise ValueError("invalid enforcement configuration")
        if not all(math.isfinite(x) for x in (ttl, drop, refresh, mean, sd)) or min(ttl, mean, sd) < 0 or not 0 <= drop <= 1 or refresh <= 0 or days <= 0:
            raise ValueError("invalid numeric configuration")
        return cls(sid, run, cp, pp, f"http://{HOST}:{cp}", mode, fail, ttl, prop,
                   drop, refresh, mean, sd, os.environ.get("TEST_HOOKS") == "1",
                   os.environ.get("ADMIN_TOKEN", ""),
                   {p: os.environ.get(f"{p.upper()}_TOKEN", "") for p in pp}, days)

    def proc_url(self, proc_id):
        return f"http://{HOST}:{self.proc_ports[proc_id]}"
