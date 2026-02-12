"""
Hook 专用 API 端点

这些 API 专为 Hook 场景优化，具有以下特点：
- 更快的响应时间（< 500ms）
- 更简单的返回格式
- 支持 fallback 缓存
- 异步处理（保存操作）
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field, asdict

from fastapi import APIRouter, HTTPException, BackgroundTasks, status
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ========== Request/Response Models ==========

class HookRetrieveRequest(BaseModel):
    """Hook 检索请求"""
    conversation_id: str = Field(..., description="对话 ID")
    message: str = Field(..., description="用户消息")
    top_k: Optional[int] = Field(5, description="返回的最大结果数", ge=1, le=20)
    score_threshold: Optional[float] = Field(0.5, description="相似度阈值", ge=0, le=1)
    max_tokens: Optional[int] = Field(1000, description="最大上下文 token 数", ge=100)
    inject_mode: Optional[str] = Field("system", description="注入模式")


class HookRetrieveResponse(BaseModel):
    """Hook 检索响应"""
    success: bool = Field(..., description="是否成功")
    context: Optional[str] = Field(None, description="检索到的上下文")
    results_count: int = Field(0, description="结果数量")
    execution_time_ms: int = Field(..., description="执行时间（毫秒）")
    hook_chain_id: Optional[str] = Field(None, description="Hook 链 ID")
    from_cache: bool = Field(False, description="是否来自缓存")


class HookSaveRequest(BaseModel):
    """Hook 保存请求"""
    conversation_id: str = Field(..., description="对话 ID")
    user_message: str = Field(..., description="用户消息")
    agent_response: str = Field(..., description="模型回复")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="额外元数据")
    async_mode: bool = Field(True, description="是否异步处理")


class HookSaveResponse(BaseModel):
    """Hook 保存响应"""
    success: bool = Field(..., description="是否成功（异步模式始终返回 true）")
    message_id: Optional[str] = Field(None, description="消息 ID")
    conversation_id: str = Field(..., description="对话 ID")
    async_mode: bool = Field(..., description="是否异步模式")
    estimated_processing_time_ms: Optional[int] = Field(None, description="预计处理时间（毫秒）")


class HookStatsResponse(BaseModel):
    """Hook 统计响应"""
    retrieve_triggered: int = Field(0, description="检索触发次数")
    retrieve_success: int = Field(0, description="检索成功次数")
    retrieve_failed: int = Field(0, description="检索失败次数")
    save_triggered: int = Field(0, description="保存触发次数")
    save_success: int = Field(0, description="保存成功次数")
    save_skipped: int = Field(0, description="保存跳过次数")
    current_hook_depth: int = Field(0, description="当前 Hook 深度")
    total_hook_chains: int = Field(0, description="总 Hook 链数")
    uptime_seconds: float = Field(0, description="运行时间（秒）")


class HookConfigRequest(BaseModel):
    """Hook 配置请求"""
    auto_retrieve: Optional[bool] = None
    auto_save: Optional[bool] = None
    save_threshold: Optional[int] = Field(None, ge=1, le=100)
    retrieve_top_k: Optional[int] = Field(None, ge=1, le=50)
    max_hook_depth: Optional[int] = Field(None, ge=1, le=10)
    hook_timeout: Optional[float] = Field(None, ge=0.1, le=60.0)


class HookConfigResponse(BaseModel):
    """Hook 配置响应"""
    auto_retrieve: bool
    auto_save: bool
    save_threshold: int
    retrieve_top_k: int
    max_hook_depth: int
    hook_timeout: float
    inject_mode: str
    skip_short_messages: bool
    min_message_length: int


# ========== Hook API Router ==========

class HookAPIRouter:
    """
    Hook API 路由器

    提供 Hook 专用的 API 端点，优化了性能和可靠性。
    """

    def __init__(
        self,
        memory_hook=None,
        retrieval_service=None,
        indexing_service=None
    ):
        """
        初始化 Hook API 路由器

        Args:
            memory_hook: MemoryHook 实例
            retrieval_service: 检索服务
            indexing_service: 索引服务
        """
        self.memory_hook = memory_hook
        self.retrieval_service = retrieval_service
        self.indexing_service = indexing_service

        # 统计信息
        self._stats = {
            "retrieve_triggered": 0,
            "retrieve_success": 0,
            "retrieve_failed": 0,
            "save_triggered": 0,
            "save_success": 0,
            "save_skipped": 0,
            "total_hook_chains": 0,
            "start_time": datetime.now().timestamp()
        }

        # 缓存（简单的内存缓存）
        self._cache: Dict[str, tuple] = {}  # {query: (result, timestamp)}
        self._cache_ttl = 300  # 缓存 5 分钟

        self.router = APIRouter(prefix="/api/hooks", tags=["hooks"])
        self._setup_routes()

    def _setup_routes(self):
        """设置路由"""

        @self.router.post("/retrieve", response_model=HookRetrieveResponse)
        async def retrieve(request: HookRetrieveRequest):
            """
            Hook 专用检索 API

            特点：
            - 快速响应（目标 < 500ms）
            - 支持缓存
            - 简化的返回格式
            """
            import time
            start_time = time.time()

            self._stats["retrieve_triggered"] += 1

            try:
                # 检查缓存
                cache_key = f"{request.conversation_id}:{request.message[:100]}"
                cached_result = self._get_from_cache(cache_key)

                if cached_result is not None:
                    logger.debug(f"[HookAPI] 缓存命中: {cache_key}")
                    execution_time = int((time.time() - start_time) * 1000)
                    self._stats["retrieve_success"] += 1

                    return HookRetrieveResponse(
                        success=True,
                        context=cached_result,
                        results_count=1,
                        execution_time_ms=execution_time,
                        from_cache=True
                    )

                # 执行检索
                if self.memory_hook:
                    context = await self.memory_hook.on_user_prompt(
                        conversation_id=request.conversation_id,
                        user_message=request.message,
                        metadata={"top_k": request.top_k, "score_threshold": request.score_threshold}
                    )
                elif self.retrieval_service:
                    results = await self.retrieval_service.retrieve(
                        query=request.message,
                        conversation_id=request.conversation_id,
                        top_k=request.top_k,
                        score_threshold=request.score_threshold
                    )

                    # 构建上下文
                    if results:
                        context_parts = [
                            f"[记忆 {i+1}] {r.get('content', '')[:200]}..."
                            for i, r in enumerate(results)
                        ]
                        context = "\n".join(context_parts)
                    else:
                        context = None
                else:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="检索服务未配置"
                    )

                execution_time = int((time.time() - start_time) * 1000)

                if context:
                    # 缓存结果
                    self._set_cache(cache_key, context)
                    self._stats["retrieve_success"] += 1

                    return HookRetrieveResponse(
                        success=True,
                        context=context,
                        results_count=1,
                        execution_time_ms=execution_time,
                        from_cache=False
                    )
                else:
                    return HookRetrieveResponse(
                        success=True,
                        context=None,
                        results_count=0,
                        execution_time_ms=execution_time,
                        from_cache=False
                    )

            except asyncio.TimeoutError:
                self._stats["retrieve_failed"] += 1
                logger.error(f"[HookAPI] 检索超时: {request.conversation_id}")
                return HookRetrieveResponse(
                    success=False,
                    context=None,
                    results_count=0,
                    execution_time_ms=int((time.time() - start_time) * 1000)
                )

            except Exception as e:
                self._stats["retrieve_failed"] += 1
                logger.error(f"[HookAPI] 检索失败: {e}", exc_info=True)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"检索失败: {str(e)}"
                )

        @self.router.post("/save", response_model=HookSaveResponse, status_code=status.HTTP_202_ACCEPTED)
        async def save(request: HookSaveRequest, background_tasks: BackgroundTasks):
            """
            Hook 专用保存 API

            特点：
            - 异步处理（默认）
            - 快速返回（202 Accepted）
            - 失败不阻塞主流程
            """
            self._stats["save_triggered"] += 1

            try:
                if request.async_mode:
                    # 异步模式：立即返回，后台处理
                    if self.memory_hook:
                        background_tasks.add_task(
                            self._async_save_with_hook,
                            request.conversation_id,
                            request.user_message,
                            request.agent_response,
                            request.metadata
                        )
                    elif self.indexing_service:
                        background_tasks.add_task(
                            self._async_save_direct,
                            request.conversation_id,
                            request.user_message,
                            request.agent_response,
                            request.metadata
                        )

                    return HookSaveResponse(
                        success=True,
                        conversation_id=request.conversation_id,
                        async_mode=True,
                        estimated_processing_time_ms=500
                    )
                else:
                    # 同步模式：等待处理完成
                    start_time = asyncio.get_event_loop().time()

                    if self.memory_hook:
                        await self.memory_hook.on_agent_response(
                            conversation_id=request.conversation_id,
                            user_message=request.user_message,
                            agent_response=request.agent_response,
                            metadata=request.metadata
                        )
                    elif self.indexing_service:
                        await self.indexing_service.index_conversation([{
                            "conversation_id": request.conversation_id,
                            "user_message": request.user_message,
                            "agent_response": request.agent_response,
                            "metadata": request.metadata
                        }])

                    execution_time = int((asyncio.get_event_loop().time() - start_time) * 1000)
                    self._stats["save_success"] += 1

                    return HookSaveResponse(
                        success=True,
                        message_id=f"{request.conversation_id}_{int(asyncio.get_event_loop().time())}",
                        conversation_id=request.conversation_id,
                        async_mode=False,
                        estimated_processing_time_ms=execution_time
                    )

            except Exception as e:
                logger.error(f"[HookAPI] 保存失败: {e}", exc_info=True)
                # 保存失败不应返回错误，因为 Hook 不应该阻塞主流程
                return HookSaveResponse(
                    success=False,
                    conversation_id=request.conversation_id,
                    async_mode=request.async_mode
                )

        @self.router.get("/stats", response_model=HookStatsResponse)
        async def get_stats():
            """获取 Hook 统计信息"""
            from ..hooks import HookGuard

            uptime = datetime.now().timestamp() - self._stats["start_time"]

            return HookStatsResponse(
                retrieve_triggered=self._stats["retrieve_triggered"],
                retrieve_success=self._stats["retrieve_success"],
                retrieve_failed=self._stats["retrieve_failed"],
                save_triggered=self._stats["save_triggered"],
                save_success=self._stats["save_success"],
                save_skipped=self._stats["save_skipped"],
                current_hook_depth=HookGuard.get_hook_depth(),
                total_hook_chains=self._stats["total_hook_chains"],
                uptime_seconds=uptime
            )

        @self.router.post("/config", response_model=HookConfigResponse)
        async def update_config(request: HookConfigRequest):
            """更新 Hook 配置"""
            if self.memory_hook:
                # 只更新提供的字段
                update_data = request.model_dump(exclude_unset=True)
                self.memory_hook.update_config(**update_data)

            # 返回当前配置
            return self._get_current_config()

        @self.router.get("/config", response_model=HookConfigResponse)
        async def get_config():
            """获取当前 Hook 配置"""
            return self._get_current_config()

        @self.router.post("/reset-stats")
        async def reset_stats():
            """重置统计信息"""
            self._stats = {
                "retrieve_triggered": 0,
                "retrieve_success": 0,
                "retrieve_failed": 0,
                "save_triggered": 0,
                "save_success": 0,
                "save_skipped": 0,
                "total_hook_chains": 0,
                "start_time": datetime.now().timestamp()
            }

            if self.memory_hook:
                self.memory_hook.reset_stats()

            return {"message": "统计信息已重置"}

        @self.router.post("/cache/clear")
        async def clear_cache():
            """清空缓存"""
            self._cache.clear()
            return {"message": "缓存已清空"}

    def _get_from_cache(self, key: str) -> Optional[str]:
        """从缓存获取"""
        if key in self._cache:
            result, timestamp = self._cache[key]
            if datetime.now().timestamp() - timestamp < self._cache_ttl:
                return result
            else:
                del self._cache[key]
        return None

    def _set_cache(self, key: str, value: str):
        """设置缓存"""
        self._cache[key] = (value, datetime.now().timestamp())

        # 限制缓存大小
        if len(self._cache) > 1000:
            # 删除最旧的 10%
            sorted_items = sorted(self._cache.items(), key=lambda x: x[1][1])
            for key, _ in sorted_items[:100]:
                del self._cache[key]

    async def _async_save_with_hook(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str,
        metadata: Dict[str, Any]
    ):
        """异步保存（使用 Hook）"""
        try:
            await self.memory_hook.on_agent_response(
                conversation_id=conversation_id,
                user_message=user_message,
                agent_response=agent_response,
                metadata=metadata
            )
            self._stats["save_success"] += 1
        except Exception as e:
            self._stats["save_failed"] = self._stats.get("save_failed", 0) + 1
            logger.error(f"[HookAPI] 异步保存失败: {e}", exc_info=True)

    async def _async_save_direct(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str,
        metadata: Dict[str, Any]
    ):
        """异步保存（直接使用索引服务）"""
        try:
            await self.indexing_service.index_conversation([{
                "conversation_id": conversation_id,
                "user_message": user_message,
                "agent_response": agent_response,
                "metadata": {
                    **metadata,
                    "timestamp": datetime.now().isoformat()
                }
            }])
            self._stats["save_success"] += 1
        except Exception as e:
            self._stats["save_failed"] = self._stats.get("save_failed", 0) + 1
            logger.error(f"[HookAPI] 异步保存失败: {e}", exc_info=True)

    def _get_current_config(self) -> HookConfigResponse:
        """获取当前配置"""
        if self.memory_hook:
            config = self.memory_hook.config
            return HookConfigResponse(
                auto_retrieve=config.auto_retrieve,
                auto_save=config.auto_save,
                save_threshold=config.save_threshold,
                retrieve_top_k=config.retrieve_top_k,
                max_hook_depth=config.max_hook_depth,
                hook_timeout=config.hook_timeout,
                inject_mode=config.inject_mode,
                skip_short_messages=config.skip_short_messages,
                min_message_length=config.min_message_length
            )
        else:
            # 默认配置
            return HookConfigResponse(
                auto_retrieve=True,
                auto_save=True,
                save_threshold=3,
                retrieve_top_k=5,
                max_hook_depth=2,
                hook_timeout=5.0,
                inject_mode="system",
                skip_short_messages=True,
                min_message_length=10
            )


# 便捷函数

def create_hook_api_router(
    memory_hook=None,
    retrieval_service=None,
    indexing_service=None
) -> APIRouter:
    """
    创建 Hook API 路由器

    Args:
        memory_hook: MemoryHook 实例
        retrieval_service: 检索服务
        indexing_service: 索引服务

    Returns:
        FastAPI 路由器实例
    """
    hook_api = HookAPIRouter(memory_hook, retrieval_service, indexing_service)
    return hook_api.router
