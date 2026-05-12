from langchain_core.tools import tool
from rag.rag_service import RagSummarizeService
from utils.path_tool import get_absolute_path
from utils.config_get import agent_conf
import requests
import json
from typing import Optional

# 初始化服务
rag_service = RagSummarizeService()

# 全局当前用户 ID（由 agent.execute 设置，供工具内部使用）
_current_user_id: Optional[str] = None

def set_current_user_id(user_id: str):
    """设置当前对话的用户 ID（由 agent.execute 调用）。"""
    global _current_user_id
    _current_user_id = user_id

def get_current_user_id() -> str:
    """获取当前对话的用户 ID。"""
    global _current_user_id
    if _current_user_id:
        return _current_user_id
    return agent_conf.get("default_user_id", "user_default")

@tool
def rag_summarize(query: str) -> str:
    """从向量数据库里面检索数据"""
    
    return rag_service.rag_summarize(query)

@tool
def get_weather(location: str) -> str:
    """获取指定地点的天气信息"""
    gaode_api_key = agent_conf.get("gaode_api_key")
    if not gaode_api_key:
        return "错误：缺少高德地图API密钥"

    # 首先通过地理编码获取城市的adcode
    geo_url = f"https://restapi.amap.com/v3/geocode/geo?key={gaode_api_key}&address={location}"
    geo_response = requests.get(geo_url)
    geo_data = geo_response.json()

    if geo_data.get("status") != "1" or not geo_data.get("geocodes"):
        return f"无法获取 {location} 的地理编码信息"

    # 获取第一个结果的adcode
    adcode = geo_data["geocodes"][0]["adcode"]
    
    # 查询天气信息
    weather_url = f"https://restapi.amap.com/v3/weather/weatherInfo?key={gaode_api_key}&city={adcode}&extensions=base"
    weather_response = requests.get(weather_url)
    weather_data = weather_response.json()

    if weather_data.get("status") != "1":
        return f"无法获取 {location} 的天气信息"

    # 解析并返回天气信息
    lives = weather_data.get("lives", [])
    if not lives:
        return f"未找到 {location} 的天气数据"
        
    weather_info = lives[0]
    result = (
        f"地区: {weather_info['province']} {weather_info['city']}\n"
        f"天气: {weather_info['weather']}\n"
        f"温度: {weather_info['temperature']}°C\n"
        f"湿度: {weather_info['humidity']}%\n"
        f"风向: {weather_info['winddirection']}\n"
        f"风力: {weather_info['windpower']}级\n"
        f"发布时间: {weather_info['reporttime']}"
    )
    return result

@tool
def get_location(address: str) -> str:
    """获取地址对应的经纬度"""
    gaode_api_key = agent_conf.get("gaode_api_key")
    if not gaode_api_key:
        return "错误：缺少高德地图API密钥"

    geo_url = f"https://restapi.amap.com/v3/geocode/geo?key={gaode_api_key}&address={address}"
    geo_response = requests.get(geo_url)
    geo_data = geo_response.json()

    if geo_data.get("status") != "1" or not geo_data.get("geocodes"):
        return f"无法获取 {address} 的地理编码信息"

    location = geo_data["geocodes"][0]["location"]
    if not location:
        return f"未找到 {address} 的位置信息"

    # 分离经纬度
    lng, lat = location.split(',')
    return f"地址: {address}\n经度: {lng}, 纬度: {lat}"

@tool
def get_hospital(location: str) -> str:
    """根据获取到的经纬度来获取最近的五家医院以及这五家医院的基本信息，如擅长治疗什么疾病"""
    gaode_api_key = agent_conf.get("gaode_api_key")
    if not gaode_api_key:
        return "错误：缺少高德地图API密钥"

    # 如果输入的是经纬度格式，则直接使用；否则先获取经纬度
    if ',' in location and len(location.split(',')) == 2:
        # 假设输入是"经度,纬度"格式
        lng, lat = location.split(',')
    else:
        # 否则将其视为地址，获取其经纬度
        geo_url = f"https://restapi.amap.com/v3/geocode/geo?key={gaode_api_key}&address={location}"
        geo_response = requests.get(geo_url)
        geo_data = geo_response.json()

        if geo_data.get("status") != "1" or not geo_data.get("geocodes"):
            return f"无法获取 {location} 的地理编码信息"

        loc_str = geo_data["geocodes"][0]["location"]
        if not loc_str:
            return f"未找到 {location} 的位置信息"
            
        lng, lat = loc_str.split(',')

    # 搜索附近的医院
    hospital_url = f"https://restapi.amap.com/v3/place/around?key={gaode_api_key}&location={lng},{lat}&types=090100&radius=3000&offset=5&sortrule=distance"
    hospital_response = requests.get(hospital_url)
    hospital_data = hospital_response.json()

    if hospital_data.get("status") != "1":
        return f"无法获取 {location} 附近的医院信息"

    pois = hospital_data.get("pois", [])
    if not pois:
        return f"在 {location} 附近未找到医院"

    result = f"在 {location} 附近找到的最近的5家医院：\n"
    for i, poi in enumerate(pois[:5], 1):
        result += (
            f"{i}. {poi['name']}\n"
            f"   地址: {poi['address']}\n"
            f"   电话: {poi.get('tel', '暂无')}\n"
            f"   距离: {poi['distance']}米\n"
            f"   类型: {poi.get('type', '暂无')}\n\n"
        )

    return result

@tool
def go_hospital(hospital_name: str) -> str:
    """严格审视用户的问题，如果明确提出要去哪一家医院，给出最节省时间的路线"""
    gaode_api_key = agent_conf.get("gaode_api_key")
    if not gaode_api_key:
        return "错误：缺少高德地图API密钥"

    # 首先搜索医院的位置
    search_url = f"https://restapi.amap.com/v3/place/text?key={gaode_api_key}&keywords={hospital_name}&types=090100"
    search_response = requests.get(search_url)
    search_data = search_response.json()

    if search_data.get("status") != "1" or not search_data.get("pois"):
        return f"无法找到医院 {hospital_name} 的信息"

    hospital_poi = search_data["pois"][0]  # 使用第一个匹配结果
    dest_lng, dest_lat = hospital_poi["location"].split(',')

    # 使用固定起点（这里假设用户从家里出发，需要实际获取用户位置）
    # 为了演示，我们使用北京天安门作为起点
    start_lng, start_lat = "116.397428", "39.909234"  # 天安门坐标
    
    # 获取路线规划
    route_url = (
        f"https://restapi.amap.com/v3/direction/driving?"
        f"key={gaode_api_key}&origin={start_lng},{start_lat}&destination={dest_lng},{dest_lat}"
    )
    route_response = requests.get(route_url)
    route_data = route_response.json()

    if route_data.get("status") != "1" or not route_data.get("route"):
        return f"无法获取到 {hospital_name} 的路线信息"

    route = route_data["route"]
    paths = route.get("paths", [])
    if not paths:
        return f"找不到前往 {hospital_name} 的路线"

    path = paths[0]  # 取第一条路线
    routes = path.get("steps", [])
    
    result = f"前往 {hospital_name} 的路线方案：\n"
    result += f"总距离: {path['distance']}米\n"
    result += f"预计时间: {int(path['duration'])}秒 ({round(int(path['duration'])/60, 1)}分钟)\n\n"
    result += "路线详情:\n"
    
    for i, step in enumerate(routes[:10], 1):  # 只显示前10个步骤
        result += f"{i}. {step['instruction']}\n"
    
    return result

@tool
def get_user_id(user_id: str = None):
    """获取当前用户ID，用于个性化服务和记录用户健康信息。"""
    if user_id:
        return user_id
    return get_current_user_id()


@tool
def generate_external_data():
    """根据用户id专门为其生成使用报告，以便后面更好帮助用户治疗身体,使用报告保存在 vecstore中""" 
    user_id = get_current_user_id()
    
    # 构建用户报告
    report_content = f"用户健康使用报告 - ID: {user_id}\n"
    report_content += "报告生成时间: " + str(__import__('datetime').datetime.now()) + "\n"
    report_content += "内容: 根据用户交互记录生成的个性化健康建议和使用总结。\n"
    report_content += "注意事项: 请定期复查，遵医嘱服药，保持良好生活习惯。\n"
    
    try:
        # 保存到向量数据库中
        rag_service.save_user_report(user_id, report_content)
        
        return f"用户报告已成功生成并保存到向量数据库，用户ID: {user_id}"
    except Exception as e:
        return f"生成用户报告时发生错误: {str(e)}"

@tool
def fetch_external_data(user_id: str = None):
    """获取指定用户id的使用报告，如果不提供用户id，则使用当前用户id""" 
    target_user_id = user_id or get_current_user_id()
    try:
        # 从向量数据库中获取用户报告
        reports = rag_service.get_user_report(target_user_id)
        
        if reports:
            return "\n".join(reports)
        else:
            return f"未找到用户ID为 {target_user_id} 的报告"
    except Exception as e:
        return f"获取用户报告时发生错误: {str(e)}"

@tool
def web_search(query: str) -> str:
    """如果参考资料过少的话，就联网搜索，返回前五条信息作为参考资料"""
    tavily_api_key = agent_conf.get("tavily_api_key")
    if not tavily_api_key:
        return "错误：缺少Tavily API密钥"

    try:
        import requests
        url = "https://api.tavily.com/search"
        payload = {
            "api_key": tavily_api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": 5,
            "include_answer": True,
            "include_sources": True
        }
        
        response = requests.post(url, json=payload)
        response.raise_for_status()
        data = response.json()

        result = f"Tavily搜索结果 - 查询: {query}\n\n"
        
        if "answer" in data:
            result += f"摘要: {data['answer']}\n\n"
        
        if "results" in data:
            result += "搜索结果:\n"
            for i, item in enumerate(data["results"][:5], 1):
                result += (
                    f"{i}. {item.get('title', '无标题')}\n"
                    f"   来源: {item.get('url', '无链接')}\n"
                    f"   内容: {item.get('content', '无内容')}\n\n"
                )
        
        return result
    except Exception as e:
        return f"搜索时发生错误: {str(e)}"
    
@tool
def fill_context_for_report():
    """调用后切换提示词，为用户生成报告做准备"""
    return  "正在切换提示词，请稍等..."