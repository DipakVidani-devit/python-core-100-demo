"""Read and write one JSON file safely.

The file looks like {"next_id": 3, "items": [...]}.
Writing goes to a temp file first, then os.replace() swaps it in. If the program
crashes mid-write, the old file is still intact (replace is atomic).
The calling repository holds a threading.Lock around read-modify-write.
shortcut: whole file is read/written on every call and only one process may use it,
upgrade to PostgreSQL when data grows or you run several server processes.
"""
import json
import os


class JsonFile:
    def __init__(self, path):
        self.path = path

    def read(self):
        if not os.path.exists(self.path):
            return {"next_id": 1, "items": []}
        with open(self.path, encoding="utf-8") as json_file:
            return json.load(json_file)

    def write(self, data):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        temp_path = self.path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as json_file:
            json.dump(data, json_file, indent=2)
        os.replace(temp_path, self.path)
