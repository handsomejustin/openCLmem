"""Ollama API 客户端实现"""

import aiohttp
from typing import List, Dict, Any, Optional, AsyncIterator
import json
import logging

logger = logging.getLogger(__name__)


class OllamaClient:
    """Ollama API 客户端"""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: int = 120
    ):
        """
        Args:
            base_url: Ollama API 基础 URL
            timeout: 请求超时时间（秒）
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 HTTP 会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    # ========== 模型管理 ==========

    async def list_models(self) -> List[Dict[str, Any]]:
        """列出所有可用模型"""
        session = await self._get_session()
        url = f"{self.base_url}/api/tags"

        async with session.get(url) as response:
            response.raise_for_status()
            data = await response.json()
            return data.get("models", [])

    async def pull_model(self, model: str) -> AsyncIterator[Dict[str, Any]]:
        """拉取新模型（流式）

        Args:
            model: 模型名称

        Yields:
            进度信息字典
        """
        session = await self._get_session()
        url = f"{self.base_url}/api/pull"

        async with session.post(url, json={"name": model}) as response:
            response.raise_for_status()
            async for line in response.content:
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        pass

    async def delete_model(self, model: str) -> bool:
        """删除模型

        Args:
            model: 模型名称

        Returns:
            是否成功
        """
        session = await self._get_session()
        url = f"{self.base_url}/api/delete"

        async with session.delete(url, json={"name": model}) as response:
            return response.status == 200

    # ========== 嵌入生成 ==========

    async def embed(
        self,
        model: str,
        input: str | List[str]
    ) -> Dict[str, Any]:
        """生成嵌入向量

        Args:
            model: 模型名称
            input: 输入文本或文本列表

        Returns:
            包含嵌入向量的响应字典
        """
        session = await self._get_session()
        url = f"{self.base_url}/api/embed"

        payload = {
            "model": model,
            "input": input
        }

        headers = {"Content-Type": "application/json; charset=utf-8"}

        async with session.post(url, json=payload, headers=headers) as response:
            response.raise_for_status()
            return await response.json()

    # ========== 聊天补全 ==========

    async def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        stream: bool = False,
        options: Optional[Dict[str, Any]] = None
    ) -> AsyncIterator[Dict[str, Any]] | Dict[str, Any]:
        """聊天补全

        Args:
            model: 模型名称
            messages: 消息列表
            stream: 是否流式输出
            options: 额外选项（如 temperature, top_p 等）

        Returns:
            响应或响应迭代器
        """
        session = await self._get_session()
        url = f"{self.base_url}/api/chat"

        payload = {
            "model": model,
            "messages": messages,
            "stream": stream
        }

        if options:
            payload["options"] = options

        headers = {"Content-Type": "application/json; charset=utf-8"}

        async with session.post(url, json=payload, headers=headers) as response:
            response.raise_for_status()

            if stream:
                async for line in response.content:
                    if line:
                        try:
                            yield json.loads(line)
                        except json.JSONDecodeError:
                            pass
            else:
                return await response.json()

    # ========== 文本补全 ==========

    async def generate(
        self,
        model: str,
        prompt: str,
        stream: bool = False,
        options: Optional[Dict[str, Any]] = None
    ) -> AsyncIterator[str] | str:
        """文本补全

        Args:
            model: 模型名称
            prompt: 提示文本
            stream: 是否流式输出
            options: 额外选项

        Returns:
            生成的文本或文本迭代器
        """
        session = await self._get_session()
        url = f"{self.base_url}/api/generate"

        payload = {
            "model": model,
            "prompt": prompt,
            "stream": stream
        }

        if options:
            payload["options"] = options

        headers = {"Content-Type": "application/json; charset=utf-8"}

        async with session.post(url, json=payload, headers=headers) as response:
            response.raise_for_status()

            if stream:
                async for line in response.content:
                    if line:
                        try:
                            data = json.loads(line)
                            yield data.get("response", "")
                        except json.JSONDecodeError:
                            pass
            else:
                data = await response.json()
                return data.get("response", "")

    # ========== 健康检查 ==========

    async def health_check(self) -> bool:
        """检查 Ollama 服务是否可用

        Returns:
            服务是否可用
        """
        try:
            session = await self._get_session()
            url = f"{self.base_url}/api/tags"
            async with session.get(url) as response:
                return response.status == 200
        except Exception as e:
            logger.warning(f"Ollama 健康检查失败: {e}")
            return False

    # ========== 关闭 ==========

    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None
