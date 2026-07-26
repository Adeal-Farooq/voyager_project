import os, pickle
from typing import Any

CACHE_DIR = None


def set_cache_dir(path: str):
    global CACHE_DIR
    CACHE_DIR = path
    os.makedirs(path, exist_ok=True)


class GTFSBinaryCache:
    def __init__(self, cache_dir: str = None):
        self.cache_dir = cache_dir or CACHE_DIR or os.path.join(
            os.path.dirname(__file__), "..", "..", "data_cache"
        )

    def cache_path(self, key: str) -> str:
        return os.path.join(self.cache_dir, f"gtfs_v2_{key}.pkl")

    def zip_mtime(self, zip_path: str) -> float:
        return os.path.getmtime(zip_path)

    def is_valid(self, key: str, zip_path: str) -> bool:
        cpath = self.cache_path(key)
        if not os.path.exists(cpath):
            return False
        try:
            with open(cpath, "rb") as f:
                meta = pickle.load(f)
            return meta.get("zip_mtime") == self.zip_mtime(zip_path)
        except Exception:
            return False

    def save(self, key: str, data: Any, zip_path: str):
        cpath = self.cache_path(key)
        meta = {
            "zip_mtime": self.zip_mtime(zip_path),
            "key": key,
            "version": 2,
        }
        try:
            with open(cpath, "wb") as f:
                pickle.dump({"meta": meta, "data": data}, f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception as e:
            pass

    def load(self, key: str) -> Any:
        cpath = self.cache_path(key)
        if not os.path.exists(cpath):
            return None
        try:
            with open(cpath, "rb") as f:
                payload = pickle.load(f)
            return payload.get("data")
        except Exception:
            return None

    def clear(self, key: str = None):
        if key:
            cpath = self.cache_path(key)
            if os.path.exists(cpath):
                os.remove(cpath)
        else:
            import glob
            pattern = os.path.join(self.cache_dir, "gtfs_v2_*.pkl")
            for f in glob.glob(pattern):
                try:
                    os.remove(f)
                except Exception:
                    pass
