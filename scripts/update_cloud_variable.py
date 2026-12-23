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
    解析多节点输入，统一转为 [(key, value), ...]
    支持格式：
      1. 单节点: {"key":"k","value":"v"}
      2. 数组:   [{"key":"k1","value":"v1"}, {"key":"k2","value":"v2"}]
      3. 字典:   {"k1":"v1", "k2":"v2"}
    """
    data = json.loads(info_input)

    nodes = []
    if isinstance(data, dict):
        if "key" in data and "value" in data:
            # 单节点格式
            nodes.append((str(data["key"]), data["value"]))
        else:
            # 键值字典格式
            for k, v in data.items():
                nodes.append((str(k), v))
    elif isinstance(data, list):
        for item in data:
            if not isinstance(item, dict) or "key" not in item or "value" not in item:
                raise ValueError(f"数组元素格式错误，需为 {{'key':..., 'value':...}}: {item}")
            nodes.append((str(item["key"]), item["value"]))
    else:
        raise ValueError("info 必须是 JSON 对象或数组")

    if not nodes:
        raise ValueError("未解析到任何节点")
    return nodes


def update_single_node(software_id: str, key: str, value, openid: str) -> dict:
    """加密单个节点并调用接口"""
    # 统一转字符串并生成紧凑单节点 JSON
    node = {"key": key, "value": str(value)}
    info_json = json.dumps(node, ensure_ascii=False, separators=(",", ":"))
    encrypted_info = aes_encrypt(info_json, openid)

    url = "https://api.2018k.cn/v3/updateCloudVariables"
    params = {
        "softwareId": software_id,
        "info": encrypted_info,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="批量更新云变量（自动拆分为单节点调用）")
    parser.add_argument("--softwareId", required=False, help="软件 ID")
    parser.add_argument("--info", required=False, help='单节点或多个节点的 JSON')
    args = parser.parse_args()

    software_id = args.softwareId or os.environ.get("SOFTWARE_ID", "")
    info_input = args.info or os.environ.get("INFO", "")
    openid = os.environ.get("OPENID", "")

    if not software_id:
        sys.exit("错误：未提供 softwareId")
    if not info_input:
        sys.exit("错误：未提供 info")
    if not openid:
        sys.exit("错误：未提供 OPENID 环境变量")

    nodes = parse_nodes(info_input)
    results = []

    print(f"共解析到 {len(nodes)} 个节点：")
    for i, (key, value) in enumerate(nodes, 1):
        print(f"[{i}/{len(nodes)}] 更新 {key} = {value}")
        try:
            res = update_single_node(software_id, key, value, openid)
            results.append({"key": key, "status": "ok", "response": res})
            print(f"    -> 成功: {json.dumps(res, ensure_ascii=False)}")
        except Exception as e:
            results.append({"key": key, "status": "error", "error": str(e)})
            print(f"    -> 失败: {e}")

    ok_count = sum(1 for r in results if r["status"] == "ok")
    print(f"\n完成：成功 {ok_count}/{len(nodes)}")
    if ok_count < len(nodes):
        # 有失败时以非零退出码结束，方便 CI 发现
        sys.exit(1)


if __name__ == "__main__":
    main()
