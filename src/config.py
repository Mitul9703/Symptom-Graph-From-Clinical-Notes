import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


def load_env_file(env_path: Path = ENV_FILE) -> None:
    """
    Load simple KEY=VALUE pairs from a project-local .env file.
    Existing environment variables take precedence.
    """
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if not key:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]

        os.environ.setdefault(key, value)


def get_required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(
            f"Missing required environment variable: {name}. "
            f"Set it in the project .env file or your shell environment."
        )
    return value


def get_metamap_paths() -> tuple[Path, Path]:
    """
    Return the MetaMap executable path and index directory from environment.
    """
    load_env_file()

    metamap_bin = Path(get_required_env("METAMAP_BIN")).expanduser()
    metamap_index_dir = Path(get_required_env("METAMAP_INDEX_DIR")).expanduser()

    if not metamap_bin.exists():
        raise FileNotFoundError(f"MetaMap executable not found: {metamap_bin}")

    if not metamap_index_dir.exists():
        raise FileNotFoundError(f"MetaMap index directory not found: {metamap_index_dir}")

    return metamap_bin, metamap_index_dir
