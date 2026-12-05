"""
Shared helpers for the Spark jobs: configuration, Spark session, raw-file readers.

Configuration comes from environment variables, or from a .env file in the repo
root (copy .env.example to .env). No credentials are stored in the code.
"""
import os
import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_env(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env into os.environ (real env vars win)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def mysql_settings() -> dict:
    load_env()
    return {
        "host": os.environ.get("MYSQL_HOST", "localhost"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DW_DB", "airbnb_dw"),
    }


def get_spark(app_name: str) -> SparkSession:
    """Local Spark session. On EMR, spark-submit supplies the master instead."""
    load_env()
    # Workers must run the same Python as this driver. Otherwise Spark starts whatever "python3"
    # is on the PATH (Python 3.9 on Amazon Linux 2023), which PySpark 4 cannot run.
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    builder = (
        SparkSession.builder.appName(app_name)
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "4g"))
        .config("spark.sql.shuffle.partitions", "16")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.showConsoleProgress", "false")
        # Bad values (blank prices, text in numeric columns) become NULL instead of
        # failing the job. Spark 4 turns ANSI mode on by default, so set it explicitly.
        .config("spark.sql.ansi.enabled", "false")
    )
    # Local by default. On EMR set SPARK_MASTER=yarn.
    builder = builder.master(os.environ.get("SPARK_MASTER", "local[*]"))
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def raw_path(raw_dir: str, name: str) -> str:
    """Path of a raw file. Accepts name.csv.gz or name.csv; works for hdfs:// and s3:// too."""
    if "://" in raw_dir:
        return f"{raw_dir.rstrip('/')}/{name}.csv.gz"
    for candidate in (f"{name}.csv.gz", f"{name}.csv"):
        path = Path(raw_dir) / candidate
        if path.exists():
            return str(path)
    raise FileNotFoundError(
        f"{name}.csv.gz not found in {raw_dir}. Run: python scripts/download_data.py"
    )


def read_raw_csv(spark: SparkSession, path: str, multiline: bool) -> DataFrame:
    """
    Read an Inside Airbnb CSV as strings (typing happens in the cleaning step).

    listings and reviews hold free text with embedded newlines and doubled quotes,
    so they need multiLine plus quote/escape set to the double quote character.
    """
    return (
        spark.read.option("header", True)
        .option("multiLine", multiline)
        .option("quote", '"')
        .option("escape", '"')
        .option("mode", "PERMISSIVE")
        .csv(path)
    )
