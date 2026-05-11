from utils.config_get import prompts_conf
from utils.path_tool import get_absolute_path
def load_main_prompt():
    try:
        main_prompt_path=get_absolute_path (prompts_conf["main_prompt_path"])
    except KeyError as e:
        print (f"config配置项没有main_prompt{str(e)}")
        raise e
    try:
        return open (main_prompt_path,"r",encoding="utf-8").read ()
    except Exception as e:
        print (f"加载主提示词失败{str(e)}")
        raise e

def load_rag_prompt():
    try:
        rag_prompt_path=get_absolute_path (prompts_conf["rag_prompt_path"])
    except KeyError as e:
        print (f"config配置项没有rag_prompt{str(e)}")
        raise e
    try:
        return open (rag_prompt_path,"r",encoding="utf-8").read ()
    except Exception as e:
        print (f"加载rag提示词失败{str(e)}")
        raise e
    
def load_report_prompt():
    try:
        report_prompt_path=get_absolute_path (prompts_conf["report_prompt_path"])
    except KeyError as e:
        print (f"config配置项没有report_prompt{str(e)}")
        raise e
    try:
        return open (report_prompt_path,"r",encoding="utf-8").read ()
    except Exception as e:
        print (f"加载报告提示词失败{str(e)}")
        raise e

def load_summary_prompt():
    try:
        summary_prompt_path=get_absolute_path (prompts_conf["summary_prompt_path"])
    except KeyError as e:
        print (f"config配置项没有summary_prompt_path{str(e)}")
        raise e
    try:
        return open (summary_prompt_path,"r",encoding="utf-8").read ()
    except Exception as e:
        print (f"加载总结提示词失败{str(e)}")
        raise e