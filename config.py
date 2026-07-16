"""WeChat-Hook 适配器配置模型。"""

from __future__ import annotations

from typing import Any, ClassVar, Dict, List, Literal, Optional

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator, model_validator


DEFAULT_WECHAT_HOST = "127.0.0.1"
DEFAULT_WECHAT_PORT = 30001
DEFAULT_ACTION_TIMEOUT_SEC = 10.0
DEFAULT_RECONNECT_DELAY_SEC = 5.0
SUPPORTED_CONFIG_VERSION = "1.0.0"


def _normalize_string(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _normalize_positive_int(value: Any, default: int) -> int:
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str):
        normalized = value.strip()
        if normalized.isdigit():
            parsed = int(normalized)
            if parsed > 0:
                return parsed
    return default


def _normalize_positive_float(value: Any, default: float) -> float:
    if isinstance(value, (int, float)) and float(value) > 0:
        return float(value)
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return default
        if parsed > 0:
            return parsed
    return default


def _normalize_string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    result: List[str] = []
    seen: set[str] = set()
    for item in value:
        text = _normalize_string(item)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _normalize_list_mode(value: Any) -> Literal["whitelist", "blacklist"]:
    normalized = _normalize_string(value)
    if normalized in ("whitelist", "blacklist"):
        return normalized
    return "whitelist"


class WeChatPluginOptions(PluginConfigBase):
    """插件级配置。"""

    __ui_label__: ClassVar[str] = "插件设置"
    __ui_order__: ClassVar[int] = 0

    enabled: bool = Field(
        default=False,
        description="是否启用 WeChat-Hook 适配器。",
        json_schema_extra={
            "hint": "关闭后插件会保持空闲，不会主动连接 WeChat-Hook HTTP 服务。",
            "label": "启用适配器",
            "order": 0,
        },
    )
    config_version: str = Field(
        default=SUPPORTED_CONFIG_VERSION,
        description="当前配置结构版本。",
        json_schema_extra={
            "disabled": True,
            "hidden": True,
            "label": "配置版本",
            "order": 99,
        },
    )

    def should_connect(self) -> bool:
        return self.enabled

    @field_validator("config_version", mode="before")
    @classmethod
    def _normalize_config_version(cls, value: Any) -> str:
        normalized = _normalize_string(value)
        return normalized or SUPPORTED_CONFIG_VERSION


class WeChatServerConfig(PluginConfigBase):
    """WeChat-Hook HTTP 服务连接配置。"""

    __ui_label__: ClassVar[str] = "WeChat-Hook 连接"
    __ui_order__: ClassVar[int] = 1

    host: str = Field(
        default=DEFAULT_WECHAT_HOST,
        description="WeChat-Hook HTTP 服务主机地址。",
        json_schema_extra={
            "hint": "运行 WeChat-Hook 的微信所在机器地址，默认本机回环。",
            "label": "主机地址",
            "order": 0,
            "placeholder": "127.0.0.1",
        },
    )
    port: int = Field(
        default=DEFAULT_WECHAT_PORT,
        description="WeChat-Hook HTTP 服务端口。",
        json_schema_extra={
            "hint": "与 WeChat-Hook DLL 的 StartPort 保持一致。",
            "label": "端口",
            "order": 1,
        },
    )
    action_timeout_sec: float = Field(
        default=DEFAULT_ACTION_TIMEOUT_SEC,
        description="调用 WeChat-Hook 接口的超时时间，单位为秒。",
        json_schema_extra={
            "label": "动作超时（秒）",
            "order": 2,
            "step": 1,
        },
    )
    reconnect_delay_sec: float = Field(
        default=DEFAULT_RECONNECT_DELAY_SEC,
        description="连接失败后的重试等待时间，单位为秒。",
        json_schema_extra={
            "label": "重连等待（秒）",
            "order": 3,
            "step": 1,
        },
    )

    def build_base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @field_validator("host", mode="before")
    @classmethod
    def _normalize_host(cls, value: Any) -> str:
        normalized = _normalize_string(value)
        return normalized or DEFAULT_WECHAT_HOST

    @field_validator("port", mode="before")
    @classmethod
    def _normalize_port(cls, value: Any) -> int:
        return _normalize_positive_int(value, DEFAULT_WECHAT_PORT)

    @field_validator("action_timeout_sec", "reconnect_delay_sec", mode="before")
    @classmethod
    def _normalize_positive_float_fields(cls, value: Any) -> float:
        defaults = {
            "action_timeout_sec": DEFAULT_ACTION_TIMEOUT_SEC,
            "reconnect_delay_sec": DEFAULT_RECONNECT_DELAY_SEC,
        }
        field_name = getattr(value, "__class__", None)
        return _normalize_positive_float(value, DEFAULT_ACTION_TIMEOUT_SEC)


class WeChatRobotConfig(PluginConfigBase):
    """微信机器人账号配置。"""

    __ui_label__: ClassVar[str] = "机器人账号"
    __ui_order__: ClassVar[int] = 2

    robot_id: str = Field(
        default="",
        description="当前机器人的微信 ID（wxid），留空则自动获取。",
        json_schema_extra={
            "hint": "发送消息时作为 robotId 参数。留空时适配器会在启动时通过 GetSelfProfile 自动获取。",
            "label": "机器人微信 ID",
            "order": 0,
            "placeholder": "wxid_xxxx（可留空）",
        },
    )
    robot_nickname: str = Field(
        default="",
        description="机器人微信昵称，留空则自动获取。",
        json_schema_extra={
            "hint": "用于日志展示和身份识别。留空时适配器会在启动时通过 GetSelfProfile 自动获取。",
            "label": "机器人昵称",
            "order": 1,
            "placeholder": "可留空",
        },
    )

    @field_validator("robot_id", "robot_nickname", mode="before")
    @classmethod
    def _normalize_text_fields(cls, value: Any) -> str:
        return _normalize_string(value)


class WeChatChatConfig(PluginConfigBase):
    """聊天名单配置。"""

    __ui_label__: ClassVar[str] = "聊天过滤"
    __ui_order__: ClassVar[int] = 3

    enable_chat_list_filter: bool = Field(
        default=False,
        description="是否启用群聊与私聊名单过滤。",
        json_schema_extra={
            "hint": "关闭后将接受所有来源的消息。",
            "label": "启用聊天名单过滤",
            "order": 0,
        },
    )
    group_list_type: Literal["whitelist", "blacklist"] = Field(
        default="whitelist",
        description="群聊名单模式。",
        json_schema_extra={
            "hint": "白名单模式只接收列表内群聊，黑名单模式忽略列表内群聊。",
            "label": "群聊名单模式",
            "order": 1,
        },
    )
    group_list: List[str] = Field(
        default_factory=list,
        description="群聊名单中的群 wxid 列表。",
        json_schema_extra={
            "label": "群聊名单",
            "order": 2,
            "placeholder": "请输入群 wxid",
        },
    )
    private_list_type: Literal["whitelist", "blacklist"] = Field(
        default="whitelist",
        description="私聊名单模式。",
        json_schema_extra={
            "hint": "白名单模式只接收列表内私聊，黑名单模式忽略列表内私聊。",
            "label": "私聊名单模式",
            "order": 3,
        },
    )
    private_list: List[str] = Field(
        default_factory=list,
        description="私聊名单中的用户 wxid 列表。",
        json_schema_extra={
            "label": "私聊名单",
            "order": 4,
            "placeholder": "请输入用户 wxid",
        },
    )
    ban_user_id: List[str] = Field(
        default_factory=list,
        description="全局屏蔽的用户 wxid 列表。",
        json_schema_extra={
            "hint": "这些用户的消息会在进入 Host 之前被直接丢弃。",
            "label": "全局屏蔽用户",
            "order": 5,
            "placeholder": "请输入用户 wxid",
        },
    )

    @field_validator("group_list_type", "private_list_type", mode="before")
    @classmethod
    def _normalize_list_types(cls, value: Any) -> Literal["whitelist", "blacklist"]:
        return _normalize_list_mode(value)

    @field_validator("group_list", "private_list", "ban_user_id", mode="before")
    @classmethod
    def _normalize_id_lists(cls, value: Any) -> List[str]:
        return _normalize_string_list(value)


class WeChatFilterConfig(PluginConfigBase):
    """消息过滤配置。"""

    __ui_label__: ClassVar[str] = "消息过滤"
    __ui_order__: ClassVar[int] = 4

    ignore_self_message: bool = Field(
        default=True,
        description="是否忽略机器人自身发送的消息。",
        json_schema_extra={
            "hint": "建议保持开启，避免机器人处理自己刚刚发出的消息。",
            "label": "忽略自身消息",
            "order": 0,
        },
    )


class WeChatHookAdapterSettings(PluginConfigBase):
    """WeChat-Hook 适配器完整配置。"""

    plugin: WeChatPluginOptions = Field(default_factory=WeChatPluginOptions)
    wechat_server: WeChatServerConfig = Field(default_factory=WeChatServerConfig)
    robot: WeChatRobotConfig = Field(default_factory=WeChatRobotConfig)
    chat: WeChatChatConfig = Field(default_factory=WeChatChatConfig)
    filters: WeChatFilterConfig = Field(default_factory=WeChatFilterConfig)

    def should_connect(self) -> bool:
        return self.plugin.should_connect()

    def validate_runtime_config(self, logger: Any) -> bool:
        if not self.plugin.config_version:
            logger.error("WeChat-Hook 适配器缺少 plugin.config_version")
            return False
        if self.plugin.config_version != SUPPORTED_CONFIG_VERSION:
            logger.error(
                f"WeChat-Hook 适配器配置版本不兼容: 当前 {self.plugin.config_version}，"
                f"要求 {SUPPORTED_CONFIG_VERSION}"
            )
            return False
        if not self.wechat_server.host:
            logger.warning("WeChat-Hook 适配器已启用，但 wechat_server.host 为空")
            return False
        if self.wechat_server.port <= 0:
            logger.warning("WeChat-Hook 适配器已启用，但 wechat_server.port 不是正整数")
            return False
        return True
