"""
Lightweight subprocess helpers for cloud CLI calls.
"""

import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Union


def run_subprocess_safe(
    cmd: List[str],
    *,
    timeout: int = 10,
    cwd: Optional[Union[str, Path]] = None,
    env: Optional[Dict[str, str]] = None,
    capture_output: bool = True,
    text: bool = True,
    check: bool = False,
    input: Optional[str] = None,
) -> subprocess.CompletedProcess:
    """
    Run subprocess with safe handling of TimeoutExpired and FileNotFoundError.
    Returns a CompletedProcess; on timeout/not-found, returncode is -1 or -2.
    """
    try:
        return subprocess.run(
            cmd,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
            cwd=cwd,
            env=env,
            check=check,
            input=input,
        )
    except subprocess.TimeoutExpired as e:
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=-1,
            stdout=getattr(e, "stdout", "") or "",
            stderr=f"Timeout after {timeout} seconds",
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=-2,
            stdout="",
            stderr=f"Command not found: {cmd[0] if cmd else 'unknown'}",
        )
