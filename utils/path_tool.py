import os


def get_absolute_path(file_path):
    """
    根据传入的文件路径得到其绝对路径
    """
    return os.path.join(get_project_root(),file_path)


def get_project_root():
    """
    获取项目根目录
    
    Args:
        current_file (str): 当前文件的路径（通常使用__file__）
        
    Returns:
        str: 项目根目录的绝对路径
    """
    # 获取当前文件的目录（通常是utils目录）
    utils_dir = os.path.dirname(os.path.abspath(__file__))
    # 返回上一级目录作为项目根目录
    project_root = os.path.dirname(utils_dir)
    return project_root

if __name__ == '__main__':
    print(get_project_root())
    print(get_absolute_path(__file__))