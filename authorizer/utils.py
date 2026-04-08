from hashlib import md5


def md5hash(value: str) -> str:
    return md5(value.encode("utf-8")).hexdigest()
