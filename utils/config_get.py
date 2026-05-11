from utils.path_tool import get_absolute_path
import yaml

def load_rag_config(config_path:str=get_absolute_path("config/rag.yaml")):
    with open (config_path,"r",encoding="utf-8") as f:
        return yaml.load(f,Loader=yaml.FullLoader)

def load_prompts_config(config_path:str=get_absolute_path("config/prompts.yaml")):
    with open (config_path,"r",encoding="utf-8") as f:
        return yaml.load(f,Loader=yaml.FullLoader)
    
def load_chroma_config(config_path:str=get_absolute_path("config/chroma.yaml")):
    with open (config_path,"r",encoding="utf-8") as f:
        return yaml.load(f,Loader=yaml.FullLoader)
    
def load_agent_config(config_path:str=get_absolute_path("config/agent.yaml")):
    with open (config_path,"r",encoding="utf-8") as f:
        return yaml.load(f,Loader=yaml.FullLoader)

def load_context_store_config(config_path:str=get_absolute_path("config/context_store.yaml")):
    with open (config_path,"r",encoding="utf-8") as f:
        return yaml.load(f,Loader=yaml.FullLoader)
    
rag_conf=load_rag_config()
prompts_conf=load_prompts_config()
chroma_conf=load_chroma_config()
agent_conf=load_agent_config()
context_store_conf=load_context_store_config()