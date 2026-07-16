"""WeChat-Hook HTTP 传输层。"""

from __future__ import annotations

from typing import Any, Dict, Optional

import asyncio
import contextlib
import json

from .config import WeChatServerConfig

try:
    from aiohttp import ClientSession, ClientTimeout

    AIOHTTP_AVAILABLE = True
except ImportError:
    ClientSession = None  # type: ignore
    ClientTimeout = None  # type: ignore
    AIOHTTP_AVAILABLE = False


class WeChatHookTransportClient:
    """WeChat-Hook HTTP 客户端，封装与 Hook DLL HTTP 服务的通信。"""

    def __init__(self, logger: Any) -> None:
        self._logger = logger
        self._server_config: Optional[WeChatServerConfig] = None
        self._robot_id: str = ""
        self._self_profile_cache: Optional[Dict[str, Any]] = None

    @classmethod
    def is_available(cls) -> bool:
        return AIOHTTP_AVAILABLE

    def configure(self, server_config: WeChatServerConfig) -> None:
        self._server_config = server_config

    def set_robot_id(self, robot_id: str) -> None:
        self._robot_id = robot_id

    def get_robot_id(self) -> str:
        return self._robot_id

    async def call_action(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """调用 WeChat-Hook HTTP 接口。

        Args:
            method: HTTP 方法（GET/POST）。
            path: 接口路径，如 /SendTextMsg。
            payload: 请求体 JSON 数据。

        Returns:
            接口返回的 JSON 字典。

        Raises:
            RuntimeError: 当连接不可用或请求失败时。
        """
        if not self.is_available():
            raise RuntimeError("WeChat-Hook 适配器依赖 aiohttp，但当前环境未安装该依赖")
        if self._server_config is None:
            raise RuntimeError("WeChat-Hook 适配器尚未配置 wechat_server")

        base_url = self._server_config.build_base_url()
        url = f"{base_url}{path}"
        timeout = ClientTimeout(total=self._server_config.action_timeout_sec)  # type: ignore

        try:
            async with ClientSession(timeout=timeout) as session:  # type: ignore
                if method.upper() == "GET":
                    async with session.get(url) as resp:
                        return await self._parse_response(resp)
                else:
                    async with session.post(
                        url,
                        json=payload or {},
                        headers={"Content-Type": "application/json"},
                    ) as resp:
                        return await self._parse_response(resp)
        except asyncio.TimeoutError:
            raise RuntimeError(f"WeChat-Hook 请求超时: {url}")
        except Exception as exc:
            raise RuntimeError(f"WeChat-Hook 请求失败: {exc}")

    async def _parse_response(self, resp: Any) -> Dict[str, Any]:
        """解析 HTTP 响应。"""
        try:
            text = await resp.text()
            data = json.loads(text)
            if not isinstance(data, dict):
                return {"ret": -1, "retmsg": f"非预期响应类型: {type(data)}"}
            return data
        except json.JSONDecodeError:
            return {"ret": -1, "retmsg": f"JSON 解析失败: {await resp.text()}"}

    async def get_self_profile(self) -> Dict[str, Any]:
        """获取当前登录微信的资料并缓存。"""
        if self._self_profile_cache is not None:
            return self._self_profile_cache

        try:
            result = await self.call_action("POST", "/GetSelfProfile", {})
            if isinstance(result, dict) and result.get("ret") == 0:
                self._self_profile_cache = result
                self._logger.info(
                    f"已获取微信资料: nickname={result.get('nickname', '')}, "
                    f"wxid={result.get('wxid', '')}"
                )
            return result
        except Exception as exc:
            self._logger.warning(f"获取微信资料失败: {exc}")
            return {}

    async def send_text_message(self, wxid: str, msg: str) -> Dict[str, Any]:
        """发送文本消息。

        Args:
            wxid: 接收方微信 ID（个人 wxid 或群 wxid）。
            msg: 消息内容。

        Returns:
            发送结果字典。
        """
        payload = {
            "wxidorgid": wxid,
            "msg": msg,
        }
        return await self.call_action("POST", "/SendTextMsg", payload)

    async def send_image_message(self, wxid: str, file_path: str) -> Dict[str, Any]:
        """发送图片消息。

        Args:
            wxid: 接收方微信 ID。
            file_path: 图片文件的本地路径。

        Returns:
            发送结果字典。
        """
        payload = {
            "wxidorgid": wxid,
            "path": file_path,
        }
        return await self.call_action("POST", "/SendImgMsg", payload)

    async def forward_xml_message(self, to_wxid: str, content: str) -> Dict[str, Any]:
        """转发 XML 消息。

        Args:
            to_wxid: 目标微信 ID。
            content: XML 格式消息内容。

        Returns:
            发送结果字典。
        """
        payload = {
            "to_wxid": to_wxid,
            "content": content,
        }
        return await self.call_action("POST", "/ForwardXMLMsg", payload)

    async def query_database(self, db_name: str, sql: str) -> Dict[str, Any]:
        """查询微信进程内数据库。

        Args:
            db_name: 数据库名称，如 MicroMsg.db。
            sql: SQL 查询语句。

        Returns:
            查询结果字典。
        """
        payload = {
            "optDbName": db_name,
            "SQL": sql,
        }
        return await self.call_action("POST", "/QueryDB/execute", payload)

    async def get_database_list(self) -> Dict[str, Any]:
        """获取所有数据库名称列表。"""
        return await self.call_action("POST", "/QueryDB/GetAllDBName", {})

    async def get_status(self) -> Dict[str, Any]:
        """查询微信登录状态。"""
        return await self.call_action("GET", "/QueryDB/status")

    def reset_cache(self) -> None:
        """清除缓存数据。"""
        self._self_profile_cache = None
