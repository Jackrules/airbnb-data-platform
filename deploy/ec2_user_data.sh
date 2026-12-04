#!/bin/bash
# EC2 user data (first boot only). create_stack.sh fills in the __PLACEHOLDERS__.
# Fetches the code bundle from S3 and runs deploy/setup_server.sh. No passwords here:
# the server reads the database password from Secrets Manager when it needs it.
set -euxo pipefail
cat > /etc/airbnb.env <<EOF
BUCKET=__BUCKET__
DB_HOST=__DB_HOST__
DB_SECRET_ARN=__SECRET_ARN__
AWS_DEFAULT_REGION=__REGION__
EOF
chmod 644 /etc/airbnb.env
dnf install -y -q unzip
aws s3 cp s3://__BUCKET__/code/bundle.zip /tmp/bundle.zip --region __REGION__
mkdir -p /opt/airbnb
unzip -oq /tmp/bundle.zip -d /opt/airbnb
bash /opt/airbnb/deploy/setup_server.sh
