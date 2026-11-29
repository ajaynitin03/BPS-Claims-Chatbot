"""Optional malware scan of uploads with Microsoft Defender's command-line scanner."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from app.core.config import get_settings

MPCMD = Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe")


class MalwareDetected(ValueError):
    pass


class ScanUnavailable(ValueError):
    pass


def scan_bytes(data: bytes, suffix: str, runner=subprocess.run) -> str:  # noqa: ANN001
    """Returns 'clean', 'skipped' or 'unavailable'. Raises when a threat is found or scanning is required."""
    mode = get_settings().malware_scan
    if mode == "off":
        return "skipped"

    def unavailable(why: str) -> str:
        if mode == "required":
            raise ScanUnavailable(f"Malware scanning is required but {why}.")
        return "unavailable"

    if not MPCMD.exists():
        return unavailable("Microsoft Defender was not found")
    with tempfile.TemporaryDirectory(dir=get_settings().storage_dir) as tmp:
        target = Path(tmp) / f"upload{suffix}"
        try:
            target.write_bytes(data)
            result = runner([str(MPCMD), "-Scan", "-ScanType", "3", "-File", str(target), "-DisableRemediation"],
                            capture_output=True, text=True, timeout=60)
        except OSError:
            raise MalwareDetected("The file was blocked while being checked and has been rejected.") from None
        except subprocess.TimeoutExpired:
            return unavailable("the scan timed out")
    if result.returncode == 0:
        return "clean"
    if result.returncode == 2 and "threat" in (result.stdout or "").lower():
        raise MalwareDetected("Microsoft Defender reported a threat. The file was rejected.")
    return unavailable(f"the scanner returned code {result.returncode}")
