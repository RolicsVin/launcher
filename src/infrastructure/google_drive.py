"""Google Drive transport and streamed file downloads."""
import os, re, requests
def drive_direct_url(share_url: str) -> str:
    """Превращает ссылку .../file/d/<ID>/view в прямую ссылку на скачивание."""
    match = (re.search(r"/d/([\w-]+)", share_url)
             or re.search(r"[?&]id=([\w-]+)", share_url))
    if not match:
        raise ValueError(f"Не удалось найти ID файла в ссылке: {share_url}")
    return ("https://drive.usercontent.google.com/download"
            f"?id={match.group(1)}&export=download&confirm=t")


def _check_not_html(response: requests.Response):
    if "text/html" in response.headers.get("Content-Type", ""):
        raise RuntimeError("Google Drive вернул HTML: проверьте, что у файла "
                           "открыт доступ «Все, у кого есть ссылка»")


def fetch_remote_version() -> str:
    """Загружает версию игры с Google Drive."""
    response = requests.get(drive_direct_url(VERSION_URL), timeout=15)
    response.raise_for_status()
    _check_not_html(response)
    return response.text.strip()


def download_file(share_url: str, dest: str, on_progress=None,
                  should_stop=None):
    """Скачивает файл с Google Drive. Временный .part всегда удаляется."""
    tmp = dest + ".part"
    try:
        with requests.get(drive_direct_url(share_url), stream=True,
                          timeout=30) as response:
            response.raise_for_status()
            _check_not_html(response)

            total = int(response.headers.get("Content-Length", 0))
            done = 0
            with open(tmp, "wb") as f:
                for chunk in response.iter_content(chunk_size=65536):
                    if should_stop and should_stop():
                        return
                    f.write(chunk)
                    done += len(chunk)
                    if on_progress and total:
                        on_progress(done / total)

        if total and done != total:
            raise RuntimeError("Файл скачан не полностью")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
