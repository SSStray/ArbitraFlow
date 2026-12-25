import re
from abc import ABC, abstractmethod
from hashlib import sha256
from os import replace
from pathlib import Path
from tempfile import NamedTemporaryFile


class ObjectStore(ABC):
    def put(self, bucket, data):
        if bucket not in ("raw-evidence", "redacted-evidence"):
            raise ValueError("invalid bucket")
        key = sha256(data).hexdigest()
        self._save(bucket, key, data)
        return bucket + "/" + key

    def get(self, path):
        if not re.fullmatch(r"(raw|redacted)-evidence/[0-9a-f]{64}", path):
            raise ValueError("invalid object address")
        bucket, key = path.split("/")
        data = self._read(bucket, key)
        if sha256(data).hexdigest() != key:
            raise OSError("corrupt object")
        return data

    @abstractmethod
    def _save(self, bucket, key, data): ...

    @abstractmethod
    def _read(self, bucket, key): ...


class LocalBucketStore(ObjectStore):
    def __init__(self, root):
        self.root = Path(root)

    def _save(self, bucket, key, data):
        folder = self.root / bucket
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=folder, delete=False) as temp:
            temp.write(data)
        replace(temp.name, folder / key)

    def _read(self, bucket, key):
        return (self.root / bucket / key).read_bytes()


class S3MinioStore(ObjectStore):
    def __init__(self, endpoint, access_key=None, secret_key=None, region="us-east-1"):
        import boto3
        from botocore.config import Config
        from pydantic import SecretStr

        def value(key):
            return key.get_secret_value() if isinstance(key, SecretStr) else key

        if bool(access_key) != bool(secret_key):
            raise ValueError("Both S3 credentials must be provided together")
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=value(access_key),
            aws_secret_access_key=value(secret_key),
            region_name=region,
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
        )

    def _save(self, bucket, key, data):
        self.client.put_object(Bucket=bucket, Key=key, Body=data)

    def _read(self, bucket, key):
        return self.client.get_object(Bucket=bucket, Key=key)["Body"].read()
