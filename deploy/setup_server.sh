#!/bin/bash
# Set up the app server (Amazon Linux 2023). Runs once from EC2 user data, as root.
# Progress goes to /var/log/airbnb-setup.log and to s3://$BUCKET/logs/setup.log (deploy/status.sh shows it).
#
# Steps: packages -> database check -> Inside Airbnb download -> Zillow tables + start the app
#        -> Spark ETL into RDS -> review embeddings into ChromaDB -> restart the app
# Re-running a step by hand, e.g. the review index:
#   sudo -u airbnb /opt/airbnb/deploy/with_db_secret.sh /opt/airbnb/.venv/bin/python rag/build_index.py
set -euo pipefail
source /etc/airbnb.env
export AWS_DEFAULT_REGION
APP=/opt/airbnb
LOG=/var/log/airbnb-setup.log
exec > >(tee -a "$LOG") 2>&1

push_log() { aws s3 cp "$LOG" "s3://$BUCKET/logs/setup.log" --only-show-errors || true; }
step() { echo; echo "=== $(date -u '+%Y-%m-%d %H:%M:%S') UTC  STEP $*"; push_log; }
trap 'echo "=== FAILED at line $LINENO (exit $?)"; push_log' ERR

step "1/7 packages and Python environment"
dnf install -y -q python3.11 python3.11-pip java-17-amazon-corretto-headless jq
id airbnb >/dev/null 2>&1 || useradd -r -m -d /home/airbnb -s /sbin/nologin airbnb
python3.11 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt" -r "$APP/app/requirements.txt" -r "$APP/rag/requirements.txt" cryptography
# PYSPARK_PYTHON: Spark's worker processes must use the venv's Python 3.11, not the system 3.9
cat > "$APP/.env" <<EOF
HOUSING_SOURCE=mysql
CHROMA_DIR=$APP/data/chroma_db
SPARK_DRIVER_MEMORY=5g
PYSPARK_PYTHON=$APP/.venv/bin/python
PYSPARK_DRIVER_PYTHON=$APP/.venv/bin/python
RAG_MAX_TOKENS=128
EOF
chmod +x "$APP"/deploy/*.sh
chown -R airbnb:airbnb "$APP"
RUN=(sudo -u airbnb -H "$APP/deploy/with_db_secret.sh")
PY="$APP/.venv/bin/python"

# Database queries go through pymysql: MySQL 8.4 logs in with caching_sha2_password, which
# pymysql handles (with the cryptography package) and the MariaDB command-line client may not.
SQL=("${RUN[@]}" "$PY" deploy/sql.py)

step "2/7 database connection"
"${SQL[@]}" "SELECT VERSION() AS mysql_version"

step "3/7 download Inside Airbnb files"
"${RUN[@]}" "$PY" scripts/download_data.py

step "4/7 Zillow housing tables, then start the app"
"${RUN[@]}" "$PY" scripts/prepare_zillow.py --load-mysql
cp "$APP/deploy/airbnb-app.service" /etc/systemd/system/airbnb-app.service
systemctl daemon-reload
systemctl enable --now airbnb-app
echo "app started on port 8501 (housing page works now; chatbot after step 6)"

step "5/7 Spark ETL: raw files -> staging Parquet -> star schema in RDS"
"${RUN[@]}" "$PY" spark/etl_warehouse.py --init-schema

# A t3.large (the largest type the Learner Lab allows) embeds only ~20-30 reviews a second, so the
# server indexes a lighter set than the rag/ defaults: reviews since 2024, up to 5 per listing,
# cut to 128 tokens (RAG_MAX_TOKENS above). Resumable if the lab session ends mid-build.
step "6/7 review embeddings into ChromaDB"
"${RUN[@]}" "$PY" rag/build_index.py --since 2024-01-01 --per-listing 5 --min-words 10

step "7/7 restart the app with the finished index"
systemctl restart airbnb-app
"${SQL[@]}" "SELECT table_name, table_rows FROM information_schema.tables WHERE table_schema = 'airbnb_dw' ORDER BY table_name"
echo "=== SETUP COMPLETE"
push_log
