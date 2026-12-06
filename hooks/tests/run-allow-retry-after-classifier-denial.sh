#!/bin/bash
# DESC: Run the allow-retry-after-classifier-denial hook against its cases

set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 -I "$HERE/test_allow_retry_after_classifier_denial.py"
