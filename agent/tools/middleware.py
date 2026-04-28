from typing import Callable, Any
from langchain.agents.middleware import wrap_tool_call, dynamic_prompt
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.types import Command
from utils.prompts_load import load_report_prompt, load_main_prompt

@wrap_tool_call
def monitor_tool(
    # 请求的数据封装
    request: ToolCallRequest,
    # 执行的函数本身
    handler: Callable[[ToolCallRequest], ToolMessage | Command],
) -> ToolMessage | Command:
    # 工具执行的监控
    print(f"[tool monitor] 执行工具: {request.tool_call['name']}")
    print(f"[tool monitor] 传入参数: {request.tool_call['args']}")

    try:
        result = handler(request)
        print(f"[tool monitor] 工具{request.tool_call['name']}调用成功")
        if request.tool_call["name"] == "fill_context_for_report":
            request.runtime.context["report"]=True
        return result
    except Exception as e:
        print(f"工具{request.tool_call['name']}调用失败，原因: {str(e)}")
        raise e
    
@dynamic_prompt
def report_prompt_switch(request: Any):
    is_report = request.runtime.context.get("report", False)
    if is_report:
        return load_report_prompt()
    return load_main_prompt()