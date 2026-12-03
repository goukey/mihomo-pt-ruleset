# 国内 PT 站点域名规则集

从公开的 indexer 定义库中生成**中国内地 PT 站点**的域名列表，输出 mihomo / Clash.Meta 可直接加载的 `rule-provider`。

纯 Python 标准库实现，无第三方依赖，无手工维护的域名表。

> **EN** — Generate a domain `rule-provider` of mainland-China private tracker sites for mihomo / Clash.Meta. Standard library only, cross-platform, refreshed weekly by GitHub Actions.

---

## 为什么需要它

PT 站点的流量有两个特殊要求，普通分流规则满足不了：

| 用在哪 | 作用 | 不配的后果 |
|---|---|---|
| `dns.fake-ip-filter` → `real-ip` | 这些域名返回真实 IP，不参与 fake-ip | PT 客户端拿到 `198.18.x.x`，做种、校验、登录都可能异常 |
| `rules` → `DIRECT` | 这些站点直连，不走代理 | 出口 IP 与账号常用地不一致，可能被判多 IP 或作弊 |

现成的公共规则集里没有这一类：`geosite` 只有 `private`（内网），`blackmatrix7` 的 `PrivateTracker` 已停止维护且数据冻结在 2026-06。

## 特性

- **零依赖**：下载、解压、生成全用标准库，不需要 `curl` / `unzip` / `pip install`
- **跨平台**：Windows / Linux / macOS，路径与参数写法一致
- **自动跟进上游**：数据来自每日同步的 `Prowlarr/Indexers`，仓库自带每周自动更新的 workflow
- **只收内地站**：按 indexer 定义里的 `language: zh*` 判断，而不是靠域名后缀猜
- **快**：数据源缓存 24 小时，重复运行约 1 秒；首次生成约 10 秒

## 快速开始

```bash
git clone https://github.com/goukey/mihomo-pt-ruleset.git
cd mihomo-pt-ruleset

# 生成（首次下载数据源约 10 秒，之后走缓存约 1 秒）
python3 build_pt_cn.py
```

Windows 下把 `python3` 换成 `python`。

输出在 `ruleset/PT.yaml`。

## 输出格式

```yaml
payload:
  - '+.hdsky.me'
  - '+.m-team.cc'
  - '+.ourbits.club'
```

`+.域名` 是 Clash 域名通配符，匹配该域本身及所有层级子域，因此 provider 必须声明 `behavior: domain`。

## 直接用现成结果

仓库里已经提交了生成好的 `ruleset/PT.yaml` 和 `ruleset/PT.mrs`，每周由 Actions 自动刷新。不想本地生成的话，直接取用即可。

**方式一：订阅（推荐，跟随仓库每周更新）**

```yaml
rule-providers:
  PT:
    type: http
    behavior: domain
    format: mrs
    url: https://raw.githubusercontent.com/goukey/mihomo-pt-ruleset/main/ruleset/PT.mrs
    path: ./ruleset/PT.mrs
    interval: 86400
```

**方式二：下载到本地**（不联网更新，把 `PT.mrs` 放进工作目录的 `ruleset/` 下）

```yaml
  PT:
    type: file
    behavior: domain
    format: mrs
    path: ./ruleset/PT.mrs
```

两种方式都还需要在下面两处引用：

```yaml
dns:
  fake-ip-filter:
    - RULE-SET,PT,real-ip

rules:
  - RULE-SET,PT,DIRECT        # 建议靠前，早于广告拦截与代理规则
```

> 用 yaml 版就把上面两处的 `format`/`path` 换成 `yaml` + `./ruleset/PT.yaml`，订阅地址换成 `.../main/ruleset/PT.yaml`。

## 接入 mihomo

把文件放进 mihomo 的工作目录（`-d` 指定的目录；不指定则为默认 home 目录），在配置中引用：

```yaml
rule-providers:
  PT:
    type: file
    behavior: domain
    format: yaml
    path: ./ruleset/PT.yaml
```

```yaml
dns:
  fake-ip-filter:
    - RULE-SET,PT,real-ip

rules:
  - RULE-SET,PT,DIRECT        # 建议靠前，早于广告拦截与代理规则
```

### 想用 mrs 格式

mrs 是二进制格式，体积约为 yaml 的三分之一、加载略快，但不能手工编辑：

```bash
mihomo convert-ruleset domain yaml ./ruleset/PT.yaml ./ruleset/PT.mrs
```

```yaml
    format: mrs
    path: ./ruleset/PT.mrs
```

Windows 下 `mihomo` 换成 `mihomo.exe`。

## 命令行参数

| 参数 | 说明 |
|---|---|
| 无参数 | 下载数据源，输出到 `<脚本目录>/ruleset/PT.yaml` |
| `--out <path>` | 指定输出文件，目录不存在会自动创建 |
| `--src <path>` | 使用本地已解压的 `definitions/v11` 目录，跳过下载 |
| `--list` | 只把域名打印到标准输出，不写文件 |
| `--refresh` | 忽略本地缓存，强制重新下载数据源（缓存有效期 24 小时） |

下载源按以下顺序尝试，前一个不通自动换下一个：

1. 环境变量 `PT_MIRROR`（若设置）
2. GitHub 直连（超时 20 秒，被墙时快速跳过）
3. 公共加速镜像 `gh-proxy.com`、`ghproxy.net`

网络受限时可用环境变量自行指定镜像（值为完整 zip 地址）：

```bash
export PT_MIRROR="https://your-mirror/https://github.com/Prowlarr/Indexers/archive/refs/heads/master.zip"
python3 build_pt_cn.py
```

## 列表构成

当前 149 条，来源与处理如下：

| 环节 | 数量 | 说明 |
|---|---|---|
| `type=private` 且 `language=zh*` 的定义 | 135 个 → 126 个域名 | 上游数据 2026-12 快照 |
| 子域上浮 | +31 | `pt.hdclone.org` → `hdclone.org`；遇 `.edu.cn` / `.gov.cn` 跳过，避免整校直连 |
| 手工补充 | +26 | 上游未收录的站，见脚本 `MANUAL` 列表 |
| 去冗余 | −34 | 被父条目覆盖的子域自动剔除 |

## 为什么按 language 而不是域名后缀

不少内地站并不使用 `.cn`：

```
aling.de         艾灵PT
musopia.vip      音乐乌托邦
pterclub.net     PT之友俱乐部
```

按后缀筛会漏掉它们，按 `language` 字段筛则能准确命中。同理，不要试图用 TLD 判断站点归属。

## 增减站点

**加站**：编辑脚本里的 `MANUAL`，域名不带 `+.`，重跑脚本。

```python
MANUAL = [
    "m-team.cc",      # 馒头
    "example.com",    # 新增
]
```

**排除自动抓到的站**：在 `DROP_PAT` 里加关键字（子串匹配）。

**临时改一两条**：直接编辑 `ruleset/PT.yaml` 加一行 `  - '+.example.com'`。用 mrs 的话**必须重新转换**。

## 校验

```bash
# ① 格式：yaml 能否被解析为 domain 规则集（同时生成 mrs）
mihomo convert-ruleset domain yaml ./ruleset/PT.yaml ./ruleset/PT.mrs

# ② 语法：整份配置是否合法（注意 -t 不会加载 provider 内容）
mihomo -t -f config.yaml

# ③ 真加载：起实例查 API，唯一可信的口径
curl http://127.0.0.1:9090/providers/rules
```

③ 返回中应包含：

```json
"PT": {"behavior":"Domain","format":"YamlRule","name":"PT","ruleCount":149,"type":"Rule"}
```

`ruleCount` 与 yaml 条目数一致、`format` 与配置里写的一致，才算真的生效。

## 常见坑

1. **`format` 必须与文件真实格式一致**。`format: mrs` 配 `.yaml`（或反之）会加载失败，报错很不明显。
2. **yaml 与 mrs 会不同步**。手动改了 `PT.yaml` 却忘了转 mrs，配置照常启动、不报任何错，实际用的还是旧列表——改完记得跑一次 `convert-ruleset`。仓库的 Actions 每次都会同时更新两者，用订阅方式的话不存在这个问题。
3. **`-t` 通过 ≠ 列表生效**。`-t` 只校验结构，不加载 provider 内容。
4. **`path` 相对 mihomo 工作目录**，不是相对配置文件位置。
5. **不需要 `url` / `interval`**。本地文件没有远程更新，保持更新靠重跑脚本或依赖本仓库的 workflow。

## 目录结构

```
.
├── build_pt_cn.py          生成脚本
├── ruleset/PT.yaml         规则集源文件（入库）
├── ruleset/PT.mrs          二进制版本（入库，由 CI 用固定内核转换）
├── .github/workflows/      每周自动更新 yaml 并重新生成 mrs
├── README.md
└── LICENSE
```

CI 里 mihomo 版本固定在 workflow 的 `MIHOMO_VERSION`，保证 mrs 输出可复现；升级内核时改那一行即可。

## 数据来源与声明

- **数据源**：[Prowlarr/Indexers](https://github.com/Prowlarr/Indexers) 的 Cardigann 定义，`definitions/v11`，每日从 Jackett 同步
- **历史参考**：[blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script) 的 `PrivateTracker`（仓库已归档，仅用于补齐上游缺失站点）

本仓库只聚合**公开的站点域名元数据**，不包含账号、邀请、种子或任何内容资源。数据版权归各原始项目所有；若站方不希望域名出现在公开列表中，欢迎提 issue 移除。

请遵守各站点规则，不要将本列表用于推广、爬取或其他违反站点条款的用途。

## License

代码以 [MIT](LICENSE) 授权。规则数据版权归原始数据源项目。
