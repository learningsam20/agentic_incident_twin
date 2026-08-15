#!/usr/bin/env bash
# Forward to deploy_aws.sh
exec bash "$(dirname "$0")/deploy_aws.sh" "$@"

