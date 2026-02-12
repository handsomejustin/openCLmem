"""
测试全局记忆功能

测试场景：
1. 用户在对话 A 中告诉名字
2. 用户使用 /clear（模拟新对话 B）
3. 用户问"我叫什么名字？"
4. 验证系统能从全局记忆中检索到名字
"""
import sys
import io

# 设置标准输出为 UTF-8 编码
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.app import Application
from src.domain.services.entity_extractor import EntityExtractor


async def test_entity_extractor():
    """测试实体提取器"""
    print("=" * 50)
    print("测试 1: 实体提取器")
    print("=" * 50)

    extractor = EntityExtractor()

    # 测试用例
    test_cases = [
        ("我叫张三，很高兴认识你", "你好张三！"),
        ("我的名字是李四", "好的李四"),
        ("我喜欢深色主题", "记住了"),
        ("我邮箱是 test@example.com", "收到"),
        ("我叫什么？", "我不知道"),  # 这不应该被提取
    ]

    for user_msg, agent_msg in test_cases:
        entities = extractor.extract_entities(user_msg, agent_msg)
        is_global = extractor.is_global_memory(entities)
        tags = extractor.get_global_memory_tags(entities)
        print(f"\n用户: {user_msg}")
        print(f"助手: {agent_msg}")
        print(f"提取实体: {[f'{e.entity_type}={e.value}' for e in entities]}")
        print(f"全局记忆: {is_global}")
        print(f"标签: {tags}")


async def test_retrieval_with_global():
    """测试带全局记忆的检索"""
    print("\n" + "=" * 50)
    print("测试 2: 全局记忆检索")
    print("=" * 50)

    app = Application("config/default.yaml")
    await app.initialize()

    retrieval_service = app.get_retrieval_service()
    indexing_service = app.get_indexing_service()

    # 清空现有记忆
    print("\n清空现有记忆...")
    vector_db = app.container.vector_database()
    results = vector_db._collection.get()
    if results.get("ids"):
        await vector_db.delete(results["ids"])
        print(f"已删除 {len(results['ids'])} 条记忆")

    # 模拟对话 A：用户告诉名字
    print("\n--- 对话 A ---")
    conversation_a = "conv_a_12345"
    user_message_a = "我叫王五，是一名软件工程师"
    agent_response_a = "你好王五！很高兴认识你。"

    # 索引对话 A（标记为全局记忆）
    await indexing_service.index_conversation([{
        "conversation_id": conversation_a,
        "user_message": user_message_a,
        "agent_response": agent_response_a,
        "is_global": True,  # 手动标记为全局记忆
        "metadata": {"is_global": True, "global_tags": ["用户名字:王五"]}
    }])
    print(f"已索引对话 A: {user_message_a}")

    # 验证记忆已保存
    all_docs = vector_db._collection.get()
    print(f"当前向量库中有 {len(all_docs['ids'])} 条记忆")

    # 模拟对话 B（/clear 后的新对话）
    print("\n--- 对话 B (模拟 /clear) ---")
    conversation_b = "conv_b_67890"

    # 使用新对话 ID 检索（只检索当前对话的记忆）
    print(f"\n检索当前对话 ({conversation_b}) 的记忆...")
    current_only = await retrieval_service.retrieve(
        query="我叫什么名字",
        conversation_id=conversation_b,
        top_k=5
    )
    print(f"当前对话记忆: {len(current_only)} 条")

    # 使用新对话 ID 检索全局记忆
    print(f"\n检索全局记忆...")
    global_results = await retrieval_service.retrieve_with_global(
        query="我叫什么名字",
        conversation_id=conversation_b,
        top_k=5
    )
    print(f"全局记忆检索: {len(global_results)} 条")

    if global_results:
        print("\n检索到的记忆:")
        for i, result in enumerate(global_results, 1):
            print(f"  {i}. [{result['source']}] {result['content'][:50]}... (相关度: {result['score']:.2f})")

    # 检查是否找到了名字信息
    found_name = False
    for result in global_results:
        if "王五" in result['content']:
            found_name = True
            print(f"\n✓ 成功！从全局记忆中找到了用户名字：王五")
            break

    if not found_name:
        print("\n✗ 失败！未能从全局记忆中找到用户名字")

    await app.shutdown()

    return found_name


async def test_integration():
    """完整集成测试"""
    print("\n" + "=" * 50)
    print("测试 3: 完整集成测试（带实体提取）")
    print("=" * 50)

    app = Application("config/default.yaml")
    await app.initialize()

    memory_hook = app.get_memory_hook()

    # 清空现有记忆
    vector_db = app.container.vector_database()
    results = vector_db._collection.get()
    if results.get("ids"):
        await vector_db.delete(results["ids"])

    # 模拟对话流程
    print("\n--- 对话流程 ---")

    # 需要至少 3 条消息才能触发保存 (save_threshold=3)
    messages = [
        ("我叫赵六", "你好赵六！"),
        ("我喜欢编程", "编程很有趣"),
        ("我的邮箱是 zhao@example.com", "记住了")
    ]

    for user_msg, agent_msg in messages:
        print(f"\n用户: {user_msg}")
        print(f"助手: {agent_msg}")

        await memory_hook.on_agent_response(
            conversation_id="test_conv_1",
            user_message=user_msg,
            agent_response=agent_msg
        )

    # 查看保存的记忆
    all_docs = vector_db._collection.get()
    print(f"\n已保存 {len(all_docs['ids'])} 条记忆")

    # 检查是否有全局记忆标记
    has_global = False
    for metadata in all_docs.get("metadatas", []):
        if metadata.get("is_global"):
            has_global = True
            print(f"✓ 检测到全局记忆标记")
            print(f"  标签: {metadata.get('global_tags', [])}")
            break

    if not has_global:
        print("✗ 未检测到全局记忆标记")

    # 测试检索
    retrieval_service = app.get_retrieval_service()
    results = await retrieval_service.retrieve_with_global(
        query="我叫什么名字",
        conversation_id="new_conv_2",
        top_k=5
    )

    print(f"\n在新的对话中检索，找到 {len(results)} 条结果")
    for r in results:
        print(f"  - {r['content'][:50]}...")

    await app.shutdown()

    return has_global and len(results) > 0


async def main():
    """主函数"""
    print("OpenCLMem 全局记忆测试")
    print("=" * 50)

    try:
        # 测试 1: 实体提取器
        await test_entity_extractor()

        # 测试 2: 全局记忆检索
        test2_passed = await test_retrieval_with_global()

        # 测试 3: 完整集成测试
        test3_passed = await test_integration()

        print("\n" + "=" * 50)
        print("测试结果:")
        print(f"  测试 2 (全局记忆检索): {'通过 ✓' if test2_passed else '失败 ✗'}")
        print(f"  测试 3 (完整集成测试): {'通过 ✓' if test3_passed else '失败 ✗'}")
        print("=" * 50)

    except Exception as e:
        print(f"\n测试出错: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
