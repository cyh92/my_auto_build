import argparse
import base64
import json
import os
import sys
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad


def aes_encrypt(plaintext: str, openid: str) -> str:
    """对应 CryptoJS: AES.AES_encrypt(info, OpenId)"""
    key = openid.encode("utf-8")
    if len(key) != 32:
        raise ValueError(f"OpenId 长度必须为 32 字节，当前为 {len(key)}")
    iv = bytes(16)
    cipher = AES.new(key, AES.MODE_CBC, iv)
    encrypted = cipher.encrypt(pad(plaintext.encode("utf-8"), AES.block_size, style="pkcs7"))
    return base64.b64encode(encrypted).decode("utf-8")


def parse_nodes(info_input: str) -> list[tuple[str, str]]:
    """
    解析多节点输入，统一拆分为单节点 [(key, value), ...]
    支持：单节点 dict / 数组 list / 键值字典
    """
    data = json.loads(info_input)
    nodes = []

    if isinstance(data, dict):
        if "key" in data and "value" in data:
            nodes.append((str(data["key"]), data["value"]))
        else:
            for k, v in data.items():
                nodes.append((str(k), v))
    elif isinstance(data, list):
        for item in data:
            if not isinstance(item, dict) or "key" not in item or "value" not in item:
                raise ValueError(f"数组元素格式错误: {item}")
            nodes.append((str(item["key"]), item["value"]))
    else:
        raise ValueError("info 必须是 JSON 对象或数组")

    if not nodes:
        raise ValueError("未解析到任何节点")
    return nodes


def update_single_node(software_id: str, key: str, value, openid: str) -> dict:
    """仅传 softwareId 和加密后的 info"""
    node = {"key": key, "value": str(value)}
    info_json = json.dumps(node, ensure_ascii=False, separators=(",", ":"))
    encrypted_info = aes_encrypt(info_json, openid)

    url = "https://api.2018k.cn/v3/updateCloudVariables"
    params = {
        "softwareId": software_id,  # 原值直接传入
        "info": encrypted_info,     # 加密后的值
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="更新云变量")
    parser.add_argument("--softwareId", dest="softwareId", required=False, help="软件 ID")
    parser.add_argument("--info", dest="info", required=False, help="单节点或多节点 JSON")
    args = parser.parse_args()

    # softwareId 优先命令行，其次 secrets 注入的环境变量（原值不加密）
    software_id = args.softwareId or os.environ.get("softwareId", "")
    info_input = args.info or os.environ.get("info", "")
    openid = os.environ.get("OPENID", "")

    if not software_id:
        sys.exit("错误：未提供 softwareId")
    if not info_input:
        sys.exit("错误：未提供 info")
    if not openid:
        sys.exit("错误：未提供 OPENID 环境变量")

    nodes = parse_nodes(info_input)

    for i, (key, value) in enumerate(nodes, 1):
        print(f"[{i}/{len(nodes)}] 更新 {key} = {value}")
        try:
            res = update_single_node(software_id, key, value, openid)
            print(f"    -> 成功: {json.dumps(res, ensure_ascii=False)}")
        except Exception as e:
            print(f"    -> 失败: {e}")
            sys.exit(1)

    print(f"\n全部 {len(nodes)} 个节点更新完成")


if __name__ == "__main__":
    main()
