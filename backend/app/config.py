"""Application and pipeline settings. Override any field with an RL_-prefixed env var."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

# The three Amazon Reviews 2023 categories used by the project.
CATEGORIES = ["All_Beauty", "Appliances", "Video_Games"]
CATEGORY_LABELS = {"All_Beauty": "All Beauty", "Appliances": "Appliances", "Video_Games": "Video Games"}
HF_REPO = "McAuley-Lab/Amazon-Reviews-2023"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RL_", env_file=BACKEND_DIR / ".env", extra="ignore")

    data_dir: Path = BACKEND_DIR / "data"
    artifacts_dir: Path = BACKEND_DIR / "artifacts"
    index_name: str = "default"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    log_level: str = "info"
    # A review word is highlighted when its cosine similarity to a query word reaches this value.
    highlight_threshold: float = 0.6
    # Accounts. Set RL_JWT_SECRET to a long random value in any shared or deployed environment.
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_expire_hours: int = 72
    database_path: Path | None = None   # default: <data_dir>/app.sqlite
    # Demo accounts created by `python -m app.seed` (shopper@reviewlens.demo, analyst@reviewlens.demo).
    # When set, the app also makes sure they exist at startup (Render's free disk is wiped on restart).
    demo_password: str | None = None
    # The dashboard shows results computed on this index (deployments serve a smaller "lite" index but
    # report the research numbers measured on the full one). Defaults to index_name.
    eval_index_name: str | None = None
    # Analysts may re-run the dev evaluation from the dashboard (disabled on deployed servers).
    allow_eval_run: bool = True

    @property
    def db_path(self) -> Path:
        return self.database_path or (self.data_dir / "app.sqlite")

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def interim_dir(self) -> Path:
        return self.data_dir / "interim"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def models_dir(self) -> Path:
        return self.artifacts_dir / "models"

    @property
    def index_dir(self) -> Path:
        return self.artifacts_dir / "index" / self.index_name

    @property
    def eval_dir(self) -> Path:
        return self.artifacts_dir / "eval"


@lru_cache
def get_settings() -> Settings:
    return Settings()
