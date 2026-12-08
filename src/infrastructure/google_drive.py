"""Google Drive transport and streamed file downloads."""
import os, re, requests
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
def drive_direct_url(share_url: str) -> str:
    """Преобразует поддерживаемые ссылки на файлы в прямые URL."""
    if not isinstance(share_url, str) or not share_url.strip():
        raise ValueError("Ссылка на файл не задана")
    match = (re.search(r"/d/([\\w-]+)", share_url)
             or re.search(r"[?&]id=([\\w-]+)", share_url))
    if match and ("drive.google.com" in share_url or "docs.google.com" in share_url):
        return ("https://drive.usercontent.google.com/download"
                f"?id={match.group(1)}&export=download&confirm=t")

    parsed = urlparse(share_url)
    # GitHub blob pages return HTML; raw URLs return the file content.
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
    if "text/html" in response.headers.get("Content-Type", ""):
        raise RuntimeError("Google Drive вернул HTML: проверьте, что у файла "
                           "открыт доступ «Все, у кого есть ссылка»")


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
