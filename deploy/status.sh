#!/usr/bin/env bash
# Show the deployment's state from CloudShell: server, database, URL and the setup log.
set -uo pipefail
export AWS_DEFAULT_REGION=${AWS_REGION:-us-east-1}
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-airbnb-platform-$ACCOUNT}
aws ec2 describe-instances --filters Name=tag:Name,Values=airbnb-app \
  --query 'Reservations[].Instances[].{id:InstanceId,state:State.Name,type:InstanceType,ip:PublicIpAddress}' --output table
aws rds describe-db-instances --db-instance-identifier airbnb-dw \
  --query 'DBInstances[0].{db:DBInstanceIdentifier,status:DBInstanceStatus,class:DBInstanceClass}' --output table 2>/dev/null
IP=$(aws ec2 describe-instances --filters Name=tag:Name,Values=airbnb-app Name=instance-state-name,Values=running \
     --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
echo "App URL: http://$IP:8501"
echo "--- setup log (last ${1:-25} lines)"
aws s3 cp "s3://$BUCKET/logs/setup.log" - 2>/dev/null | grep -v '^\s*$' | tail -n "${1:-25}" || echo "(no log yet: the server is still installing packages)"
