"""Regression tests for deployment container lookup."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_container_id_without_compose(tmp_path):
    script = (ROOT / "deploy/staging/deploy.sh").read_text(encoding="utf-8")
    start = script.index("container_id() {")
    end = script.index("\n}", start) + 2
    function = script[start:end]

    mock = tmp_path / "docker"
    mock.write_text(
        "#!/bin/bash\n"
        '[[ "$1" == ps && "$2" == -aq ]] || exit 1\n'
        '[[ "$3" == --filter ]] || exit 1\n'
        '[[ "$4" == "label=com.docker.compose.project=city-duma-production" ]] || exit 1\n'
        '[[ "$5" == --filter ]] || exit 1\n'
        '[[ "$6" == "label=com.docker.compose.service=db" ]] || exit 1\n'
        'echo "test-container-id"\n',
        encoding="utf-8",
    )
    mock.chmod(0o755)

    result = subprocess.run(
        [
            "bash",
            "-c",
            (
                "set -euo pipefail\n"
                'export PATH="$1:$PATH"\n'
                "unset APP_IMAGE\n"
                "PROJECT=city-duma-production\n"
                f"{function}\n"
                "container_id db"
            ),
            "bash",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "test-container-id"
