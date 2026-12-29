"""Typed errors. ValidationError subclasses ValueError so existing callers
catching the builtin keep working."""


class EvalError(Exception):
    code = "eval_error"


class ValidationError(EvalError, ValueError):
    code = "validation_error"


class DatasetError(ValidationError):
    code = "dataset_error"


class NotFoundError(EvalError, KeyError):
    code = "not_found"


class ConfigError(EvalError, ValueError):
    code = "config_error"
