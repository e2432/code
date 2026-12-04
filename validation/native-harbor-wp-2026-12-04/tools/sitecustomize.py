"""Allow PyYAML to parse Compose override tags (!reset / !override).

Harbor 0.25.0 scans --extra-docker-compose files with yaml.safe_load() to
decide which services go behind its egress-control sidecar. Docker Compose
supports !reset/!override in override files, but plain PyYAML rejects them,
which breaks the documented AFE shared-sidecar fallback. This shim registers
permissive constructors so the scan succeeds; Docker Compose still applies the
real merge semantics (including !reset) when it consumes the file.
"""
try:
    import yaml
except Exception:  # pragma: no cover - keep startup resilient
    pass
else:
    def _compose_tag(loader, node):
        if isinstance(node, yaml.SequenceNode):
            return loader.construct_sequence(node, deep=True)
        if isinstance(node, yaml.MappingNode):
            return loader.construct_mapping(node, deep=True)
        return loader.construct_scalar(node)

    for _loader in (getattr(yaml, "SafeLoader", None), getattr(yaml, "Loader", None)):
        if _loader is not None:
            for _tag in ("!reset", "!override"):
                _loader.add_constructor(_tag, _compose_tag)
