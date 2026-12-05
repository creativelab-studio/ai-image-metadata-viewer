import os
from dataclasses import dataclass, field


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _as_list(value):
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return [_as_text(item) for item in value if _as_text(item)]
    text = _as_text(value)
    return [text] if text else []


def clean_lora_name(value):
    text = _as_text(value)
    if not text:
        return ""
    return text.split("|", 1)[0].strip()


@dataclass
class MetadataSearchRecord:
    path: str
    filename: str
    has_metadata: bool = False
    positive: str = ""
    negative: str = ""
    models: list[str] = field(default_factory=list)
    loras: list[str] = field(default_factory=list)
    search_text: str = ""


class MetadataSearchIndex:
    def __init__(self):
        self.records = {}

    def reset(self, paths):
        self.records = {}
        for path in paths:
            normalized = os.path.normpath(path)
            self.records[normalized] = self._record_from_metadata(normalized, None)

    def remove_paths(self, paths):
        for path in paths:
            self.records.pop(os.path.normpath(path), None)

    def update_from_metadata(self, path, metadata):
        normalized = os.path.normpath(path)
        self.records[normalized] = self._record_from_metadata(normalized, metadata)

    def has_full_record(self, path):
        record = self.records.get(os.path.normpath(path))
        return bool(record and getattr(record, "_indexed", False))

    def _record_from_metadata(self, path, metadata):
        filename = os.path.basename(path)
        if not metadata:
            record = MetadataSearchRecord(path=path, filename=filename)
            record.search_text = filename.lower()
            record._indexed = False
            return record

        positive = _as_text(metadata.get("positive"))
        negative = _as_text(metadata.get("negative"))
        models = _as_list(metadata.get("models"))
        loras = [clean_lora_name(item) for item in _as_list(metadata.get("loras"))]
        loras = [item for item in loras if item]
        has_metadata = bool(positive or negative or models or loras or metadata.get("parameters"))
        parts = [filename, positive]
        parts.extend(models)
        parts.extend(loras)
        parts.extend(_as_list(metadata.get("exif_camera")))
        record = MetadataSearchRecord(
            path=path,
            filename=filename,
            has_metadata=has_metadata,
            positive=positive,
            negative=negative,
            models=models,
            loras=loras,
            search_text=" ".join(part for part in parts if part).lower(),
        )
        record._indexed = True
        return record

    def _record_for_path(self, path):
        normalized = os.path.normpath(path)
        record = self.records.get(normalized)
        if record is None:
            record = self._record_from_metadata(normalized, None)
            self.records[normalized] = record
        return normalized, record

    def _matches(self, record, query="", model="", lora="", metadata_status="all"):
        query = _as_text(query).lower()
        model = _as_text(model)
        lora = _as_text(lora)
        metadata_status = metadata_status or "all"
        if query and query not in record.search_text:
            return False
        if model and model not in record.models:
            return False
        if lora and lora not in record.loras:
            return False
        if metadata_status == "with" and not record.has_metadata:
            return False
        if metadata_status == "without" and record.has_metadata:
            return False
        return True

    def filter(self, paths, query="", model="", lora="", metadata_status="all"):
        results = []
        for path in paths:
            normalized, record = self._record_for_path(path)
            if self._matches(record, query, model, lora, metadata_status):
                results.append(normalized)
        return results

    def available_models(self, paths=None, query="", lora="", metadata_status="all"):
        values = set()
        source = paths if paths is not None else self.records.keys()
        for path in source:
            _, record = self._record_for_path(path)
            if not self._matches(record, query=query, lora=lora, metadata_status=metadata_status):
                continue
            values.update(item for item in record.models if item)
        return sorted(values, key=str.lower)

    def available_loras(self, paths=None, query="", model="", metadata_status="all"):
        values = set()
        source = paths if paths is not None else self.records.keys()
        for path in source:
            _, record = self._record_for_path(path)
            if not self._matches(record, query=query, model=model, metadata_status=metadata_status):
                continue
            values.update(item for item in record.loras if item)
        return sorted(values, key=str.lower)
