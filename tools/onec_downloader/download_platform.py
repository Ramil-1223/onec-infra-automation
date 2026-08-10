#!/usr/bin/env python3

import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import requests


BASE_URL = "https://releases.1c.ru"
LOGIN_URL = "https://login.1c.ru"
PACKAGE = "server64"


def die(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--version",
        required=True,
    )

    parser.add_argument(
        "--output",
        required=True,
    )

    return parser.parse_args()


def validate_version(version: str) -> None:
    if not re.fullmatch(r"8\.3\.\d+\.\d+", version):
        die(
            f"Invalid platform version: {version}. "
            "Expected format: 8.3.X.Y"
        )


def get_credentials() -> tuple[str, str]:
    username = os.environ.get("ONEC_USERNAME")
    password = os.environ.get("ONEC_PASSWORD")

    if not username:
        die("ONEC_USERNAME environment variable is not set")

    if not password:
        die("ONEC_PASSWORD environment variable is not set")

    return username, password


def authenticate(
    session: requests.Session,
    username: str,
    password: str,
) -> None:

    response = session.get(
        BASE_URL,
        timeout=30,
    )
    response.raise_for_status()

    action_match = re.search(
        r'<form method="post" id="loginForm" action="([^"]+)"',
        response.text,
    )

    execution_match = re.search(
        r'<input type="hidden" name="execution" value="([^"]+)"',
        response.text,
    )

    if not action_match:
        die("Unable to find login form")

    if not execution_match:
        die("Unable to find authentication token")

    action = action_match.group(1)
    execution = execution_match.group(1)

    login_url = urljoin(LOGIN_URL, action)

    response = session.post(
        login_url,
        data={
            "inviteCode": "",
            "execution": execution,
            "_eventId": "submit",
            "username": username,
            "password": password,
        },
        allow_redirects=True,
        timeout=30,
    )

    response.raise_for_status()

    if not any(
        cookie.name == "TGC"
        for cookie in session.cookies
    ):
        die("Authentication failed")


def get_download_url(
    session: requests.Session,
    version: str,
) -> str:

    version_path = version.replace(".", "_")

    package_path = (
        f"Platform\\{version_path}\\"
        f"{PACKAGE}_{version_path}.zip"
    )

    response = session.get(
        f"{BASE_URL}/version_file",
        params={
            "nick": "Platform83",
            "ver": version,
            "path": package_path,
        },
        timeout=30,
    )

    response.raise_for_status()

    match = re.search(
        r'<a href="([^"]+)">Скачать дистрибутив',
        response.text,
    )

    if not match:
        die(
            f"Distribution for version {version} "
            "was not found"
        )

    return urljoin(BASE_URL, match.group(1))


def download(
    session: requests.Session,
    url: str,
    destination: Path,
) -> None:

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    try:
        with session.get(
            url,
            stream=True,
            timeout=60,
        ) as response:

            response.raise_for_status()

            with destination.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):
                    if chunk:
                        file.write(chunk)

    except requests.RequestException as exc:

        if destination.exists():
            destination.unlink()

        die(f"Download failed: {exc}")

    except Exception:

        if destination.exists():
            destination.unlink()

        raise


def main() -> None:

    args = parse_args()

    version = args.version
    output_dir = Path(args.output).resolve()

    validate_version(version)

    username, password = get_credentials()

    archive = (
        output_dir
        / f"server64_{version}.zip"
    )

    # Дополнительная защита от повторного скачивания.
    if archive.exists():
        print(
            f"Archive already exists: {archive}"
        )
        return

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": "onec-infra-automation"
        }
    )

    authenticate(
        session,
        username,
        password,
    )

    download_url = get_download_url(
        session,
        version,
    )

    download(
        session,
        download_url,
        archive,
    )

    print(
        f"Successfully downloaded {version}: "
        f"{archive}"
    )


if __name__ == "__main__":
    main()
