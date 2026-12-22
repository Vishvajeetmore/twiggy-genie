"""Download and extract the official archive to data/."""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
target = Path(__file__).resolve().parents[1] / "data"
target.mkdir(exist_ok=True)
archive = urllib.request.urlopen(URL, timeout=30).read()
with zipfile.ZipFile(io.BytesIO(archive)) as zf:
    for member in zf.infolist():
        path = (target / member.filename).resolve()
        if not path.is_relative_to(target.resolve()):
            raise ValueError("Unsafe zip path")
    zf.extractall(target)
print("Extracted official dataset into data/")
