#!/usr/bin/env bash
# Bounded application check of a stack owned by the current lab account.
set -euo pipefail
region=${FG_REGION:-us-east-1}
[[ $region == us-east-1 || $region == eu-north-1 ]] || exit 2
export AWS_DEFAULT_REGION=$region AWS_REGION=$region AWS_PAGER=""
# Git Bash retains the CR from the Windows CLI in command substitutions.
if [[ ${OSTYPE:-} == msys* ]]; then
  aws() { command aws "$@" | tr -d '\r'; }
fi
[[ ${INCLUDED_LAB:-} == confirmed && ${1:-} =~ ^fg-[0-9a-f]{10}$ ]] || exit 2
[[ $(aws sts get-caller-identity --query Account --output text) == "${LAB_ACCOUNT:?}" ]] || exit 2
stack=$1
out(){ aws cloudformation describe-stacks --stack-name "$stack" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text; }
fleet=$(out FleetName)
endpoint=$(out Endpoint)
[[ $fleet == "$stack"-Fleet-* && $endpoint =~ ^http://[A-Za-z0-9-]+\."${region}"\.elb\.amazonaws\.com/verified$ ]] || exit 2
mkdir -p ".local/$stack"
for minute in {1..8}; do
  aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$fleet" --query 'AutoScalingGroups[0].[DesiredCapacity,Instances[*].LifecycleState]' | tee ".local/$stack/fleet-$minute.json"
  if ((minute<=5)); then
    for i in {1..60}; do curl --silent --show-error --fail --max-time 4 "$endpoint" -o /dev/null; sleep 1; done
  else sleep 60; fi
done
aws autoscaling describe-scaling-activities --auto-scaling-group-name "$fleet" > ".local/$stack/activities.json"
echo "Check for 2 to 3 healthy instances and completed scaling activity before claiming scale-out."
