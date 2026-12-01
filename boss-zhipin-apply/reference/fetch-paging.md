# 抓取/翻页通道（2026-10-09 重大变更）

## 变更点：URL page 参数翻页已失效

旧方式（2026-10-08 及以前有效）：

```python
tab.get(f'.../web/geek/job?query=xx&city=101020100&page=2')
```

2026-10-09 实测：**p1 与 p2 返回数据完全重叠**——搜索接口已改为 POST，参数在 body，前端不读 URL 的 `page` 参数。

真实请求形态（从 `tab.listen` 捕获）：

```
POST https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=<ts>
Content-Type: application/x-www-form-urlencoded
X-Requested-With: XMLHttpRequest
zp_token: V2Rt0jF...~|Rt0jF...
token: Kh3x3pFm1hOlENuQ
traceId: F-001a11ea4d92cib1A32cy7

page=1&pageSize=15&city=101020100&degree=&query=<urlencoded>&expectInfo=&multiSubway=&...&scene=1&encryptExpectId=
```

## 裸 XHR 会被风控

在页面内构造同步 XHR 直调该接口（只带 Content-Type），前几次成功，随后持续返回：

```json
{"code":37,"message":"您的环境存在异常.", "zpData":{"seed":"..."}}
```

注意：此时**页面 get 方式仍正常（code=0）**——风控只针对特征不完整的 XHR。

## 正确通道：XHR + 完整风控 header

补齐 `zp_token` / `token` / `traceId` / `X-Requested-With` 四个 header 后，翻页恢复正常（实测 code=0）。

Header 来源：先 `tab.listen` 捕获一次真实 joblist 请求，从 `pkt.request.headers` 提取：

```python
h = pkt.request.headers
headers = (h.get('zp_token'), h.get('token'), h.get('traceId'))
```

`zp_token` 会过期。混合策略（已封装为 `scripts/fetch_jobs_paged.py`）：

1. 每个关键词 p1 走**真实页面请求**（顺带刷新 header）
2. p2+ 走带 header 的 **XHR**
3. XHR 返回 `__CODE_*` 时刷新 header 后重试一次

2026-10-09 实测：81 次请求（`--pages 1,2,3` × 30 词）零拦截、零 code 37。节奏保持 3-6s/次。

## 备选方案（未采用）

- 页面内点击"下一页"按钮：页面结构探测未找到稳定翻页控件（`.options-pages` 不存在），且需要额外等待页面渲染，放弃
- 只抓 p1 靠词量堆池子：可行但池深效率低一半，仅在 XHR 通道再次失效时使用