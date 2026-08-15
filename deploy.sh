#!/usr/bin/env bash
# Forward to scripts/deploy_aws.sh
exec bash "$(dirname "$0")/scripts/deploy_aws.sh" "$@"
