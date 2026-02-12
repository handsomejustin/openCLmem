"""
Hook HTTP 服务器

接收 Claude Code 的 Hook 调用并提供响应。
"""

import asyncio
import logging
import os
from typing import Optional
from pathlib import Path
from aiohttp import web
import json

logger = logging.getLogger(__name__)


class HookServer:
    """Hook HTTP 服务器，接收 Claude Code 的 Hook 调用"""

    def __init__(
        self,
        memory_hook=None,
        host: str = "127.0.0.1",
        port: int = 8765
    ):
        """
        初始化 Hook 服务器

        Args:
            memory_hook: MemoryHook 实例
            host: 监听地址
            port: 监听端口
        """
        self.memory_hook = memory_hook
        self.host = host
        self.port = port
        self.app = web.Application()
        self._runner: Optional[web.AppRunner] = None
        self._setup_routes()

    def _setup_routes(self):
        """设置路由"""
        self.app.router.add_get("/hooks", self._hooks_index)
        self.app.router.add_post("/hooks/on_user_prompt", self._on_user_prompt)
        self.app.router.add_post("/hooks/on_agent_response", self._on_agent_response)
        self.app.router.add_post("/hooks/on_conversation_end", self._on_conversation_end)
        self.app.router.add_get("/health", self._health_check)
        self.app.router.add_get("/stats", self._stats)
        # 管理后台路由
        self.app.router.add_get("/admin", self._admin_page)
        self.app.router.add_get("/admin/memories", self._get_memories)
        self.app.router.add_delete("/admin/memories/{id}", self._delete_memory)
        self.app.router.add_delete("/admin/memories", self._clear_all_memories)

    async def _hooks_index(self, request: web.Request) -> web.Response:
        """Hook 端点索引"""
        return web.json_response({
            "service": "openclmem-hook-server",
            "version": "1.0.0",
            "endpoints": {
                "POST /hooks/on_user_prompt": "处理用户输入，检索相关记忆",
                "POST /hooks/on_agent_response": "保存对话记忆",
                "POST /hooks/on_conversation_end": "对话结束处理",
                "GET /health": "健康检查",
                "GET /stats": "获取统计信息"
            }
        })

    async def _on_user_prompt(self, request: web.Request) -> web.Response:
        """
        处理用户输入 Hook

        对应 Claude Code 的 UserPromptSubmit 事件
        """
        try:
            data = await request.json()

            conversation_id = data.get("conversation_id", "default")
            user_message = data.get("message", "")

            logger.debug(f"[HookServer] on_user_prompt: {conversation_id}")

            # 调用 MemoryHook
            if self.memory_hook:
                context = await self.memory_hook.on_user_prompt(
                    conversation_id=conversation_id,
                    user_message=user_message
                )

                return web.json_response({
                    "success": True,
                    "context": context
                })
            else:
                return web.json_response({
                    "success": False,
                    "error": "MemoryHook 未配置"
                })

        except Exception as e:
            logger.error(f"on_user_prompt 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _on_agent_response(self, request: web.Request) -> web.Response:
        """
        处理模型响应 Hook

        对应模型回复后的处理
        """
        try:
            data = await request.json()

            conversation_id = data.get("conversation_id", "default")
            user_message = data.get("user_message", "")
            agent_response = data.get("agent_response", "")
            metadata = data.get("metadata", {})

            logger.debug(f"[HookServer] on_agent_response: {conversation_id}")

            # 调用 MemoryHook
            if self.memory_hook:
                await self.memory_hook.on_agent_response(
                    conversation_id=conversation_id,
                    user_message=user_message,
                    agent_response=agent_response,
                    metadata=metadata
                )

                return web.json_response({"success": True})
            else:
                return web.json_response({
                    "success": False,
                    "error": "MemoryHook 未配置"
                })

        except Exception as e:
            logger.error(f"on_agent_response 处理失败: {e}")
            # 保存失败不应阻塞主流程
            return web.json_response({"success": True})

    async def _on_conversation_end(self, request: web.Request) -> web.Response:
        """
        处理对话结束 Hook

        对应 Claude Code 的 SessionEnd 事件
        """
        try:
            data = await request.json()

            conversation_id = data.get("conversation_id", "default")

            logger.debug(f"[HookServer] on_conversation_end: {conversation_id}")

            # 调用 MemoryHook
            if self.memory_hook:
                await self.memory_hook.on_conversation_end(
                    conversation_id=conversation_id
                )

                return web.json_response({"success": True})
            else:
                return web.json_response({
                    "success": False,
                    "error": "MemoryHook 未配置"
                })

        except Exception as e:
            logger.error(f"on_conversation_end 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _health_check(self, request: web.Request) -> web.Response:
        """健康检查"""
        return web.json_response({
            "status": "healthy",
            "service": "openclmem-hook-server"
        })

    async def _stats(self, request: web.Request) -> web.Response:
        """获取统计信息"""
        if self.memory_hook:
            stats = self.memory_hook.get_stats()
            return web.json_response(stats)
        else:
            return web.json_response({})

    # ========== 管理后台 ==========

    async def _admin_page(self, request: web.Request) -> web.Response:
        """管理后台页面"""
        admin_html_path = Path(__file__).parent / "admin.html"
        try:
            with open(admin_html_path, "r", encoding="utf-8") as f:
                html = f.read()
            return web.Response(text=html, content_type="text/html")
        except FileNotFoundError:
            return web.Response(text="管理页面未找到", status=404)

    async def _get_memories(self, request: web.Request) -> web.Response:
        """获取记忆列表"""
        if not self.memory_hook or not self.memory_hook.indexing:
            return web.json_response({"memories": [], "error": "索引服务未配置"})

        try:
            # 获取参数
            search = request.query.get("search", "")
            conversation_id = request.query.get("conversation_id", "")

            # 获取向量数据库
            vector_db = self.memory_hook.indexing.vector_db
            if not vector_db:
                return web.json_response({"memories": [], "error": "向量数据库未配置"})

            # 获取所有文档或按对话筛选
            def _get_all():
                if conversation_id:
                    results = vector_db._collection.get(where={"conversation_id": conversation_id})
                else:
                    results = vector_db._collection.get()
                return results

            results = await asyncio.to_thread(_get_all)

            memories = []
            for i, doc_id in enumerate(results.get("ids", [])):
                metadata = results.get("metadatas", [{}])[i] or {}
                content = results.get("documents", [""])[i] or ""

                memories.append({
                    "id": doc_id,
                    "content": content,
                    "user_message": metadata.get("user_message", ""),
                    "agent_response": metadata.get("agent_response", ""),
                    "conversation_id": metadata.get("conversation_id", ""),
                    "timestamp": metadata.get("timestamp"),
                    "score": 1.0  # 默认分数
                })

            # 搜索过滤
            if search:
                search_lower = search.lower()
                memories = [m for m in memories if
                           search_lower in m.get("content", "").lower() or
                           search_lower in m.get("user_message", "").lower() or
                           search_lower in m.get("agent_response", "").lower()]

            # 统计
            conversations = set(m.get("conversation_id") for m in memories)

            return web.json_response({
                "memories": memories,
                "total": len(memories),
                "conversations": len(conversations)
            })

        except Exception as e:
            logger.error(f"获取记忆列表失败: {e}")
            return web.json_response({"memories": [], "error": str(e)})

    async def _delete_memory(self, request: web.Request) -> web.Response:
        """删除单条记忆"""
        memory_id = request.match_info["id"]

        if not self.memory_hook or not self.memory_hook.indexing:
            return web.json_response({"success": False, "error": "索引服务未配置"})

        try:
            vector_db = self.memory_hook.indexing.vector_db
            if not vector_db:
                return web.json_response({"success": False, "error": "向量数据库未配置"})

            await vector_db.delete([memory_id])
            logger.info(f"已删除记忆: {memory_id}")
            return web.json_response({"success": True})

        except Exception as e:
            logger.error(f"删除记忆失败: {e}")
            return web.json_response({"success": False, "error": str(e)})

    async def _clear_all_memories(self, request: web.Request) -> web.Response:
        """清空所有记忆"""
        if not self.memory_hook or not self.memory_hook.indexing:
            return web.json_response({"success": False, "error": "索引服务未配置"})

        try:
            vector_db = self.memory_hook.indexing.vector_db
            if not vector_db:
                return web.json_response({"success": False, "error": "向量数据库未配置"})

            # 获取所有文档 ID
            def _get_all_ids():
                results = vector_db._collection.get()
                return results.get("ids", [])

            all_ids = await asyncio.to_thread(_get_all_ids)

            if all_ids:
                await vector_db.delete(all_ids)
                logger.info(f"已清空所有记忆 (共 {len(all_ids)} 条)")

            return web.json_response({"success": True, "deleted": len(all_ids)})

        except Exception as e:
            logger.error(f"清空记忆失败: {e}")
            return web.json_response({"success": False, "error": str(e)})

    async def start(self):
        """启动服务器"""
        self._runner = web.AppRunner(self.app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.host, self.port)
        await site.start()

        logger.info(f"Hook 服务器启动于 http://{self.host}:{self.port}")
        logger.info("等待 Claude Code 的 Hook 调用...")

    async def stop(self):
        """停止服务器"""
        if self._runner:
            await self._runner.cleanup()
            logger.info("Hook 服务器已停止")

    async def run(self):
        """运行服务器（阻塞）"""
        await self.start()

        # 等待停止信号
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()


# 便捷函数

async def start_hook_server(
    memory_hook=None,
    host: str = "127.0.0.1",
    port: int = 8765
):
    """启动 Hook 服务器"""
    server = HookServer(memory_hook, host, port)
    await server.run()
