from pathlib import Path
import pandas as pd


DATA_DIR = Path("data/raw")


def load_discharge_notes(nrows: int | None = None) -> pd.DataFrame:
    """
    Load discharge.csv from the local MIMIC data folder.

    Args:
        nrows: Optional number of rows to load for quick testing.

    Returns:
        pandas DataFrame containing note events.
    """
    file_path = DATA_DIR / "discharge.csv"

    if not file_path.exists():
        raise FileNotFoundError(f"Could not find file: {file_path}")

    df = pd.read_csv(file_path, nrows=nrows)

    return df


if __name__ == "__main__":
    df = load_discharge_notes(nrows=5)
    print(df.head())
    print(df.columns.tolist())

