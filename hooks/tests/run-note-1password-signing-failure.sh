#!/bin/bash
# DESC: Run the note-1password-signing-failure hook against its cases
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 -I "$HERE/test_note_1password_signing_failure.py"
