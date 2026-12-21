"""Selección de la release y del instalador según el sistema."""

import subprocess
from pathlib import Path

from warrenia.updating import (
    RemoteAsset,
    choose_asset,
    is_newer,
    parse_version,
    release_from_payload,
    resolve_token,
    windows_update_script,
)


def test_versions_compare_without_the_v_prefix() -> None:
    assert parse_version("v0.2.0") == (0, 2, 0)
    assert is_newer("0.2.0", "0.1.0")
    assert not is_newer("0.2.0", "0.2.0")
    assert not is_newer("0.1.9", "0.2.0")


def test_each_platform_gets_its_own_installer() -> None:
    windows = RemoteAsset("WarrenIA-Setup-0.2.0-windows-x64.exe", "https://example.test/exe", 10)
    windows_arm = RemoteAsset("WarrenIA-Setup-0.2.0-windows-arm64.exe", "https://example.test/arm", 11)
    linux = RemoteAsset("WarrenIA-0.2.0-x86_64.AppImage", "https://example.test/app", 20)
    linux_arm = RemoteAsset("WarrenIA-0.2.0-aarch64.AppImage", "https://example.test/arm-app", 21)
    deb = RemoteAsset("warrenia_0.2.0_amd64.deb", "https://example.test/deb", 30)
    assets = (windows, windows_arm, linux, linux_arm, deb)
    assert choose_asset(assets, "win32", "AMD64") is windows
    assert choose_asset(assets, "win32", "ARM64") is windows_arm
    assert choose_asset(assets, "linux", "x86_64") is linux
    assert choose_asset(assets, "linux", "aarch64") is linux_arm


def test_release_payload_keeps_the_private_asset_url() -> None:
    release = release_from_payload(
        {
            "tag_name": "v0.2.0",
            "assets": [
                {
                    "name": "WarrenIA-0.2.0-x86_64.AppImage",
                    "url": "https://api.github.com/repos/tutanra/WarrenIA/releases/assets/1",
                    "browser_download_url": "https://github.com/download",
                    "size": 42,
                }
            ],
        }
    )
    assert release.version == "0.2.0"
    assert release.assets[0].url.endswith("/assets/1")
    assert release.assets[0].size == 42


def test_windows_update_script_keeps_the_installer_path_intact() -> None:
    installer = Path(r"C:\Users\javi\AppData\Local\Temp\WarrenIA-Setup-0.5.2-windows-x64.exe")
    program = Path(r"C:\Users\javi\AppData\Local\Programs\WarrenIA\WarrenIA.exe")
    script, text = windows_update_script(installer, program)
    rendered = subprocess.list2cmdline(["cmd", "/c", str(script)])
    assert '\\"' not in rendered
    assert 'tasklist /NH /FI "IMAGENAME eq WarrenIA.exe"' in text
    assert "taskkill /F /IM WarrenIA.exe" in text
    assert f'"{installer}" /VERYSILENT /NORESTART /CLOSEAPPLICATIONS' in text
    assert f'start "" "{program}"' in text
    assert text.index("tasklist") < text.index(str(installer))
    assert text.index(str(installer)) < text.index(f'start "" "{program}"')


def test_token_prefers_the_environment_over_the_file() -> None:
    assert resolve_token("env-token", "file-token", "gh-token") == "env-token"
    assert resolve_token("  ", "file-token", None) == "file-token"
    assert resolve_token("", None, "") is None
