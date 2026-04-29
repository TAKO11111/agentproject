from models.factory import chat_model
from utils.prompts_load import load_main_prompt
from langchain.agents import create_agent
from agent.tools.agent_tools import *
from agent.tools.middleware import *
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
import urllib3
urllib3.disable_warnings()

class react_agent:
    def __init__(self):
        self.agent = create_agent(
            model=chat_model,
            tools=[
                web_search,
                rag_summarize,
                go_hospital,
                get_user_id,
                get_location,
                get_weather,
                get_hospital,
                generate_external_data,
                fetch_external_data
            ],
            system_prompt=load_main_prompt(),
            middleware=[
                monitor_tool,
                report_prompt_switch
            ]
        )
    
    def execute(self, query: str, debug: bool = False):
        """Execute the agent query as a stream.

        Args:
            query: user input string
            debug: when True, print raw chunks for debugging (default False)
        """
        input_dict = {
            "messages": [
                {"role": "user", "content": query}
            ]
        }

        for chunk in self.agent.stream(input_dict, stream_mode="values", context={"report": False}):
            # optional raw chunk debug output
            if debug:
                try:
                    # keep debug output minimal and safe
                    print(repr(chunk))
                except Exception:
                    pass
            # Different langchain/langgraph versions may emit different chunk shapes.
            # Be permissive: support keys like 'agent', 'model', or a top-level 'messages'.
            part = None
            if isinstance(chunk, dict):
                if "agent" in chunk:
                    part = chunk["agent"]
                elif "model" in chunk:
                    part = chunk["model"]
                elif "messages" in chunk:
                    # normalize to expected shape
                    part = {"messages": chunk["messages"]}

            if not part:
                # nothing to read in this chunk
                continue

            messages = part.get("messages") or []
            if not messages:
                continue

            msg = messages[-1]
            # msg may be an object with .content or a dict with 'content'
            content = None
            try:
                if hasattr(msg, "content"):
                    content = msg.content
                elif isinstance(msg, dict) and "content" in msg:
                    content = msg["content"]
            except Exception:
                # be defensive: skip malformed message
                content = None

            if content:
                yield str(content).strip()

if __name__ == "__main__":
    agent = react_agent()
    for chunk in agent.execute("我是user_default，给我取出我的使用报告\n"):
        print(chunk, end="", flush=True)