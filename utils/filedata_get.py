import os,hashlib
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_core.documents import Document

def get_file_md5_hex(file_path: str):
    """
    获取文件的md5的十六进制字符串
    
    :param filepath: 文件路径
    :return: 文件的MD5十六进制字符串（失败时返回None）
    """
    if not os.path.exists(file_path):
        print(f"[md5计算]文件{file_path}不存在")
        return None

    if not os.path.isfile(file_path):
        print(f"[md5计算]路径{file_path}不是文件")
        return None

    md5_obj = hashlib.md5()
    chunk_size = 4096  # 4KB分片，避免文件过大爆内存
    try:
        with open(file_path, "rb") as f:  # 必须二进制读取
            while chunk := f.read(chunk_size):
                md5_obj.update(chunk)

        return md5_obj.hexdigest()
    except Exception as e:
        print(f"[md5计算]读取文件{file_path}出错: {e}")
        return None
    
def listdir_with_allowed_type(path: str, allowed_types: tuple[str]):
    files = []

    if not os.path.isdir(path):
        print(f"[listdir_with_allowed_type] {path} 不是文件夹")
        return []

    for f in os.listdir(path):
        if f.endswith(allowed_types):
            files.append(os.path.join(path, f))
    
    return files

def pdf_loader(filepath: str, passwd=None) -> list[Document]:
    """
    加载PDF文件，返回Document列表
    """
    try:
        return PyPDFLoader(filepath, password=passwd).load()
    except Exception as e:
        print(f"[PDF加载异常] {filepath} 加载失败：{e}")
        return []


def txt_loader(filepath: str) -> list[Document]:
    """
    加载TXT文件，返回Document列表
    【修复：编码兼容 + 空文件不报错】
    """
    try:
        # 优先 utf-8
        loader = TextLoader(filepath, encoding="utf-8")
        return loader.load()
    except:
        try:
            # Windows 中文兼容 gbk
            loader = TextLoader(filepath, encoding="gbk")
            return loader.load()
        except Exception as e:
            print(f"[TXT加载异常] {filepath} 加载失败：{e}")
            return []