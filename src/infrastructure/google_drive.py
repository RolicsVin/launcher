"""Google Drive transport and streamed file downloads, including Git LFS."""
import hashlib
import os
import re
import requests
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


def drive_direct_url(share_url: str) -> str:
    """Преобразует поддерживаемые ссылки на файлы в прямые URL."""
    if not isinstance(share_url, str) or not share_url.strip():
        raise ValueError("Ссылка на файл не задана")
    match = (re.search(r"/d/([A-Za-z0-9_-]+)", share_url)
             or re.search(r"[?&]id=([A-Za-z0-9_-]+)", share_url))
    if match and ("drive.google.com" in share_url or "docs.google.com" in share_url):
        return ("https://drive.usercontent.google.com/download"
                f"?id={match.group(1)}&export=download&confirm=t")

    parsed = urlparse(share_url)
    # GitHub blob pages return raw file content after this conversion.
    if parsed.netloc.lower() == "github.com" and "/blob/" in parsed.path:
        return urlunparse(parsed._replace(
            netloc="raw.githubusercontent.com",
            path=parsed.path.replace("/blob/", "/", 1),
        ))

    # Dropbox share pages can be requested as direct downloads.
    if parsed.netloc.lower().endswith("dropbox.com"):
        query = parse_qs(parsed.query)
        query["dl"] = ["1"]
        return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))

    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return share_url
    raise ValueError(f"Неподдерживаемая ссылка на файл: {share_url}")


def _check_not_html(response: requests.Response):
    if "text/html" in response.headers.get("Content-Type", "").lower():
        raise RuntimeError(
            "Сервер вернул HTML вместо файла: проверьте прямую ссылку "
            "и доступ «Все, у кого есть ссылка»"
        )


def _github_lfs_batch_url(raw_url: str) -> str:
    """Build the Git LFS batch endpoint for a raw.githubusercontent.com URL."""
    parsed = urlparse(raw_url)
    if parsed.netloc.lower() != "raw.githubusercontent.com":
        raise RuntimeError(
            "Обнаружен Git LFS pointer, но ссылка не ведёт на raw.githubusercontent.com"
        )
    parts = parsed.path.strip("/").split("/")
    if len(parts) < 4 or not all(parts[:3]):
        raise RuntimeError("Не удалось определить репозиторий GitHub для Git LFS")
    owner, repository = parts[0], parts[1]
    return f"https://github.com/{owner}/{repository}.git/info/lfs/objects/batch"


def _parse_lfs_pointer(data: bytes):
    try:
        lines = data.decode("ascii").strip().splitlines()
    except UnicodeDecodeError:
        return None
    if len(lines) != 3 or lines[0] != "version https://git-lfs.github.com/spec/v1":
        return None
    if not lines[1].startswith("oid sha256:") or not lines[2].startswith("size "):
        return None
    oid = lines[1][len("oid sha256:"):]
    size_text = lines[2][len("size "):]
    if len(oid) != 64 or any(char not in "0123456789abcdef" for char in oid):
        return None
    if not size_text.isdigit():
        return None
    return oid, int(size_text)


def _stream_response(response, output, total, on_progress=None,
                     should_stop=None, expected_sha256=None):
    done = 0
    if on_progress:
        on_progress(0.0)
    digest = hashlib.sha256() if expected_sha256 else None
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        if should_stop and should_stop():
            return False
        if not chunk:
            continue
        output.write(chunk)
        done += len(chunk)
        if digest:
            digest.update(chunk)
        if on_progress and total:
            on_progress(min(done / total, 1.0))

    if total and done != total:
        raise RuntimeError(
            f"Файл скачан не полностью: получено {done} из {total} байт"
        )
    if expected_sha256 and digest.hexdigest() != expected_sha256:
        raise RuntimeError("Контрольная сумма Git LFS-файла не совпадает")
    if on_progress:
        on_progress(1.0)
    return True


def _download_lfs_object(raw_url: str, oid: str, size: int, tmp: str,
                         on_progress=None, should_stop=None):
    batch_url = _github_lfs_batch_url(raw_url)
    payload = {
        "operation": "download",
        "transfers": ["basic"],
        "objects": [{"oid": oid, "size": size}],
    }
    try:
        batch_response = requests.post(
            batch_url,
            json=payload,
            headers={
                "Accept": "application/vnd.git-lfs+json",
                "Content-Type": "application/vnd.git-lfs+json",
            },
            timeout=30,
        )
        batch_response.raise_for_status()
        batch_data = batch_response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Не удалось запросить Git LFS: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError("Git LFS вернул некорректный ответ") from exc

    objects = batch_data.get("objects") or []
    if not objects:
        raise RuntimeError("Git LFS не вернул объект для скачивания")
    item = objects[0]
    if item.get("error"):
        error = item["error"]
        message = error.get("message") or str(error)
        raise RuntimeError(f"Git LFS: {message}")
    action = (item.get("actions") or {}).get("download")
    if not action or not action.get("href"):
        raise RuntimeError(
            "Git LFS не предоставил ссылку на файл. "
            "Возможно, репозиторий требует авторизацию."
        )

    if should_stop and should_stop():
        return False

    try:
        with requests.get(
            action["href"],
            headers=action.get("header") or {},
            stream=True,
            timeout=(30, 120),
        ) as response:
            response.raise_for_status()
            _check_not_html(response)
            with open(tmp, "wb") as output:
                return _stream_response(
                    response, output, size, on_progress, should_stop, oid
                )
    except requests.RequestException as exc:
        raise RuntimeError(f"Не удалось скачать объект Git LFS: {exc}") from exc


def download_file(share_url: str, dest: str, on_progress=None,
                  should_stop=None):
    """Скачивает файл потоково; Git LFS pointers автоматически разрешаются."""
    tmp = dest + ".part"
    raw_url = drive_direct_url(share_url)
    if on_progress:
        on_progress(0.0)
    try:
        with requests.get(raw_url, stream=True, timeout=(30, 120)) as response:
            response.raise_for_status()
            _check_not_html(response)
            iterator = response.iter_content(chunk_size=65536)
            first_chunk = next(iterator, b"")
            pointer = _parse_lfs_pointer(first_chunk) if first_chunk else None

            if pointer:
                # LFS pointer files are tiny text descriptors, not the actual archive.
                oid, size = pointer
                response.close()
                completed = _download_lfs_object(
                    raw_url, oid, size, tmp, on_progress, should_stop
                )
                if not completed:
                    return
            else:
                total = int(response.headers.get("Content-Length", 0))
                with open(tmp, "wb") as output:
                    if first_chunk:
                        output.write(first_chunk)
                        done = len(first_chunk)
                        if on_progress and total:
                            on_progress(min(done / total, 1.0))
                    else:
                        done = 0

                    for chunk in iterator:
                        if should_stop and should_stop():
                            return
                        if not chunk:
                            continue
                        output.write(chunk)
                        done += len(chunk)
                        if on_progress and total:
                            on_progress(min(done / total, 1.0))

                if total and done != total:
                    raise RuntimeError(
                        f"Файл скачан не полностью: получено {done} из {total} байт"
                    )
                if on_progress:
                    on_progress(1.0)

        if should_stop and should_stop():
            return
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
