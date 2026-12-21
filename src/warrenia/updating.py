"""Comprueba la última release y elige el instalador de esta plataforma."""

from __future__ import annotations

import os
import platform as host_platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import requests

from warrenia.paths import work_root

REPO = "tutanra/WarrenIA"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"


@dataclass(frozen=True)
class RemoteAsset:
    name: str
    url: str
    size: int


@dataclass(frozen=True)
class RemoteRelease:
    version: str
    assets: tuple[RemoteAsset, ...]


@dataclass(frozen=True)
class UpdateOffer:
    release: RemoteRelease
    asset: RemoteAsset
    token: str | None


def parse_version(text: str) -> tuple[int, ...]:
    cleaned = text.strip().lstrip("vV")
    numbers: list[int] = []
    for piece in cleaned.split("."):
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if not digits:
            break
        numbers.append(int(digits))
    return tuple(numbers) or (0,)


def is_newer(remote: str, current: str) -> bool:
    return parse_version(remote) > parse_version(current)


def choose_asset(
    assets: tuple[RemoteAsset, ...] | list[RemoteAsset],
    platform_name: str,
    machine: str | None = None,
) -> RemoteAsset | None:
    arm = _is_arm(machine if machine is not None else host_platform.machine())
    if platform_name == "win32":
        suffix = "-windows-arm64.exe" if arm else "-windows-x64.exe"
        matches = [asset for asset in assets if asset.name.endswith(suffix)]
    else:
        marker = "aarch64.AppImage" if arm else "x86_64.AppImage"
        matches = [asset for asset in assets if asset.name.endswith(marker)]
    return matches[-1] if matches else None


def _is_arm(machine: str) -> bool:
    return machine.lower() in {"aarch64", "arm64"}


def release_from_payload(payload: dict) -> RemoteRelease:
    tag = str(payload.get("tag_name") or "").lstrip("vV")
    assets: list[RemoteAsset] = []
    for item in payload.get("assets") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        url = str(item.get("url") or "")
        if not name or not url:
            continue
        assets.append(RemoteAsset(name=name, url=url, size=int(item.get("size") or 0)))
    return RemoteRelease(version=tag, assets=tuple(assets))


def resolve_token(environment: str, file_text: str | None, command_token: str | None) -> str | None:
    for candidate in (environment, file_text or "", command_token or ""):
        text = candidate.strip()
        if text:
            return text
    return None


def github_token() -> str | None:
    file_text = None
    path = work_root() / "github_token"
    if path.is_file():
        file_text = path.read_text(encoding="utf-8")
    return resolve_token(os.environ.get("WARRENIA_GITHUB_TOKEN", ""), file_text, _gh_token())


def fetch_offer(current: str, platform: str | None = None) -> UpdateOffer | None:
    token = github_token()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "WarrenIA"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.get(LATEST_URL, headers=headers, timeout=30)
    if response.status_code in {401, 403, 404}:
        return None
    response.raise_for_status()
    release = release_from_payload(response.json())
    if not release.version or not is_newer(release.version, current):
        return None
    asset = choose_asset(release.assets, platform or sys.platform, host_platform.machine())
    if asset is None:
        return None
    return UpdateOffer(release=release, asset=asset, token=token)


def download_asset(offer: UpdateOffer, destination: Path, on_progress) -> None:
    headers = {"Accept": "application/octet-stream", "User-Agent": "WarrenIA"}
    if offer.token:
        headers["Authorization"] = f"Bearer {offer.token}"
    with requests.get(offer.asset.url, headers=headers, stream=True, timeout=120) as response:
        response.raise_for_status()
        total = int(response.headers.get("Content-Length") or offer.asset.size or 0)
        written = 0
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                handle.write(chunk)
                written += len(chunk)
                on_progress(written, total)


def apply_update(downloaded: Path) -> None:
    if sys.platform == "win32":
        _apply_windows(downloaded)
        return
    _apply_appimage(downloaded)


def windows_update_script(installer: Path, program: Path) -> tuple[Path, str]:
    """Script que instala y vuelve a abrir la aplicación.

    No se puede meter `start ""` en el argumento de `cmd /c`: Python escapa las
    comillas y Windows intenta abrir el archivo `\\`.

    El instalador no puede sustituir `_polars_runtime.pyd` mientras WarrenIA
    sigue en marcha: Windows deja ese módulo nativo bloqueado. Hay que esperar
    a que el proceso termine, y cerrarlo si no sale solo.
    """
    script = installer.with_suffix(".cmd")
    text = "\r\n".join(
        (
            "@echo off",
            "setlocal",
            "set /a tries=0",
            ":wait_app",
            'tasklist /NH /FI "IMAGENAME eq WarrenIA.exe" | find /I "WarrenIA.exe" >nul',
            "if errorlevel 1 goto app_closed",
            "set /a tries+=1",
            "if %tries% geq 20 goto force_close",
            "timeout /t 1 /nobreak >nul",
            "goto wait_app",
            ":force_close",
            "taskkill /F /IM WarrenIA.exe >nul 2>&1",
            ":app_closed",
            "timeout /t 2 /nobreak >nul",
            f'"{installer}" /VERYSILENT /NORESTART /CLOSEAPPLICATIONS',
            f'start "" "{program}"',
        )
    )
    return script, text + "\r\n"


def _apply_windows(installer: Path) -> None:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    program = Path(local) / "Programs" / "WarrenIA" / "WarrenIA.exe"
    script, text = windows_update_script(installer, program)
    script.write_text(text, encoding="mbcs")
    subprocess.Popen(
        ["cmd", "/c", str(script)],
        close_fds=True,
        creationflags=0x00000008 | 0x00000200,
    )


def _apply_appimage(downloaded: Path) -> None:
    current = os.environ.get("APPIMAGE", "").strip()
    if not current:
        raise RuntimeError("La actualización de Linux sustituye el AppImage en ejecución.")
    target = Path(current)
    os.chmod(downloaded, 0o755)
    backup = target.with_name(target.name + ".bak")
    if backup.exists():
        backup.unlink()
    target.rename(backup)
    try:
        downloaded.rename(target)
    except OSError:
        backup.rename(target)
        raise
    os.chmod(target, 0o755)
    os.execv(str(target), [str(target)])


def _gh_token() -> str | None:
    if shutil.which("gh") is None:
        return None
    try:
        result = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None
