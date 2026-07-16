"""WeChat-Hook MaiBot 适配器插件。

基于 WeChat-Hook (https://github.com/aixed/WeChat-Hook) 的 PC 微信消息网关适配器。
通过 HTTP API 与 WeChat-Hook DLL 通信，实现微信收发消息。

功能：
1. 作为双向消息网关，将 Host 出站消息转发到微信，将微信入站消息注入 Host。
2. 提供 LLM 可调用的微信操作工具（发送文本、图片、查询数据库等）。
3. 自动获取并缓存机器人微信资料。
"""

from __future__ import annotations

from typing import Any, ClassVar, Dict, List, Optional

from maibot_sdk import (
    MaiBotPlugin,
    MessageGateway,
    PluginConfigBase,
    Tool,
)
from maibot_sdk.types import ToolParameterInfo, ToolParamType

from .config import WeChatHookAdapterSettings
from .transport import WeChatHookTransportClient

GATEWAY_NAME = "wechat_hook_gateway"


class WeChatHookAdapterPlugin(MaiBotPlugin):
    """WeChat-Hook 消息网关与微信能力插件。"""

    config_model: ClassVar[type[PluginConfigBase] | None] = WeChatHookAdapterSettings

    def __init__(self) -> None:
        super().__init__()
        self._transport: Optional[WeChatHookTransportClient] = None

    async def on_load(self) -> None:
        """插件加载时初始化传输层并尝试获取机器人资料。"""
        self._transport = WeChatHookTransportClient(self.ctx.logger)
        settings = self._load_settings()

        if not settings.should_connect():
            self.ctx.logger.info("WeChat-Hook 适配器保持空闲状态，因为插件未启用")
            return

        if not settings.validate_runtime_config(self.ctx.logger):
            return

        if not self._transport.is_available():
            self.ctx.logger.error("WeChat-Hook 适配器依赖 aiohttp，但当前环境未安装该依赖")
            return

        self._transport.configure(settings.wechat_server)

        # 尝试获取机器人资料
        if not settings.robot.robot_id:
            profile = await self._transport.get_self_profile()
            wxid = profile.get("wxid", "")
            nickname = profile.get("nickname", "")
            if wxid:
                self._transport.set_robot_id(wxid)
                self.ctx.logger.info(
                    f"已自动获取机器人微信 ID: {wxid}，昵称: {nickname}"
                )
        else:
            self._transport.set_robot_id(settings.robot.robot_id)
            self.ctx.logger.info(
                f"使用配置的机器人微信 ID: {settings.robot.robot_id}"
            )

        # 上报网关就绪
        await self.ctx.gateway.update_state(
            gateway_name=GATEWAY_NAME,
            ready=True,
            platform="wechat",
            protocol="wechat-hook",
            account_id=self._transport.get_robot_id(),
            scope="primary",
            metadata={"version": "4.1.10.27"},
        )
        self.ctx.logger.info("WeChat-Hook 适配器网关已就绪")

    async def on_unload(self) -> None:
        """插件卸载时上报网关离线并清理资源。"""
        await self.ctx.gateway.update_state(
            gateway_name=GATEWAY_NAME,
            ready=False,
        )
        if self._transport is not None:
            self._transport.reset_cache()
        self.ctx.logger.info("WeChat-Hook 适配器网关已下线")

    async def on_config_update(self, scope: str, config_data: Dict[str, Any], version: str) -> None:
        """配置热重载时重新加载连接。"""
        if scope != "self":
            return
        if version:
            self.ctx.logger.debug(f"WeChat-Hook 适配器收到配置更新: {version}")

    @MessageGateway(
        name=GATEWAY_NAME,
        route_type="duplex",
        platform="wechat",
        protocol="wechat-hook",
        description="WeChat-Hook 双工消息网关",
    )
    async def handle_wechat_gateway(
        self,
        message: Dict[str, Any],
        route: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """处理 Host 出站消息并发送到微信。

        Args:
            message: Host 侧标准 MessageDict。
            route: Platform IO 生成的路由信息。
            metadata: Platform IO 附带的投递元数据。
            **kwargs: 预留扩展参数。

        Returns:
            标准化后的发送结果。
        """
        del metadata
        del kwargs

        transport = self._require_transport()
        try:
            # 从 message 中提取目标 wxid
            target_wxid = self._extract_target_wxid(message, route or {})
            if not target_wxid:
                return {"success": False, "error": "无法确定消息目标 wxid"}

            # 提取消息内容
            raw_message = message.get("raw_message", "")
            if not raw_message:
                # 尝试从 segments 构建文本
                raw_message = self._build_text_from_message(message)

            if not raw_message:
                return {"success": False, "error": "消息内容为空"}

            result = await transport.send_text_message(target_wxid, raw_message)
            ret = result.get("ret", -1)

            if ret == 0:
                return {"success": True}
            else:
                return {
                    "success": False,
                    "error": result.get("retmsg", "发送失败"),
                    "metadata": {"retcode": ret},
                }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def _extract_target_wxid(
        self, message: Dict[str, Any], route: Dict[str, Any]
    ) -> str:
        """从消息和路由信息中提取目标 wxid。"""
        # 优先从路由信息中获取
        if route:
            account_id = route.get("account_id") or route.get("target_account_id", "")
            if account_id:
                return str(account_id)

        # 从消息体中提取
        group_id = message.get("group_id", "")
        if group_id:
            return str(group_id)

        user_id = message.get("user_id", "")
        if user_id:
            return str(user_id)

        # 尝试从 target 获取
        target = message.get("target", {})
        if isinstance(target, dict):
            return str(target.get("user_id") or target.get("group_id") or "")

        return ""

    def _build_text_from_message(self, message: Dict[str, Any]) -> str:
        """从消息字典中构建纯文本内容。"""
        # 直接取 raw_message
        raw = message.get("raw_message", "")
        if isinstance(raw, str) and raw:
            return raw

        # 尝试从 segments 中提取文本
        segments = message.get("segments") or message.get("message_segments") or []
        if isinstance(segments, list):
            text_parts = []
            for seg in segments:
                if isinstance(seg, dict):
                    if seg.get("type") == "text":
                        text_parts.append(str(seg.get("data", {}).get("text", "") or seg.get("content", "")))
                    elif seg.get("type") == "at":
                        text_parts.append(f"@{seg.get('data', {}).get('nickname', '某人')}")
            if text_parts:
                return "".join(text_parts)

        return ""

    # --- LLM 可调用的微信操作工具 ---

    @Tool(
        "wechat_send_text",
        brief_description="向指定微信用户或群发送文本消息",
        detailed_description=(
            "通过 WeChat-Hook 向指定微信 ID 发送文本消息。\n"
            "参数说明：\n"
            "- wxid：string，必填。接收方的微信 ID（个人 wxid 或群 wxid，如 wxid_xxx 或 xxx@chatroom）。\n"
            "- message：string，必填。要发送的文本消息内容。"
        ),
        parameters=[
            ToolParameterInfo(
                name="wxid",
                param_type=ToolParamType.STRING,
                description="接收方微信 ID（个人或群）",
                required=True,
            ),
            ToolParameterInfo(
                name="message",
                param_type=ToolParamType.STRING,
                description="要发送的文本消息",
                required=True,
            ),
        ],
    )
    async def handle_wechat_send_text(
        self, wxid: str, message: str, **kwargs: Any
    ) -> Dict[str, Any]:
        """发送文本消息到微信。"""
        transport = self._require_transport()
        try:
            result = await transport.send_text_message(wxid, message)
            ret = result.get("ret", -1)
            if ret == 0:
                return {"success": True, "content": f"已向 {wxid} 发送消息"}
            return {"success": False, "content": f"发送失败: {result.get('retmsg', '未知错误')}"}
        except Exception as exc:
            return {"success": False, "content": f"发送异常: {exc}"}

    @Tool(
        "wechat_send_image",
        brief_description="向指定微信用户或群发送图片",
        detailed_description=(
            "通过 WeChat-Hook 向指定微信 ID 发送本地图片文件。\n"
            "参数说明：\n"
            "- wxid：string，必填。接收方的微信 ID。\n"
            "- file_path：string，必填。图片文件的本地绝对路径（如 C:\\\\path\\\\image.jpg）。"
        ),
        parameters=[
            ToolParameterInfo(
                name="wxid",
                param_type=ToolParamType.STRING,
                description="接收方微信 ID",
                required=True,
            ),
            ToolParameterInfo(
                name="file_path",
                param_type=ToolParamType.STRING,
                description="图片文件本地路径",
                required=True,
            ),
        ],
    )
    async def handle_wechat_send_image(
        self, wxid: str, file_path: str, **kwargs: Any
    ) -> Dict[str, Any]:
        """发送图片到微信。"""
        transport = self._require_transport()
        try:
            result = await transport.send_image_message(wxid, file_path)
            ret = result.get("ret", -1)
            if ret == 0:
                return {"success": True, "content": f"已向 {wxid} 发送图片"}
            return {"success": False, "content": f"发送失败: {result.get('retmsg', '未知错误')}"}
        except Exception as exc:
            return {"success": False, "content": f"发送异常: {exc}"}

    @Tool(
        "wechat_get_profile",
        brief_description="获取当前登录微信的个人资料",
        detailed_description="获取当前登录微信的账号资料，包括 wxid、昵称、签名等信息。",
        parameters=[],
    )
    async def handle_wechat_get_profile(self, **kwargs: Any) -> Dict[str, Any]:
        """获取微信个人资料。"""
        transport = self._require_transport()
        try:
            result = await transport.get_self_profile()
            if result.get("ret") == 0:
                return {
                    "success": True,
                    "content": (
                        f"wxid: {result.get('wxid', '')}\n"
                        f"昵称: {result.get('nickname', '')}\n"
                        f"签名: {result.get('signinfo', '')}\n"
                        f"地区: {result.get('proiv', '')} {result.get('area', '')}"
                    ),
                }
            return {"success": False, "content": f"获取失败: {result.get('retmsg', '未知错误')}"}
        except Exception as exc:
            return {"success": False, "content": f"获取异常: {exc}"}

    @Tool(
        "wechat_query_db",
        brief_description="查询微信进程内数据库",
        detailed_description=(
            "查询微信进程内的 SQLite 数据库。\n"
            "参数说明：\n"
            "- db_name：string，必填。数据库名称（如 MicroMsg.db、ChatMsg.db）。\n"
            "- sql：string，必填。SQL 查询语句（仅支持 SELECT）。"
        ),
        parameters=[
            ToolParameterInfo(
                name="db_name",
                param_type=ToolParamType.STRING,
                description="数据库名称",
                required=True,
            ),
            ToolParameterInfo(
                name="sql",
                param_type=ToolParamType.STRING,
                description="SQL 查询语句",
                required=True,
            ),
        ],
    )
    async def handle_wechat_query_db(
        self, db_name: str, sql: str, **kwargs: Any
    ) -> Dict[str, Any]:
        """查询微信数据库。"""
        transport = self._require_transport()
        try:
            # 安全检查：只允许 SELECT 语句
            sql_upper = sql.strip().upper()
            if not sql_upper.startswith("SELECT"):
                return {"success": False, "content": "安全限制：仅支持 SELECT 查询"}

            result = await transport.query_database(db_name, sql)
            if result.get("status") == 0:
                data = result.get("data", [])
                if isinstance(data, list) and len(data) > 0:
                    return {
                        "success": True,
                        "content": f"查询到 {len(data)} 条记录",
                        "results": data[:50],  # 限制返回数量
                    }
                return {"success": True, "content": "查询结果为空"}
            return {"success": False, "content": f"查询失败: {result.get('desc', '未知错误')}"}
        except Exception as exc:
            return {"success": False, "content": f"查询异常: {exc}"}

    @Tool(
        "wechat_get_db_list",
        brief_description="获取微信可用数据库列表",
        detailed_description="获取微信进程内所有可用的数据库名称列表。",
        parameters=[],
    )
    async def handle_wechat_get_db_list(self, **kwargs: Any) -> Dict[str, Any]:
        """获取数据库列表。"""
        transport = self._require_transport()
        try:
            result = await transport.get_database_list()
            if isinstance(result, list):
                db_names = [db.get("dbName", "") for db in result if db.get("dbName")]
                return {
                    "success": True,
                    "content": f"可用数据库: {', '.join(db_names)}",
                    "databases": result,
                }
            return {"success": False, "content": "获取数据库列表失败"}
        except Exception as exc:
            return {"success": False, "content": f"获取异常: {exc}"}

    @Tool(
        "wechat_get_status",
        brief_description="查询微信登录状态",
        detailed_description="查询微信是否已登录以及进程状态。",
        parameters=[],
    )
    async def handle_wechat_get_status(self, **kwargs: Any) -> Dict[str, Any]:
        """查询微信登录状态。"""
        transport = self._require_transport()
        try:
            result = await transport.get_status()
            is_login = result.get("IsLogin", 0)
            h_weixin = result.get("hWeixin", 0)
            status_text = "已登录" if is_login else "未登录"
            return {
                "success": True,
                "content": f"微信状态: {status_text}，进程句柄: {h_weixin}",
                "is_login": bool(is_login),
            }
        except Exception as exc:
            return {"success": False, "content": f"查询异常: {exc}"}

    # --- 内部方法 ---

    def _load_settings(self) -> WeChatHookAdapterSettings:
        return self.config  # type: ignore

    def _require_transport(self) -> WeChatHookTransportClient:
        if self._transport is None:
            raise RuntimeError("WeChat-Hook 传输层尚未初始化")
        return self._transport


def create_plugin() -> WeChatHookAdapterPlugin:
    """创建插件实例。"""
    return WeChatHookAdapterPlugin()
