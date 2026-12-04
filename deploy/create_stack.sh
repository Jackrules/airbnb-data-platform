#!/usr/bin/env bash
# Create the AWS deployment from AWS CloudShell (AWS Academy Learner Lab, us-east-1).
#
#   S3 bucket   airbnb-platform-<account>   code bundle, bootstrap log
#   RDS MySQL   airbnb-dw (db.t3.small)     warehouse airbnb_dw, private (only the app server reaches it)
#   EC2         airbnb-app (t3.large)       Spark ETL, ChromaDB review index, Streamlit on port 8501
#   Secrets     RDS master password, generated and stored by AWS; nobody types or sees it
#
# Usage (in CloudShell, with the bundle uploaded):
#   unzip -oq airbnb-platform-bundle.zip -d airbnb-platform && cd airbnb-platform
#   bash deploy/create_stack.sh
# Safe to re-run: existing resources are reused.
set -euo pipefail

REGION=${AWS_REGION:-us-east-1}
export AWS_DEFAULT_REGION=$REGION
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-airbnb-platform-$ACCOUNT}
DB_ID=airbnb-dw
DB_CLASS=${DB_CLASS:-db.t3.small}
EC2_TYPE=${EC2_TYPE:-t3.large}
NAME_TAG=airbnb-app
HERE=$(cd "$(dirname "$0")/.." && pwd)

say() { printf '\n== %s\n' "$*"; }

say "S3 bucket $BUCKET"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3api create-bucket --bucket "$BUCKET" >/dev/null
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
fi
# The bundle is this folder zipped (code + the Zillow CSVs in data/raw/zillow/).
BUNDLE=${BUNDLE:-$HOME/airbnb-platform-bundle.zip}
if [ ! -f "$BUNDLE" ]; then
  ( cd "$HERE" && zip -qr /tmp/bundle.zip . -x '.git/*' '*/__pycache__/*' 'data/processed/*' ) && BUNDLE=/tmp/bundle.zip
fi
aws s3 cp "$BUNDLE" "s3://$BUCKET/code/bundle.zip" --only-show-errors
echo "uploaded code bundle $BUNDLE"

say "Security groups"
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
sg() {  # sg <name> <description>  -> id (created if missing)
  local id
  id=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$1" Name=vpc-id,Values="$VPC" \
       --query 'SecurityGroups[0].GroupId' --output text)
  if [ "$id" = "None" ]; then
    id=$(aws ec2 create-security-group --group-name "$1" --description "$2" --vpc-id "$VPC" --query GroupId --output text)
  fi
  echo "$id"
}
APP_SG=$(sg airbnb-app-sg "Airbnb platform app server: Streamlit 8501, EC2 Instance Connect")
DB_SG=$(sg airbnb-db-sg "Airbnb platform RDS: MySQL from the app server only")
allow() { aws ec2 authorize-security-group-ingress --group-id "$1" "${@:2}" >/dev/null 2>&1 || true; }
allow "$APP_SG" --protocol tcp --port 8501 --cidr 0.0.0.0/0
allow "$APP_SG" --protocol tcp --port 22 --cidr 18.206.107.24/29   # EC2 Instance Connect (browser), us-east-1
allow "$DB_SG" --protocol tcp --port 3306 --source-group "$APP_SG"
echo "app $APP_SG, db $DB_SG"

say "RDS MySQL $DB_ID ($DB_CLASS)"
if ! aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
  aws rds create-db-instance --db-instance-identifier "$DB_ID" --engine mysql \
    --db-instance-class "$DB_CLASS" --allocated-storage 20 --storage-type gp2 \
    --master-username admin --manage-master-user-password \
    --vpc-security-group-ids "$DB_SG" --no-publicly-accessible --no-multi-az \
    --backup-retention-period 0 --tags Key=project,Value=airbnb-platform >/dev/null
  echo "creating (about 10 minutes)"
fi
SECRET_ARN=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" \
  --query 'DBInstances[0].MasterUserSecret.SecretArn' --output text)
echo "master password stored in Secrets Manager: $SECRET_ARN"

say "EC2 $NAME_TAG ($EC2_TYPE)"
IID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=$NAME_TAG \
      Name=instance-state-name,Values=pending,running,stopping,stopped \
      --query 'Reservations[0].Instances[0].InstanceId' --output text)
if [ "$IID" = "None" ]; then
  echo "waiting for RDS to be available before starting the server (it loads the warehouse)"
  aws rds wait db-instance-available --db-instance-identifier "$DB_ID"
  DB_HOST=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" \
            --query 'DBInstances[0].Endpoint.Address' --output text)
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
        --query Parameter.Value --output text)
  sed -e "s|__BUCKET__|$BUCKET|" -e "s|__DB_HOST__|$DB_HOST|" -e "s|__SECRET_ARN__|$SECRET_ARN|" \
      -e "s|__REGION__|$REGION|" "$HERE/deploy/ec2_user_data.sh" > /tmp/user_data.sh
  KEY_ARGS=()
  if aws ec2 describe-key-pairs --key-names vockey >/dev/null 2>&1; then KEY_ARGS=(--key-name vockey); fi
  IID=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$EC2_TYPE" "${KEY_ARGS[@]}" \
        --iam-instance-profile Name=LabInstanceProfile --security-group-ids "$APP_SG" \
        --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=30,VolumeType=gp3}' \
        --user-data file:///tmp/user_data.sh \
        --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME_TAG},{Key=project,Value=airbnb-platform}]" \
        --query 'Instances[0].InstanceId' --output text)
  echo "launched $IID"
fi
aws ec2 wait instance-running --instance-ids "$IID"

# A fixed address, so the URL survives the lab stopping and restarting the instance.
EIP=$(aws ec2 describe-addresses --filters Name=instance-id,Values="$IID" --query 'Addresses[0].PublicIp' --output text)
if [ "$EIP" = "None" ]; then
  ALLOC=$(aws ec2 allocate-address --domain vpc --tag-specifications \
          'ResourceType=elastic-ip,Tags=[{Key=project,Value=airbnb-platform}]' --query AllocationId --output text 2>/dev/null || true)
  if [ -n "$ALLOC" ]; then
    aws ec2 associate-address --instance-id "$IID" --allocation-id "$ALLOC" >/dev/null
  fi
  EIP=$(aws ec2 describe-instances --instance-ids "$IID" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
fi

say "Done"
echo "App URL:        http://$EIP:8501   (pages appear as the server finishes setting up, about 1 hour)"
echo "Progress:       bash deploy/status.sh"
echo "Instance:       $IID"
