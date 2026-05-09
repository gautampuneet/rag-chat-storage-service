def skip_soft_deleted(model_cls: type, *, include_deleted: bool = False) -> tuple:
    """``(is_deleted.is_(False),)`` for soft-delete models, else ``()``."""
    if include_deleted or not hasattr(model_cls, "is_deleted"):
        return ()
    return (model_cls.is_deleted.is_(False),)
