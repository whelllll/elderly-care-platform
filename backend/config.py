"""Candidate HTTP policy. No database URL is loaded in the A1 bootstrap.

本模块只读取与 HTTP 行为有关的配置，刻意不读以下环境变量：

* ``ELDERCARE_DATABASE_URL`` —— 连接串属凭据，不进入可打印/可断言的配置对象。
* ``ELDERCARE_PROFILE`` —— 该变量由 ``persistence_python.db`` 用于 B3 凭据审计，
  与这里的 API 运行档位是两件事，混用会静默改变行为。
"""
import os
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# 环境变量只允许启用已定义的模块名，避免拼写错误被当成"模块未提供"而绕到别处。
# 显式构造 Settings 时不施加该白名单，以免测试替身（如 "probe"）被误拒。
MODULE_NAMES = ("common", "m1", "m2", "m3", "m4", "m5")

# SessionStore 构造函数自身强制 0<ttl<=1800 且 0<max_lifetime<=28800，这里提前拦住，
# 避免配置错误在装配阶段才以 ValueError 形式出现。
MAX_IDLE_SECONDS = 1800
MAX_LIFETIME_SECONDS = 28800

# CORS 默认值：只放行本项目前端实际使用的三个方法与两个头。
# 不提供 "*" 默认，也不在配置里允许 "*"——通配会把来源限制整个作废。
DEFAULT_CORS_METHODS = ("GET", "POST", "PATCH", "OPTIONS")
DEFAULT_CORS_HEADERS = ("Authorization", "Content-Type")
ALLOWED_CORS_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})


def _split_env(name: str) -> tuple[str, ...]:
    raw = os.environ.get(name)
    if raw is None:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    if not raw.strip().isdigit():
        raise ValueError(f"{name} 必须是非负整数。")
    return int(raw.strip())


class ResponseCodes(BaseModel):
    """对外业务码。与 HTTP 状态码分离：状态码表达协议语义，业务码表达可判断的原因。

    字段名是内部键（``error()`` 用它做 getattr），值才是对客户端的字符串码。
    业务码只在这里定义一处，路由与异常处理都不得硬编码字符串。
    """

    model_config = ConfigDict(frozen=True)
    success: str = "SUCCESS"
    authentication: str = "AUTHENTICATION_REQUIRED"
    access_denied: str = "ACCESS_DENIED"
    validation: str = "VALIDATION_ERROR"
    not_found: str = "NOT_FOUND"
    conflict: str = "CONFLICT"
    dependency_unavailable: str = "DEPENDENCY_UNAVAILABLE"
    # 500 兜底码：6 个业务码里没有"服务端自身出错"这一档，见 README「错误码」一节。
    internal: str = "INTERNAL_ERROR"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    # bootstrap：不读数据库、不装配任何资源（默认）
    # test     ：只允许注入替身资源，供无数据库测试使用
    # server   ：装配真实 Database + SessionStore，需要显式启用（P0.5b）
    profile: Literal["bootstrap", "test", "server"] = "bootstrap"
    api_prefix: str = "/api"
    enabled_modules: tuple[str, ...] = ()
    # server profile 下由 runtime_factory 读取，用于 LoginService(organization_names=...)。
    # 该值决定 Principal.audit_org（审核单位留痕），必须是服务端配置，不接受客户端提交。
    organization_names_file: str | None = None
    cors_origins: tuple[str, ...] = ()
    # 显式列出的方法与请求头。不使用 "*"：允许列表一旦放宽到通配，
    # 任何站点都能带着浏览器自动附带的凭据发起跨源请求。
    cors_allow_methods: tuple[str, ...] = DEFAULT_CORS_METHODS
    cors_allow_headers: tuple[str, ...] = DEFAULT_CORS_HEADERS
    session_idle_seconds: int = Field(default=MAX_IDLE_SECONDS, strict=True)
    session_max_seconds: int = Field(default=MAX_LIFETIME_SECONDS, strict=True)
    codes: ResponseCodes = ResponseCodes()

    @field_validator("api_prefix")
    @classmethod
    def valid_prefix(cls, value):
        if not value.startswith("/") or value.endswith("/") or any(c in value for c in "?# "):
            raise ValueError("API prefix must be an absolute path without trailing slash")
        return value

    @field_validator("enabled_modules")
    @classmethod
    def unique_modules(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate module registration")
        return value

    @field_validator("cors_origins")
    @classmethod
    def unique_origins(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate CORS origin")
        return value

    @field_validator("cors_origins")
    @classmethod
    def valid_origins(cls, value):
        for origin in value:
            parsed = urlsplit(origin)
            if ("*" in origin or parsed.scheme not in {"http", "https"} or not parsed.hostname
                    or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
                    or parsed.username or parsed.password):
                raise ValueError("CORS origin must be scheme://host[:port] without path, query or wildcard")
        return value

    @field_validator("session_idle_seconds")
    @classmethod
    def idle_bounds(cls, value):
        if isinstance(value, bool) or not 0 < value <= MAX_IDLE_SECONDS:
            raise ValueError(f"会话空闲期限必须在 1..{MAX_IDLE_SECONDS} 秒内。")
        return value

    @field_validator("session_max_seconds")
    @classmethod
    def lifetime_bounds(cls, value):
        if isinstance(value, bool) or not 0 < value <= MAX_LIFETIME_SECONDS:
            raise ValueError(f"会话最长有效期必须在 1..{MAX_LIFETIME_SECONDS} 秒内。")
        return value

    @field_validator("cors_allow_methods")
    @classmethod
    def valid_cors_methods(cls, value):
        if not value:
            raise ValueError("CORS 允许方法不能为空。")
        for method in value:
            if method == "*" or method not in ALLOWED_CORS_METHODS:
                raise ValueError(f"不支持的 CORS 方法：{method}；不允许通配。")
        if len(set(value)) != len(value):
            raise ValueError("Duplicate CORS method")
        return value

    @field_validator("cors_allow_headers")
    @classmethod
    def valid_cors_headers(cls, value):
        if not value:
            raise ValueError("CORS 允许请求头不能为空。")
        for header in value:
            # 头名用 token 字符集校验，并拒绝通配。
            forbidden = (" ", "\\", ",", ";", "*", "\t", "\r", "\n")
            if header == "*" or not header or any(char in header for char in forbidden):
                raise ValueError(f"非法的 CORS 请求头：{header}；不允许通配。")
        if len(set(header.lower() for header in value)) != len(value):
            raise ValueError("Duplicate CORS header")
        return value

    @model_validator(mode="after")
    def lifetime_not_shorter_than_idle(self):
        if self.session_max_seconds < self.session_idle_seconds:
            raise ValueError("会话最长有效期不得短于空闲期限。")
        return self

    @field_validator("organization_names_file")
    @classmethod
    def existing_optional_path(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("organization_names_file 必须是非空路径或 null。")
        return value

    @classmethod
    def from_env(cls):
        modules = _split_env("ELDERCARE_ENABLED_MODULES")
        unknown = sorted({name for name in modules if name not in MODULE_NAMES})
        if unknown:
            raise ValueError("未知模块名：" + ",".join(unknown)
                             + "；允许：" + ",".join(MODULE_NAMES))
        return cls(profile=os.environ.get("ELDERCARE_API_PROFILE", "bootstrap"),
                   api_prefix=os.environ.get("ELDERCARE_API_PREFIX", "/api"),
                   enabled_modules=modules,
                   organization_names_file=(os.environ.get("ELDERCARE_ORGANIZATION_NAMES_FILE") or "").strip() or None,
                   cors_origins=_split_env("ELDERCARE_CORS_ORIGINS"),
                   cors_allow_methods=_split_env("ELDERCARE_CORS_ALLOW_METHODS") or DEFAULT_CORS_METHODS,
                   cors_allow_headers=_split_env("ELDERCARE_CORS_ALLOW_HEADERS") or DEFAULT_CORS_HEADERS,
                   session_idle_seconds=_int_env("ELDERCARE_SESSION_IDLE_SECONDS", MAX_IDLE_SECONDS),
                   session_max_seconds=_int_env("ELDERCARE_SESSION_MAX_SECONDS", MAX_LIFETIME_SECONDS))
