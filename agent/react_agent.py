from models.factory import chat_model
from utils.prompts_load import load_main_prompt
from langchain.agents import create_agent
from agent.tools.agent_tools import *
from langchain_core.messages import HumanMessage  
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
import urllib3
urllib3.disable_warnings()

class react_agent:
    def __init__(self):
        self.agent=create_agent(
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
            system_prompt=load_main_prompt()
        )
    
    def execute(self, query: str):
        input_dict = {
            "input": query,
            "chat_history": []
        }

        for chunk in self.agent.stream(input_dict):
            # 根据调试输出，chunk的键是'model'
            if isinstance(chunk, dict) and 'model' in chunk:
                model_response = chunk['model']
                if hasattr(model_response, 'content'):
                    yield model_response.content.strip()
                elif isinstance(model_response, str):
                    yield model_response.strip()
            elif isinstance(chunk, dict):
                # 如果有其他键，获取最后一个值
                last_value = list(chunk.values())[-1]
                if hasattr(last_value, 'content'):
                    yield last_value.content.strip()
                elif isinstance(last_value, str):
                    yield last_value.strip()

if __name__ == "__main__":
    agent=react_agent()
    for chunk in agent.execute("感冒要如何治疗"):
        print(chunk, end="", flush=True)