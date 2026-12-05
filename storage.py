"""Uses Azure Storage when AZURE_STORAGE_CONNECTION_STRING is set, otherwise a local folder."""
import json
import os
from pathlib import Path

CONN = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")


class AzureStorage:
    def __init__(self, conn):
        from azure.core.exceptions import ResourceExistsError
        from azure.data.tables import TableServiceClient
        from azure.storage.blob import BlobServiceClient

        self.container = BlobServiceClient.from_connection_string(conn).get_container_client("assignments")
        try:
            self.container.create_container()
        except ResourceExistsError:
            pass
        self.table = TableServiceClient.from_connection_string(conn).create_table_if_not_exists("submissions")

    def save_file(self, name, data):
        self.container.upload_blob(name, data)

    def read_file(self, name):
        return self.container.download_blob(name).readall()

    def add(self, row):
        self.table.create_entity({"PartitionKey": "sub", "RowKey": row["id"], **row})

    def list(self):
        return [dict(e) for e in self.table.query_entities("PartitionKey eq 'sub'")]

    def get(self, sid):
        return next((r for r in self.list() if r["id"] == sid), None)

    def set_marks(self, sid, marks):
        self.table.update_entity({"PartitionKey": "sub", "RowKey": sid, "marks": marks})


class LocalStorage:
    """Only for testing on your own computer."""

    def __init__(self, root="local_data"):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True)
        self.db = self.root / "db.json"

    def _write(self, rows):
        self.db.write_text(json.dumps(rows))

    def save_file(self, name, data):
        (self.root / name).write_bytes(data)

    def read_file(self, name):
        return (self.root / name).read_bytes()

    def add(self, row):
        self._write(self.list() + [row])

    def list(self):
        return json.loads(self.db.read_text()) if self.db.exists() else []

    def get(self, sid):
        return next((r for r in self.list() if r["id"] == sid), None)

    def set_marks(self, sid, marks):
        self._write([{**r, "marks": marks} if r["id"] == sid else r for r in self.list()])


def get_storage():
    return AzureStorage(CONN) if CONN else LocalStorage()
