"""E2-A：公共受控冲突载体（组长 2026-12-05 已确认的第一版契约）。

公共层只负责：
* 校验 ``reason_code`` / ``resource_type`` / ``resource_id`` 三个字段及组合；
* 只序列化白名单内的字段，不读取异常原文、SQL、表名或连接信息。

权限边界（必须由业务模块保证）：
* ``resource_id`` 是否允许披露，由业务模块在抛出 ``BusinessConflict`` 之前完成
  RBAC/DataScope 校验，并放入 ``ConflictPolicy.visible_resources``；
* 公共异常处理器不查数据库、不执行 DataScope、不代替业务权限判断。

无明确且可安全披露的原因时，使用 ``BusinessConflict()``，响应 details 为 ``{}``。
普通 ``HTTPException(409)`` 仍由现有错误策略处理，details 保持 ``{}``。
"""
from dataclasses import dataclass
import re

#: 原因码必须带模块前缀，供各模块维护自己的业务原因码；不建立中央业务枚举。
REASON_RE = re.compile(r"^M[1-5]_[A-Z][A-Z0-9_]*$")
MODULE_RE = re.compile(r"^M[1-5]$")
#: 资源类型使用业务别名（order / subsidy_application 等），不是物理表名。
RESOURCE_RE = re.compile(r"^[a-z][a-z0-9_]*$")

MAX_REASON_LENGTH = 64
MAX_RESOURCE_LENGTH = 32
MAX_SQL_INT = 2147483647

#: handler 只允许序列化这三个键；即使内部实现被误改也不会放过额外字段。
DETAIL_KEYS = frozenset({"reason_code", "resource_type", "resource_id"})


def _validate_reason(reason, module_prefix):
    if (type(reason) is not str
            or len(reason) > MAX_REASON_LENGTH
            or REASON_RE.fullmatch(reason) is None
            or not reason.startswith(module_prefix + "_")):
        raise ValueError("Unapproved conflict reason")


def _validate_resource_type(resource_type):
    if (type(resource_type) is not str
            or len(resource_type) > MAX_RESOURCE_LENGTH
            or RESOURCE_RE.fullmatch(resource_type) is None):
        raise ValueError("Unapproved conflict resource")


def _validate_resource_id(resource_id):
    if type(resource_id) is not int or not 1 <= resource_id <= MAX_SQL_INT:
        raise ValueError("Invalid conflict resource ID")


@dataclass(frozen=True)
class ConflictPolicy:
    """模块级不可变策略；由可信模块代码构造，不得来自请求 JSON。"""

    module_prefix: str
    reasons: frozenset[str]
    reason_resources: frozenset[tuple[str, str]] = frozenset()
    visible_resources: frozenset[tuple[str, int]] = frozenset()

    def __post_init__(self):
        if type(self.module_prefix) is not str or MODULE_RE.fullmatch(self.module_prefix) is None:
            raise ValueError("Conflict module prefix must be M1..M5")
        for value in (self.reasons, self.reason_resources, self.visible_resources):
            if type(value) is not frozenset:
                raise TypeError("Conflict policy must be immutable")
        for reason in self.reasons:
            _validate_reason(reason, self.module_prefix)
        for pair in self.reason_resources:
            if type(pair) is not tuple or len(pair) != 2:
                raise TypeError("Conflict reason/resource pair must be a 2-tuple")
            reason, resource_type = pair
            _validate_reason(reason, self.module_prefix)
            if reason not in self.reasons:
                raise ValueError("Conflict reason/resource pair references unknown reason")
            _validate_resource_type(resource_type)
        for pair in self.visible_resources:
            if type(pair) is not tuple or len(pair) != 2:
                raise TypeError("Conflict visible resource must be a 2-tuple")
            resource_type, resource_id = pair
            _validate_resource_type(resource_type)
            _validate_resource_id(resource_id)


def _validate(reason_code, resource_type, resource_id, policy):
    if reason_code is None:
        if resource_type is not None or resource_id is not None:
            raise ValueError("Conflict reason required")
        return {}
    if type(policy) is not ConflictPolicy:
        raise TypeError("Approved server policy required")
    _validate_reason(reason_code, policy.module_prefix)
    if reason_code not in policy.reasons:
        raise ValueError("Unapproved conflict reason")

    result = {"reason_code": reason_code}
    if resource_type is not None:
        _validate_resource_type(resource_type)
        if (reason_code, resource_type) not in policy.reason_resources:
            raise ValueError("Unapproved conflict resource")
        result["resource_type"] = resource_type
    if resource_id is not None:
        if resource_type is None:
            raise ValueError("Conflict resource ID requires resource type")
        _validate_resource_id(resource_id)
        if (resource_type, resource_id) not in policy.visible_resources:
            raise ValueError("Conflict resource disclosure not authorized")
        result["resource_id"] = resource_id
    return result


#: Python 异常协议会在传播/上下文退出时设置这些属性；不能把它们当成业务字段封死。
#: 尤其是 ``contextlib`` 在生成器 ``__exit__`` 中写 ``exc.__traceback__``。
_EXCEPTION_PROTOCOL_ATTRS = frozenset({
    "__traceback__", "__context__", "__cause__", "__suppress_context__", "__notes__",
})


class BusinessConflict(Exception):
    """受控业务冲突；核心数据在构造后不可正常改写，输出前再次校验。

    handler 不调用实例上的 ``to_details``（子类可覆写），而是调用
    ``BusinessConflict.safe_details``：仅接受精确的 BusinessConflict 类型，
    并重新校验快照、字段白名单；任何异常/非 dict/额外键都 fail-closed。

    不可变范围只覆盖业务字段；Python 异常协议属性（traceback/context/cause 等）
    必须允许赋值，否则异常穿过 ``contextlib`` 上下文时会变成 ``AttributeError``。
    """

    __slots__ = ("_snapshot",)

    def __init__(self, *, reason_code=None, resource_type=None, resource_id=None, policy=None):
        _validate(reason_code, resource_type, resource_id, policy)
        object.__setattr__(self, "_snapshot", (reason_code, resource_type, resource_id, policy))
        super().__init__("Business conflict")

    def __setattr__(self, name, value):
        if name in _EXCEPTION_PROTOCOL_ATTRS:
            object.__setattr__(self, name, value)
            return
        raise AttributeError("BusinessConflict is immutable")

    def __delattr__(self, name):
        raise AttributeError("BusinessConflict is immutable")

    def to_details(self):
        # 兼容内部调用/测试；handler 不会调用这个可被覆写的方法。
        return _validate(*self._snapshot)

    @staticmethod
    def safe_details(exc):
        """handler 专用：只从精确类型读取快照，任何异常都返回 None（fail-closed）。"""
        if type(exc) is not BusinessConflict:
            return None
        try:
            snapshot = object.__getattribute__(exc, "_snapshot")
            details = _validate(*snapshot)
        except Exception:
            return None
        if type(details) is not dict or not set(details) <= DETAIL_KEYS:
            return None
        return details
