import os
import subprocess
import sys
from pathlib import Path


def shutdown_windows() -> bool:
    """Request a normal shutdown without forcing other applications to close."""
    root = os.environ.get("SystemRoot")
    if sys.platform != "win32" or not root or not Path(root).is_absolute():
        return False
    try:
        subprocess.run(
            [str(Path(root) / "System32" / "shutdown.exe"), "/s", "/t", "0"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True
