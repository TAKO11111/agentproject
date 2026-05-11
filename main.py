"""
启动入口：测试长上下文保存机制 —— 两轮对话验证 agent 是否记得用户身份。
"""
from agent.react_agent import react_agent


def main():
    # 测试用户 ID
    test_user_id = "user_test_001"

    # 初始化 agent（会自动连接 Redis + MySQL）
    print("=" * 60)
    print("初始化 agent（连接 Redis + MySQL）...")
    agent = react_agent()

    try:
        # ========== 第一轮对话：告诉 agent 我是谁 ==========
        print("=" * 60)
        print("【第 1 轮】用户自我介绍")
        print("=" * 60)

        round1_query = "你好，我叫张三，今年35岁，有高血压病史，请记住我的这些信息。"

        print(f"\n👤 用户: {round1_query}\n")
        print("🤖 助手: ", end="", flush=True)

        for chunk in agent.execute(round1_query, user_id=test_user_id):
            print(chunk, end="", flush=True)
        print("\n")

        # ========== 第二轮对话：测试 agent 是否记得 ==========
        print("=" * 60)
        print("【第 2 轮】测试 agent 是否记得用户信息")
        print("=" * 60)

        round2_query = "请问我叫什么名字？我有什么健康问题？"

        print(f"\n👤 用户: {round2_query}\n")
        print("🤖 助手: ", end="", flush=True)

        for chunk in agent.execute(round2_query, user_id=test_user_id):
            print(chunk, end="", flush=True)
        print("\n")

        # ========== 查看上下文状态 ==========
        print("=" * 60)
        print("【上下文状态检查】")
        print("=" * 60)
        rounds = agent._context_manager.get_recent_rounds(test_user_id)
        print(f"Redis 中当前对话轮数: {rounds}")
        print(f"Redis 最大轮数阈值: {agent._context_manager._max_rounds}")
        print(f"是否溢出: {agent._context_manager._redis_store.is_overflow(test_user_id)}")

        # 查看 Redis 中的对话内容
        context_text = agent._context_manager.get_context_for_agent(test_user_id)
        if context_text:
            print(f"\n--- 当前上下文内容预览（前500字）---")
            print(context_text[:500])

    finally:
        # 清理：测试完成后清除测试数据（可选，注释掉则保留）
        # agent._context_manager.clear_user_context(test_user_id)
        agent.close()
        print("\n" + "=" * 60)
        print("agent 已关闭，测试完成。")


if __name__ == "__main__":
    main()
