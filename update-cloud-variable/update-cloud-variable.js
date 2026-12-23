const axios = require("axios");
const CryptoJS = require("crypto-js");

/**
 * 与 HTML 测试页完全一致：CryptoJS.AES.encrypt(info, OpenId)
 */
function encryptInfo(plain, openid) {
  return CryptoJS.AES.encrypt(plain, openid).toString();
}

/**
 * 解析输入，支持：
 * 1. 单节点：{"key":"k","value":"v"}
 * 2. 数组：[{"key":"k1","value":"v1"}, ...]
 * 3. 键值对：{"k1":"v1","k2":"v2"}
 * 返回 [{key, value}]
 */
function parseNodes(infoInput) {
  let data;
  try {
    data = JSON.parse(infoInput);
  } catch (e) {
    throw new Error(`info 不是合法 JSON: ${e.message}\n收到: ${infoInput}`);
  }

  const nodes = [];
  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "key" in data &&
    "value" in data
  ) {
    nodes.push({ key: String(data.key), value: String(data.value) });
  } else if (Array.isArray(data)) {
    for (const item of data) {
      if (!item || typeof item !== "object" || !("key" in item) || !("value" in item)) {
        throw new Error(`数组元素格式错误: ${JSON.stringify(item)}`);
      }
      nodes.push({ key: String(item.key), value: String(item.value) });
    }
  } else if (data && typeof data === "object") {
    for (const [k, v] of Object.entries(data)) {
      nodes.push({ key: String(k), value: String(v) });
    }
  } else {
    throw new Error("info 必须是 JSON 对象或数组");
  }

  if (nodes.length === 0) throw new Error("没有可更新的节点");
  return nodes;
}

/**
 * 更新单个节点：只传 softwareId 和加密后的 info
 */
async function updateSingle(softwareId, key, value, openid) {
  // 紧凑单节点 JSON，避免多余空格
  const infoJson = JSON.stringify({ key, value });
  const encrypted = encryptInfo(infoJson, openid);

  console.log(`    明文 info: ${infoJson}`);
  console.log(`    加密后 info: ${encrypted}`);

  const url = "https://api.2018k.cn/v3/updateCloudVariables";
  const resp = await axios.get(url, {
    params: {
      softwareId: softwareId,
      info: encrypted,
    },
    timeout: 15000,
  });

  return resp.data;
}

async function main() {
  const args = process.argv.slice(2);

  // 支持 --softwareId xxx --info '...'
  let cliSoftwareId = "";
  let cliInfo = "";
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--softwareId") cliSoftwareId = args[++i] || "";
    else if (args[i] === "--info") cliInfo = args[++i] || "";
  }

  const softwareId =
    cliSoftwareId ||
    process.env.softwareId ||
    process.env.SOFTWARE_ID ||
    "";
  const infoInput =
    cliInfo ||
    process.env.info ||
    process.env.INFO ||
    "";
  const openid = process.env.OPENID || "";

  if (!softwareId) throw new Error("缺少 softwareId");
  if (!infoInput) throw new Error("缺少 info");
  if (!openid) throw new Error("缺少 OPENID 环境变量");

  const nodes = parseNodes(infoInput);
  console.log(`共 ${nodes.length} 个节点待更新`);

  for (let i = 0; i < nodes.length; i++) {
    const { key, value } = nodes[i];
    console.log(`[${i + 1}/${nodes.length}] 更新 ${key} = ${value}`);
    try {
      const res = await updateSingle(softwareId, key, value, openid);
      console.log(`    -> 返回: ${JSON.stringify(res)}`);
    } catch (e) {
      console.error(`    -> 失败: ${e.message}`);
      process.exit(1);
    }
  }

  console.log("全部更新完成");
}

main().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
